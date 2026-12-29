import asyncio
from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import psycopg
import pytest
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import ProgrammingError

from arkheaven.core.db import engine, tenant_session
from arkheaven.identity.models import Membership, Tenant

pytestmark = pytest.mark.anyio


async def create_tenant(name: str) -> UUID:
    tenant_id = uuid4()
    async with tenant_session(tenant_id) as session:
        session.add(Tenant(id=tenant_id, name=name))
        await session.flush()
        session.add(Membership(tenant_id=tenant_id, user_id=uuid4(), role="owner"))
    return tenant_id


@pytest.fixture
async def tenants(database: None) -> AsyncIterator[tuple[UUID, UUID]]:
    yield await create_tenant("Cafe"), await create_tenant("Salon")
    await engine.dispose()


async def test_tenant_sees_only_its_own_rows(tenants: tuple[UUID, UUID]) -> None:
    cafe, _ = tenants
    async with tenant_session(cafe) as session:
        assert (await session.scalars(select(Tenant.id))).all() == [cafe]
        assert (await session.scalars(select(Membership.tenant_id))).all() == [cafe]


async def test_no_tenant_means_no_rows(tenants: tuple[UUID, UUID]) -> None:
    async with engine.connect() as conn:
        assert await conn.scalar(select(func.count()).select_from(Tenant)) == 0
        assert await conn.scalar(select(func.count()).select_from(Membership)) == 0


async def test_cannot_change_another_tenant(
    tenants: tuple[UUID, UUID], admin: psycopg.Connection
) -> None:
    cafe, salon = tenants
    async with tenant_session(cafe) as session:
        await session.execute(update(Tenant).where(Tenant.id == salon).values(name="Hacked"))
        await session.execute(delete(Membership).where(Membership.tenant_id == salon))

    query = """
        select t.name, count(m.user_id) from app.tenants t
        left join app.memberships m on m.tenant_id = t.id
        where t.id = %s group by t.name
    """
    assert admin.execute(query, [salon]).fetchone() == ("Salon", 1)


async def test_cannot_add_rows_to_another_tenant(tenants: tuple[UUID, UUID]) -> None:
    cafe, salon = tenants
    with pytest.raises(ProgrammingError, match="row-level security"):
        async with tenant_session(cafe) as session:
            session.add(Membership(tenant_id=salon, user_id=uuid4(), role="owner"))


async def test_cannot_move_rows_to_another_tenant(tenants: tuple[UUID, UUID]) -> None:
    cafe, salon = tenants
    with pytest.raises(ProgrammingError, match="row-level security"):
        async with tenant_session(cafe) as session:
            await session.execute(update(Membership).values(tenant_id=salon))


async def test_reused_connection_forgets_the_tenant(tenants: tuple[UUID, UUID]) -> None:
    cafe, _ = tenants
    await engine.dispose()  # start with an empty pool so the connection is reused
    async with tenant_session(cafe) as session:
        first = await session.scalar(select(func.pg_backend_pid()))

    async with engine.connect() as conn:
        assert await conn.scalar(select(func.pg_backend_pid())) == first
        assert await conn.scalar(select(func.count()).select_from(Tenant)) == 0


async def test_failed_request_also_forgets_the_tenant(tenants: tuple[UUID, UUID]) -> None:
    cafe, _ = tenants
    await engine.dispose()
    with pytest.raises(RuntimeError):
        async with tenant_session(cafe):
            raise RuntimeError

    async with engine.connect() as conn:
        assert await conn.scalar(select(func.count()).select_from(Tenant)) == 0


async def test_parallel_requests_stay_separate(tenants: tuple[UUID, UUID]) -> None:
    async def visible_tenant(tenant_id: UUID) -> UUID | None:
        async with tenant_session(tenant_id) as session:
            await session.execute(text("select pg_sleep(0.01)"))
            return await session.scalar(select(Tenant.id))

    expected = list(tenants) * 10
    assert await asyncio.gather(*map(visible_tenant, expected)) == expected


async def test_app_role_cannot_bypass_isolation(tenants: tuple[UUID, UUID]) -> None:
    query = (
        "select rolsuper, rolbypassrls, rolcreaterole from pg_roles where rolname = current_user"
    )
    async with engine.connect() as conn:
        assert (await conn.execute(text(query))).one() == (False, False, False)
        with pytest.raises(ProgrammingError):
            await conn.execute(text("alter table app.tenants disable row level security"))


def test_every_table_is_protected(admin: psycopg.Connection) -> None:
    """Fails when a new table is added without forced row-level security and a policy."""
    query = """
        select c.relname from pg_class c
        where c.relnamespace = 'app'::regnamespace and c.relkind in ('r', 'p')
          -- These two hold no tenant data.
          and c.relname not in ('alembic_version', 'trial_days')
          and not (c.relrowsecurity and c.relforcerowsecurity
                   and exists (select 1 from pg_policy p where p.polrelid = c.oid))
    """
    assert admin.execute(query).fetchall() == []

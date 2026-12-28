from uuid import UUID, uuid4

from sqlalchemy import func, select, text

from arkheaven.core.db import engine, tenant_session
from arkheaven.identity.models import Membership, Tenant


async def get_or_create_workspace(user_id: UUID) -> UUID:
    find_workspace = select(func.app.tenant_for_user(user_id))
    async with engine.connect() as conn:
        tenant_id: UUID | None = await conn.scalar(find_workspace)
    if tenant_id:
        return tenant_id

    new_id = uuid4()
    async with tenant_session(new_id) as session:
        # Two tabs can log in at once. The lock makes the second wait, then find the first's work.
        await session.execute(
            text("select pg_advisory_xact_lock(hashtextextended(:user_id, 0))"),
            {"user_id": str(user_id)},
        )
        existing: UUID | None = await session.scalar(find_workspace)
        if existing:
            return existing
        session.add(Tenant(id=new_id, name="My business"))
        await session.flush()
        session.add(Membership(tenant_id=new_id, user_id=user_id, role="owner"))
    return new_id

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

from sqlalchemy import MetaData, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from arkheaven.core.settings import settings

engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    hide_parameters=True,  # keep customer data out of error messages
    connect_args={"connect_timeout": 5},
)


class Base(DeclarativeBase):
    metadata = MetaData(schema="app")


class TenantSession(AsyncSession):
    """A session whose queries can only see one tenant's rows."""


@asynccontextmanager
async def tenant_session(tenant_id: UUID) -> AsyncIterator[TenantSession]:
    """Run one transaction for a tenant. Commits on success, rolls back on error."""
    async with TenantSession(engine, expire_on_commit=False) as session, session.begin():
        # The last argument limits the setting to this transaction, so a pooled
        # connection never carries one tenant over to the next request.
        await session.execute(
            text("select set_config('app.tenant_id', :id, true)"), {"id": str(tenant_id)}
        )
        yield session


async def driver_connection(session: TenantSession) -> Any:
    """The connection under a session, for adding a job in the same transaction."""
    connection = await (await session.connection()).get_raw_connection()
    return connection.driver_connection

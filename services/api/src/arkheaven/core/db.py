from sqlalchemy.ext.asyncio import create_async_engine

from arkheaven.core.settings import settings

engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    connect_args={"connect_timeout": 5},
)

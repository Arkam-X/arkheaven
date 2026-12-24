from alembic import context
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine, text


class MigrationSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    migration_database_url: str


engine = create_engine(MigrationSettings().migration_database_url)  # type: ignore[call-arg]

with engine.begin() as connection:
    connection.execute(text("create schema if not exists app"))
    context.configure(connection=connection, version_table_schema="app")
    context.run_migrations()

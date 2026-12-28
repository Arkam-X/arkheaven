import asyncio
import os
from collections.abc import Iterator

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

# Tests use their own database. Set this before importing the app, which reads it on import.
SERVER = "127.0.0.1:54322"
ADMIN_URL = f"postgresql://postgres:postgres@{SERVER}"
os.environ["DATABASE_URL"] = (
    f"postgresql+psycopg://arkheaven_app:local-only@{SERVER}/arkheaven_test"
)
os.environ["MIGRATION_DATABASE_URL"] = (
    f"postgresql+psycopg://postgres:postgres@{SERVER}/arkheaven_test"
)
os.environ["SUPABASE_URL"] = "http://supabase.test"
os.environ["EMBEDDINGS_URL"] = "http://embeddings.test/v1"
os.environ["EMBEDDINGS_MODEL"] = "embeddinggemma"
os.environ["EMBEDDINGS_API_KEY"] = "test-key"

from arkheaven.main import app  # noqa: E402

# psycopg cannot use the default event loop on Windows.
LOOP_OPTIONS = {"loop_factory": asyncio.SelectorEventLoop}


@pytest.fixture(scope="session")
def database() -> None:
    """Create an empty test database and migrate it."""
    with psycopg.connect(f"{ADMIN_URL}/postgres", autocommit=True) as conn:
        conn.execute("drop database if exists arkheaven_test with (force)")
        conn.execute("create database arkheaven_test")
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture
def admin(database: None) -> Iterator[psycopg.Connection]:
    """A connection that ignores tenant isolation, for checking what is really stored."""
    with psycopg.connect(f"{ADMIN_URL}/arkheaven_test", autocommit=True) as conn:
        yield conn


@pytest.fixture
def anyio_backend() -> tuple[str, dict[str, object]]:
    return "asyncio", dict(LOOP_OPTIONS)


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app, raise_server_exceptions=False, backend_options=LOOP_OPTIONS) as client:
        yield client

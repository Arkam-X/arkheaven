import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from arkheaven import main
from arkheaven.core.settings import settings


def test_health_reports_database_up(client: TestClient) -> None:
    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "up"}


def test_health_reports_database_down(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    unreachable = create_async_engine("postgresql+psycopg://x:x@127.0.0.1:1/x")
    monkeypatch.setattr(main, "engine", unreachable)

    response = client.get("/healthz")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "down"}


def test_pgvector_is_available() -> None:
    async def find_extension() -> object:
        engine = create_async_engine(settings.database_url)
        async with engine.connect() as conn:
            query = "select name from pg_available_extensions where name = 'vector'"
            name = await conn.scalar(text(query))
        await engine.dispose()
        return name

    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        assert runner.run(find_extension()) == "vector"

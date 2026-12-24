import psycopg
import pytest
from conftest import ADMIN_URL
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine

from arkheaven import main


def test_health_reports_database_up(database: None, client: TestClient) -> None:
    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "up"}


@pytest.mark.parametrize(
    ("url", "problem"),
    [
        ("postgresql://x:x@127.0.0.1:1/x", "down"),
        (f"{ADMIN_URL}/postgres", "unsafe role"),
    ],
)
def test_health_reports_problems(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, url: str, problem: str
) -> None:
    engine = create_async_engine(url.replace("postgresql://", "postgresql+psycopg://"))
    monkeypatch.setattr(main, "engine", engine)

    response = client.get("/healthz")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": problem}


def test_pgvector_is_available(admin: psycopg.Connection) -> None:
    query = "select count(*) from pg_available_extensions where name = 'vector'"
    assert admin.execute(query).fetchone() == (1,)

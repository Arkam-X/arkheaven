import asyncio
import json
import os
import time
from collections.abc import Callable, Iterator
from types import SimpleNamespace
from uuid import uuid4

import httpx2
import jwt
import psycopg
import pytest
from alembic import command
from alembic.config import Config
from cryptography.hazmat.primitives.asymmetric import ec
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
os.environ["CREDENTIALS_MASTER_KEY"] = "dGVzdC1vbmx5LW1hc3Rlci1rZXktMzItYnl0ZXMhISE="
os.environ["EMBEDDINGS_URL"] = "http://embeddings.test/v1"
os.environ["EMBEDDINGS_MODEL"] = "embeddinggemma"
os.environ["EMBEDDINGS_API_KEY"] = "test-key"
os.environ["SMTP_HOST"] = "127.0.0.1"
os.environ["SMTP_PORT"] = "54325"
os.environ["SMTP_USERNAME"] = ""
os.environ["EMAIL_FROM"] = "Arkheaven <alerts@arkheaven.test>"
os.environ["TRIAL_API_KEY"] = ""  # only the trial tests turn it on

from arkheaven.identity import auth  # noqa: E402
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
def empty_queue(admin: psycopg.Connection) -> Iterator[None]:
    """Leave no jobs behind for the next test."""
    yield
    admin.execute("set search_path = jobs")  # its triggers need this
    admin.execute("delete from procrastinate_jobs")


@pytest.fixture
def anyio_backend() -> tuple[str, dict[str, object]]:
    return "asyncio", dict(LOOP_OPTIONS)


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(
        app,
        raise_server_exceptions=False,
        backend_options=LOOP_OPTIONS,
        client=("203.0.113.7", 50000),
    ) as client:
        yield client


SIGNING_KEY = ec.generate_private_key(ec.SECP256R1())


@pytest.fixture
def signing_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Accept tokens made by login() below."""
    fake = SimpleNamespace(get_signing_key_from_jwt=lambda token: SIGNING_KEY.public_key())
    monkeypatch.setattr(auth, "jwks", fake)


def login(key: ec.EllipticCurvePrivateKey = SIGNING_KEY, **changes: object) -> dict[str, str]:
    """Headers for a new user, with a valid token unless changed."""
    claims = {
        "sub": str(uuid4()),
        "email": "owner@example.com",
        "aud": "authenticated",
        "iss": auth.ISSUER,
        "exp": time.time() + 60,
        **changes,
    }
    return {"Authorization": f"Bearer {jwt.encode(claims, key, algorithm='ES256')}"}


Answer = Callable[[httpx2.Request], httpx2.Response]
Serve = Callable[[Answer], list[httpx2.Request]]


@pytest.fixture
def serve(monkeypatch: pytest.MonkeyPatch) -> Serve:
    """Answer the app's HTTP calls with a function. Returns the list of requests it receives."""

    def start(answer: Answer) -> list[httpx2.Request]:
        requests: list[httpx2.Request] = []

        async def handle(self: object, request: httpx2.Request) -> httpx2.Response:
            requests.append(request)
            return answer(request)

        monkeypatch.setattr(httpx2.AsyncHTTPTransport, "handle_async_request", handle)
        return requests

    return start


def model_reply(*chunks: dict[str, object], done: bool = True) -> httpx2.Response:
    """A streamed reply in the format all our model providers use."""
    lines = [f"data: {json.dumps(chunk)}" for chunk in chunks] + ["data: [DONE]"] * done
    return httpx2.Response(200, text="\n\n".join(lines) + "\n\n")


def text_reply(text: str) -> httpx2.Response:
    return model_reply(
        {"choices": [{"delta": {"content": text}, "finish_reason": "stop"}]},
        {"choices": [], "usage": {"prompt_tokens": 10, "completion_tokens": 2}},
    )

import asyncio
import time
from types import SimpleNamespace
from uuid import UUID, uuid4

import jwt
import psycopg
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from arkheaven.core.db import engine
from arkheaven.identity import auth
from arkheaven.identity.service import get_or_create_workspace

KEY = ec.generate_private_key(ec.SECP256R1())
OTHER_KEY = ec.generate_private_key(ec.SECP256R1())


@pytest.fixture(autouse=True)
def signing_key(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = SimpleNamespace(get_signing_key_from_jwt=lambda token: KEY.public_key())
    monkeypatch.setattr(auth, "jwks", fake)


def login(key: ec.EllipticCurvePrivateKey = KEY, **changes: object) -> dict[str, str]:
    claims = {
        "sub": str(uuid4()),
        "email": "owner@example.com",
        "aud": "authenticated",
        "iss": auth.ISSUER,
        "exp": time.time() + 60,
        **changes,
    }
    return {"Authorization": f"Bearer {jwt.encode(claims, key, algorithm='ES256')}"}


def test_first_login_creates_a_workspace_and_keeps_it(database: None, client: TestClient) -> None:
    headers = login()
    first = client.get("/v1/me", headers=headers)

    assert first.status_code == 200
    assert first.json()["email"] == "owner@example.com"
    assert client.get("/v1/me", headers=headers).json() == first.json()


def test_login_works_when_the_login_service_clock_is_ahead(
    database: None, client: TestClient
) -> None:
    assert client.get("/v1/me", headers=login(iat=time.time() + 30)).status_code == 200


def test_users_get_different_workspaces(database: None, client: TestClient) -> None:
    ids = {client.get("/v1/me", headers=login()).json()["workspace"]["id"] for _ in range(2)}
    assert len(ids) == 2


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer nonsense"},
        login(exp=time.time() - 60),
        login(key=OTHER_KEY),
        login(aud="someone-else"),
        login(iss="http://evil.test/auth/v1"),
        login(sub="not-a-uuid"),
        {"Authorization": f"Bearer {jwt.encode({'sub': str(uuid4())}, '', algorithm='none')}"},
    ],
    ids=["missing", "garbage", "expired", "forged", "audience", "issuer", "bad-id", "unsigned"],
)
def test_bad_tokens_are_rejected(client: TestClient, headers: dict[str, str]) -> None:
    response = client.get("/v1/me", headers=headers)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


@pytest.mark.anyio
async def test_simultaneous_first_logins_share_one_workspace(admin: psycopg.Connection) -> None:
    user_id: UUID = uuid4()
    ids = await asyncio.gather(*(get_or_create_workspace(user_id) for _ in range(10)))
    await engine.dispose()

    stored = admin.execute("select count(*) from app.memberships where user_id = %s", [user_id])
    assert len(set(ids)) == 1
    assert stored.fetchone() == (1,)

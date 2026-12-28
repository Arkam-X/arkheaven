import logging
from uuid import UUID

import httpx2
import psycopg
import pytest
from conftest import Serve, login, text_reply
from cryptography.exceptions import InvalidTag
from fastapi.testclient import TestClient

from arkheaven.core.db import engine, tenant_session
from arkheaven.credentials.crypto import decrypt, encrypt
from arkheaven.credentials.service import get_key

pytestmark = pytest.mark.usefixtures("signing_key", "database")


@pytest.fixture(autouse=True)
def provider(serve: Serve) -> None:
    """A provider that accepts every key."""
    serve(lambda request: text_reply("Hi"))


SECRET = "sk-test-very-secret-value-WXYZ"


def workspace_id(client: TestClient, owner: dict[str, str]) -> UUID:
    return UUID(client.get("/v1/me", headers=owner).json()["workspace"]["id"])


def save(client: TestClient, owner: dict[str, str], key: str = SECRET) -> dict[str, str]:
    response = client.post(
        "/v1/credentials", headers=owner, json={"provider": "openai", "key": key}
    )
    assert response.status_code == 201
    credential: dict[str, str] = response.json()
    return credential


def test_only_the_last_four_characters_are_shown(client: TestClient) -> None:
    owner = login()
    saved = save(client, owner)

    assert set(saved) == {"id", "provider", "last4", "status", "updated_at"}
    assert saved["last4"] == "WXYZ"
    assert client.get("/v1/credentials", headers=owner).json() == [saved]


def test_key_is_not_in_the_database_or_logs(
    client: TestClient, admin: psycopg.Connection, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        saved = save(client, login())

    row = admin.execute(
        "select ciphertext, wrapped_key, c::text from app.provider_credentials c where id = %s",
        [saved["id"]],
    ).fetchone()
    assert row is not None
    assert SECRET.encode() not in row[0] + row[1]
    assert SECRET not in row[2]
    assert SECRET not in caplog.text


@pytest.mark.anyio
async def test_saved_key_can_be_used_and_replaced(client: TestClient) -> None:
    owner = login()
    tenant_id = workspace_id(client, owner)
    first = save(client, owner)
    second = save(client, owner, "sk-test-the-replacement-key-1234")

    assert second["id"] == first["id"]
    assert len(client.get("/v1/credentials", headers=owner).json()) == 1
    await engine.dispose()
    async with tenant_session(tenant_id) as session:
        assert await get_key(session, "openai") == "sk-test-the-replacement-key-1234"
        assert await get_key(session, "gemini") is None
    await engine.dispose()


def test_deleted_key_is_gone(client: TestClient) -> None:
    owner = login()
    url = f"/v1/credentials/{save(client, owner)['id']}"

    assert client.delete(url, headers=owner).status_code == 204
    assert client.get("/v1/credentials", headers=owner).json() == []
    assert client.delete(url, headers=owner).status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {"provider": "openai", "key": "short-secret"},
        {"provider": "openai", "key": "sk-secret with spaces in it"},
        {"provider": "openai", "key": "sk-secret\nInjected: header-value"},
        {"provider": "openai", "key": "secret" * 100},
        {"provider": "unknown", "key": SECRET},
    ],
    ids=["short", "spaces", "newline", "long", "provider"],
)
def test_bad_input_is_refused_without_repeating_it(
    client: TestClient, body: dict[str, str]
) -> None:
    response = client.post("/v1/credentials", headers=login(), json=body)

    assert response.status_code == 422
    assert "secret" not in response.text


def test_encrypted_key_only_opens_for_its_owner_and_provider() -> None:
    sealed = encrypt(SECRET, "cafe:openai")

    assert decrypt(*sealed, "cafe:openai") == SECRET
    assert encrypt(SECRET, "cafe:openai") != sealed
    for context in ("salon:openai", "cafe:gemini"):
        with pytest.raises(InvalidTag):
            decrypt(*sealed, context)


@pytest.mark.parametrize(
    ("status", "body", "code"),
    [
        (401, {"error": {"message": "Incorrect API key provided: sk-test***WXYZ"}}, "key_rejected"),
        (429, {"error": {"code": "insufficient_quota"}}, "no_credit"),
        (500, {}, "model_unavailable"),
    ],
)
def test_key_that_does_not_work_is_not_saved(
    client: TestClient,
    serve: Serve,
    caplog: pytest.LogCaptureFixture,
    status: int,
    body: dict[str, object],
    code: str,
) -> None:
    owner = login()
    serve(lambda request: httpx2.Response(status, json=body))
    response = client.post(
        "/v1/credentials", headers=owner, json={"provider": "openai", "key": SECRET}
    )

    assert response.json()["error"]["code"] == code
    assert client.get("/v1/credentials", headers=owner).json() == []
    assert "WXYZ" not in response.text + caplog.text


def test_owner_sees_only_models_their_keys_can_use(client: TestClient) -> None:
    owner = login()
    assert client.get("/v1/models", headers=owner).json() == []

    save(client, owner)
    models = client.get("/v1/models", headers=owner).json()
    assert {model["provider"] for model in models} == {"openai"}
    assert client.get("/v1/models", headers=login()).json() == []

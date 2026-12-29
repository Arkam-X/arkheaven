import asyncio
from uuid import UUID

import httpx2
import psycopg
import pytest
from conftest import Serve, login, text_reply
from fastapi.testclient import TestClient
from pydantic import SecretStr
from test_conversations import KEY, messages, provider, send

from arkheaven.core.db import engine
from arkheaven.core.settings import settings
from arkheaven.credentials import trial
from arkheaven.runtime.service import KeyNeeded, open_reply

pytestmark = pytest.mark.usefixtures("signing_key", "database")

OUR_KEY = "our-own-trial-key-0123456789"


@pytest.fixture
def owner(
    client: TestClient, admin: psycopg.Connection, monkeypatch: pytest.MonkeyPatch
) -> dict[str, str]:
    """An owner with a bot and no key."""
    monkeypatch.setattr(settings, "trial_api_key", SecretStr(OUR_KEY))
    admin.execute("delete from app.trial_days")
    headers = login()
    client.post("/v1/bots", headers=headers, json={"name": "Cafe", "template": "cafe"})
    return headers


@pytest.fixture
def url(client: TestClient, owner: dict[str, str]) -> str:
    [bot] = client.get("/v1/bots", headers=owner).json()
    return f"/v1/bots/{bot['id']}/test-messages"


def left(client: TestClient, owner: dict[str, str]) -> int:
    return int(client.get("/v1/me", headers=owner).json()["trial_replies_left"])


def refusal(client: TestClient, owner: dict[str, str], url: str) -> tuple[int, str]:
    response = client.post(url, headers=owner, json={"text": "Hi"})
    return response.status_code, response.json()["error"]["code"]


def test_ten_free_replies_then_the_owners_key(
    client: TestClient, owner: dict[str, str], url: str, serve: Serve
) -> None:
    requests = serve(provider(lambda request: text_reply("Hello")))
    for used in range(10):
        assert left(client, owner) == 10 - used
        assert send(client, owner, url, "Hi")[-1][0] == "done"
    assert requests[-1].headers["Authorization"] == f"Bearer {OUR_KEY}"
    assert left(client, owner) == 0
    assert refusal(client, owner, url) == (400, "key_needed")

    client.post("/v1/credentials", headers=owner, json={"provider": "openai", "key": KEY})
    assert send(client, owner, url, "Hi")[-1][0] == "done"
    assert requests[-1].headers["Authorization"] == f"Bearer {KEY}"


def test_adding_a_key_ends_the_trial_for_good(
    client: TestClient, owner: dict[str, str], url: str, serve: Serve
) -> None:
    serve(provider(lambda request: text_reply("Hello")))
    body = {"provider": "openai", "key": KEY}
    key = client.post("/v1/credentials", headers=owner, json=body).json()
    client.delete(f"/v1/credentials/{key['id']}", headers=owner)
    assert left(client, owner) == 0
    assert refusal(client, owner, url) == (400, "key_needed")


@pytest.mark.anyio
async def test_simultaneous_messages_cannot_exceed_the_trial(
    client: TestClient, owner: dict[str, str], url: str, admin: psycopg.Connection
) -> None:
    tenant_id = UUID(client.get("/v1/me", headers=owner).json()["workspace"]["id"])
    bot_id = UUID(url.split("/")[3])
    admin.execute("update app.tenants set trial_replies_left = 3 where id = %s", [tenant_id])
    client.__exit__(None, None, None)

    async def attempt() -> bool:
        try:
            async with open_reply(tenant_id, bot_id, "test", None, "Hi"):
                return True
        except KeyNeeded:
            return False

    results = await asyncio.gather(*(attempt() for _ in range(8)))
    await engine.dispose()
    client.__enter__()
    assert results.count(True) == 3


def test_trials_pause_at_the_daily_total(
    client: TestClient,
    owner: dict[str, str],
    url: str,
    serve: Serve,
    admin: psycopg.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(trial, "MAX_REPLIES_PER_DAY", 2)
    serve(provider(lambda request: text_reply("Hello")))
    send(client, owner, url, "Hi")
    send(client, owner, url, "Hi")
    assert refusal(client, owner, url) == (429, "trial_paused")
    assert left(client, owner) == 8

    admin.execute("update app.trial_days set day = day - 1")  # the next day
    assert send(client, owner, url, "Hi")[-1][0] == "done"


def test_our_failure_is_not_counted_or_blamed_on_the_owner(
    client: TestClient,
    owner: dict[str, str],
    url: str,
    serve: Serve,
    admin: psycopg.Connection,
    caplog: pytest.LogCaptureFixture,
) -> None:
    serve(provider(lambda request: httpx2.Response(401, text=OUR_KEY)))
    [(name, error)] = send(client, owner, url, "Hi")
    assert (name, error["code"]) == ("error", "model_unavailable")
    assert left(client, owner) == 10
    assert messages(admin, error["conversation_id"]) == [("user", "Hi")]
    assert "the free trial key failed: key_rejected" in caplog.text
    assert OUR_KEY not in caplog.text


def test_no_trial_without_our_key(
    client: TestClient, owner: dict[str, str], url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "trial_api_key", SecretStr(""))
    assert left(client, owner) == 0
    assert refusal(client, owner, url) == (400, "key_needed")

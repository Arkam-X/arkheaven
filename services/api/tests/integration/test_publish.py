import asyncio
from typing import Any
from uuid import UUID, uuid4

import httpx2
import psycopg
import pytest
from conftest import Serve, login, text_reply
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from arkheaven.bots.service import create_bot
from arkheaven.bots.settings import BotSettings
from arkheaven.bots.versions import list_versions, publish
from arkheaven.core.db import engine, tenant_session
from arkheaven.identity.service import get_or_create_workspace
from arkheaven.runtime.service import BotNotLive, open_reply

pytestmark = pytest.mark.usefixtures("signing_key", "database")


@pytest.fixture
def owner(client: TestClient, serve: Serve) -> dict[str, str]:
    owner = login()
    serve(lambda request: text_reply("ok"))
    key = {"provider": "gemini", "key": "test-key-for-publishing-tests"}
    assert client.post("/v1/credentials", headers=owner, json=key).status_code == 201
    return owner


@pytest.fixture
def url(client: TestClient, owner: dict[str, str]) -> str:
    body = {"name": "Chai Junction", "template": "cafe"}
    return f"/v1/bots/{client.post('/v1/bots', headers=owner, json=body).json()['id']}"


@pytest.fixture
def post(client: TestClient, owner: dict[str, str], url: str) -> Any:
    def send(action: str, **body: object) -> dict[str, Any]:
        response: httpx2.Response = client.post(f"{url}/{action}", headers=owner, json=body)
        assert response.status_code == 200, response.text
        bot: dict[str, Any] = response.json()
        return bot

    return send


@pytest.fixture
def rename(client: TestClient, owner: dict[str, str], url: str) -> Any:
    def send(name: str) -> dict[str, Any]:
        bot: dict[str, Any] = client.patch(url, headers=owner, json={"name": name}).json()
        return bot

    return send


@pytest.fixture
def live_name(client: TestClient, owner: dict[str, str], url: str) -> Any:
    """The name of the bot a visitor would talk to."""
    tenant_id = UUID(client.get("/v1/me", headers=owner).json()["workspace"]["id"])

    async def ask() -> str:
        async with open_reply(tenant_id, UUID(url.split("/")[-1]), "link", None, "Hi") as reply:
            return reply.settings.name

    assert client.portal
    return lambda: client.portal.call(ask)


def state(bot: dict[str, Any]) -> tuple[int | None, bool, str]:
    return bot["live_version"], bot["has_unpublished_changes"], bot["settings"]["name"]


def test_visitors_get_the_published_version(
    client: TestClient, owner: dict[str, str], url: str, post: Any, rename: Any, live_name: Any
) -> None:
    assert state(client.get(url, headers=owner).json()) == (None, True, "Chai Junction")
    with pytest.raises(BotNotLive):
        live_name()

    assert state(post("publish")) == (1, False, "Chai Junction")
    assert state(rename("New name")) == (1, True, "New name")
    assert live_name() == "Chai Junction"

    assert state(post("publish")) == (2, False, "New name")
    assert live_name() == "New name"
    listed = client.get(f"{url}/versions", headers=owner).json()
    assert [version["number"] for version in listed] == [2, 1]


def test_rollback_restores_settings(post: Any, rename: Any, live_name: Any) -> None:
    post("publish")
    rename("Second")
    post("publish")
    rename("Not published")

    assert state(post("rollback", number=1)) == (1, False, "Chai Junction")
    assert live_name() == "Chai Junction"
    assert state(post("rollback", number=2)) == (2, False, "Second")


def test_unpublishing_stops_new_replies(post: Any, live_name: Any) -> None:
    post("publish")
    assert live_name()
    assert state(post("unpublish")) == (None, True, "Chai Junction")
    with pytest.raises(BotNotLive):
        live_name()
    post("publish")
    assert live_name()


def test_publishing_without_changes_adds_no_version(
    client: TestClient, owner: dict[str, str], url: str, post: Any
) -> None:
    post("publish")
    post("publish")
    post("unpublish")
    post("publish")
    assert len(client.get(f"{url}/versions", headers=owner).json()) == 1


def test_publishing_after_a_rollback(post: Any, rename: Any) -> None:
    post("publish")
    rename("Second")
    post("publish")
    post("rollback", number=1)
    assert state(rename("Third")) == (1, True, "Third")
    assert state(post("publish")) == (3, False, "Third")


def test_unknown_version(client: TestClient, owner: dict[str, str], url: str, post: Any) -> None:
    post("publish")
    response = client.post(f"{url}/rollback", headers=owner, json={"number": 9})
    assert response.status_code == 404


def test_replies_record_their_version(
    client: TestClient, url: str, post: Any, live_name: Any, admin: psycopg.Connection
) -> None:
    post("publish")
    live_name()
    row = admin.execute(
        "select v.number from app.runs r join app.bot_versions v on v.id = r.bot_version_id"
        " where v.bot_id = %s",
        [url.split("/")[-1]],
    )
    assert row.fetchall() == [(1,)]


def test_deleting_a_published_bot(
    client: TestClient, owner: dict[str, str], url: str, post: Any, live_name: Any
) -> None:
    post("publish")
    live_name()
    assert client.delete(url, headers=owner).status_code == 204


@pytest.mark.anyio
@pytest.mark.parametrize("change", ["update app.bot_versions set number = 9", "delete from"])
async def test_versions_cannot_be_changed(change: str) -> None:
    query = change if change.startswith("update") else f"{change} app.bot_versions"
    with pytest.raises(DBAPIError, match="permission denied"):
        async with tenant_session(uuid4()) as session:
            await session.execute(text(query))
    await engine.dispose()


@pytest.mark.anyio
async def test_simultaneous_publishing() -> None:
    tenant_id = await get_or_create_workspace(uuid4())
    async with tenant_session(tenant_id) as session:
        bot_id = (await create_bot(session, tenant_id, BotSettings())).id

    async def attempt() -> None:
        async with tenant_session(tenant_id) as session:
            await publish(session, bot_id)

    await asyncio.gather(*(attempt() for _ in range(5)))
    async with tenant_session(tenant_id) as session:
        assert len(await list_versions(session, bot_id)) == 1
    await engine.dispose()

import asyncio
import json
import time
from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import psycopg
import pytest
from conftest import login
from fastapi.testclient import TestClient
from pydantic import SecretStr

from arkheaven.bots.service import create_bot
from arkheaven.bots.settings import BotSettings
from arkheaven.bots.versions import publish
from arkheaven.core.db import engine, tenant_session
from arkheaven.core.errors import AppError
from arkheaven.core.settings import settings
from arkheaven.identity.service import get_or_create_workspace
from arkheaven.runtime.limits import LIMITS, RateLimited, Scope
from arkheaven.runtime.service import BotNotLive, Suspended, open_reply

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("database")]

Ids = tuple[UUID, UUID]


@pytest.fixture
async def ids(monkeypatch: pytest.MonkeyPatch, admin: psycopg.Connection) -> AsyncIterator[Ids]:
    """A workspace on the free trial, and its published bot."""
    monkeypatch.setattr(settings, "trial_api_key", SecretStr("our-key"))
    tenant_id = await get_or_create_workspace(uuid4())
    async with tenant_session(tenant_id) as session:
        bot = await create_bot(session, tenant_id, BotSettings())
        await publish(session, bot.id)
    yield tenant_id, bot.id
    await engine.dispose()
    admin.execute("delete from app.trial_days")


def set_limits(admin: psycopg.Connection, ids: Ids, **limits: int) -> None:
    query = "update app.tenants set entitlements = %s::jsonb where id = %s"
    admin.execute(query, [json.dumps(limits), ids[0]])


async def send(ids: Ids, channel: str = "link", **senders: str) -> None:
    async with open_reply(*ids, channel, None, "Hi", senders):  # type: ignore[arg-type]
        pass


@pytest.mark.parametrize("scope", ["visitor", "ip", "api_key", "bot"])
async def test_limits_hold_for_simultaneous_messages(
    ids: Ids, admin: psycopg.Connection, scope: Scope
) -> None:
    set_limits(admin, ids, **{LIMITS[scope][0]: 3})
    senders = {} if scope == "bot" else {scope: "203.0.113.7"}
    if time.time() % 60 > 50:
        await asyncio.sleep(11)  # do not start a new minute halfway

    async def attempt() -> bool:
        try:
            await send(ids, **senders)
            return True
        except RateLimited:
            return False

    results = await asyncio.gather(*(attempt() for _ in range(8)))
    assert results.count(True) == 3

    # Refused messages leave nothing behind and use up no free replies.
    query = "select count(*) from app.conversations where bot_id = %s"
    assert admin.execute(query, [ids[1]]).fetchone() == (3,)
    query = "select trial_replies_left from app.tenants where id = %s"
    assert admin.execute(query, [ids[0]]).fetchone() == (7,)


async def test_one_visitor_does_not_use_up_anothers_limit(
    ids: Ids, admin: psycopg.Connection
) -> None:
    set_limits(admin, ids, max_visitor_messages=1)
    await send(ids, visitor="first", ip="203.0.113.7")
    with pytest.raises(RateLimited):
        await send(ids, visitor="first", ip="203.0.113.7")
    await send(ids, visitor="second", ip="203.0.113.7")


async def test_limit_ends_with_its_period(ids: Ids, admin: psycopg.Connection) -> None:
    set_limits(admin, ids, max_bot_messages=1)
    await send(ids)
    with pytest.raises(RateLimited):
        await send(ids)
    admin.execute(
        "update app.rate_counters set window_start = window_start - interval '1 day'"
        " where bot_id = %s",
        [ids[1]],
    )
    await send(ids)


async def test_test_chat_counts_towards_the_daily_limit(
    ids: Ids, admin: psycopg.Connection
) -> None:
    set_limits(admin, ids, max_bot_messages=1)
    await send(ids, "test")
    with pytest.raises(RateLimited):
        await send(ids)


async def test_a_limit_of_zero_lets_nothing_through(ids: Ids, admin: psycopg.Connection) -> None:
    set_limits(admin, ids, max_bot_messages=0)
    with pytest.raises(RateLimited):
        await send(ids)


@pytest.mark.parametrize("table", ["bots", "tenants"])
async def test_suspended_bots_and_workspaces_cannot_reply(
    ids: Ids, admin: psycopg.Connection, table: str
) -> None:
    row_id = ids[1] if table == "bots" else ids[0]
    query = f"update app.{table} set status = %s where id = %s"
    admin.execute(query, ["suspended", row_id])
    expected: dict[str, type[AppError]] = {"test": Suspended, "link": BotNotLive}
    for channel, error in expected.items():
        with pytest.raises(error):
            await send(ids, channel)

    admin.execute(query, ["active", row_id])
    await send(ids)


@pytest.mark.usefixtures("signing_key")
async def test_owner_is_told_about_the_limit(client: TestClient, admin: psycopg.Connection) -> None:
    owner = login()
    bot = client.post("/v1/bots", headers=owner, json={"name": "Cafe", "template": "cafe"}).json()
    workspace = client.get("/v1/me", headers=owner).json()["workspace"]["id"]
    set_limits(admin, (UUID(workspace), UUID(bot["id"])), max_bot_messages=0)
    url = f"/v1/bots/{bot['id']}/test-messages"
    response = client.post(url, headers=owner, json={"text": "Hi"})
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "rate_limited"

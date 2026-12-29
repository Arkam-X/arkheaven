from uuid import uuid4

import psycopg
import pytest
from conftest import login
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from arkheaven.bots.service import create_bot
from arkheaven.bots.settings import BotSettings
from arkheaven.bots.versions import list_versions, publish
from arkheaven.core.db import engine, tenant_session
from arkheaven.identity.service import get_or_create_workspace
from arkheaven.runtime.limits import count_message

pytestmark = pytest.mark.usefixtures("signing_key", "database")


def test_owner_cannot_reach_another_owners_bot(client: TestClient) -> None:
    cafe, salon = login(), login()
    body = {"name": "Cafe", "template": "cafe"}
    bot = client.post("/v1/bots", headers=cafe, json=body).json()
    url = f"/v1/bots/{bot['id']}"

    assert client.get("/v1/bots", headers=salon).json() == []
    assert client.get(url, headers=salon).status_code == 404
    assert client.patch(url, headers=salon, json={"name": "Hacked"}).status_code == 404
    assert client.delete(url, headers=salon).status_code == 404
    assert client.get(f"{url}/versions", headers=salon).status_code == 404
    for action in ("publish", "unpublish", "rollback"):
        response = client.post(f"{url}/{action}", headers=salon, json={"number": 1})
        assert response.status_code == 404
    assert client.get(url, headers=cafe).json() == bot


@pytest.mark.parametrize("path", ["/v1/bots", "/v1/templates"])
def test_login_is_required(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 401


@pytest.mark.anyio
async def test_versions_stay_with_their_tenant(admin: psycopg.Connection) -> None:
    cafe, salon = [await get_or_create_workspace(uuid4()) for _ in range(2)]
    bots = []
    for tenant_id in (cafe, salon):
        async with tenant_session(tenant_id) as session:
            bot = await create_bot(session, tenant_id, BotSettings())
            bots.append((await publish(session, bot.id)).id)

    async with tenant_session(salon) as session:
        assert len(await list_versions(session, bots[1])) == 1
        assert await list_versions(session, bots[0]) == []

    # Not even an administrator's mistake can make another tenant's version live.
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        admin.execute(
            "update app.bots set live_version_id ="
            " (select live_version_id from app.bots where id = %s) where id = %s",
            bots,
        )
    await engine.dispose()


@pytest.mark.anyio
async def test_message_counts_stay_with_their_tenant() -> None:
    cafe, salon = [await get_or_create_workspace(uuid4()) for _ in range(2)]
    async with tenant_session(cafe) as session:
        bot = await create_bot(session, cafe, BotSettings())
        await count_message(session, cafe, bot.id, {})

    async with tenant_session(salon) as session:
        assert await session.scalar(text("select count(*) from app.rate_counters")) == 0
    for tenant_id in (cafe, salon):
        with pytest.raises(DBAPIError):
            async with tenant_session(salon) as session:
                await count_message(session, tenant_id, bot.id, {})
    await engine.dispose()


@pytest.mark.anyio
async def test_public_lookup_gives_away_only_ids() -> None:
    cafe = await get_or_create_workspace(uuid4())
    async with tenant_session(cafe) as session:
        bot = await create_bot(session, cafe, BotSettings())
    async with engine.connect() as conn:
        found = await conn.execute(
            text("select * from app.bot_for_public_id(:id)"), {"id": bot.public_id}
        )
        assert [dict(row) for row in found.mappings()] == [{"tenant_id": cafe, "bot_id": bot.id}]
    await engine.dispose()

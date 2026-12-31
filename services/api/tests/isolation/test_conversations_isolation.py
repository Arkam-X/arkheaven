from uuid import UUID, uuid4

import psycopg
import pytest
from conftest import login
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from arkheaven.core.db import engine, tenant_session
from arkheaven.identity.service import get_or_create_workspace

pytestmark = pytest.mark.usefixtures("signing_key", "database")

TABLES = ("conversations", "messages", "runs", "usage_events", "leads")


def add_conversation(admin: psycopg.Connection, tenant_id: UUID) -> tuple[UUID, UUID]:
    """Add a row to every table. Returns the bot and the conversation."""
    ids = admin.execute(
        "with b as (insert into app.bots (tenant_id, public_id, draft_config)"
        "   values (%s, gen_random_uuid(), '{}') returning id, tenant_id)"
        " insert into app.conversations (tenant_id, bot_id, channel)"
        "   select tenant_id, id, 'test' from b returning bot_id, id",
        [tenant_id],
    )
    row = ids.fetchone()
    assert row
    values = {"tenant": tenant_id, "conversation": row[1]}
    for query in (
        "insert into app.messages (tenant_id, conversation_id, role, content)"
        " values (%(tenant)s, %(conversation)s, 'user', 'private')",
        "insert into app.runs (id, tenant_id, conversation_id)"
        " values (gen_random_uuid(), %(tenant)s, %(conversation)s)",
        "insert into app.usage_events"
        " (tenant_id, run_id, provider, model, input_tokens, output_tokens, est_cost)"
        " values (%(tenant)s, gen_random_uuid(), 'openai', 'x', 1, 1, 0)",
        "insert into app.leads (tenant_id, bot_id, conversation_id, client_id, name, contact,"
        "   message, consent_text)"
        " select tenant_id, bot_id, id, gen_random_uuid(), 'Asha', '9876543210', '', 'Yes'"
        " from app.conversations where id = %(conversation)s",
    ):
        admin.execute(query, values)
    return row[0], row[1]


@pytest.mark.anyio
async def test_tenants_see_only_their_own_rows(admin: psycopg.Connection) -> None:
    cafe, salon = [await get_or_create_workspace(uuid4()) for _ in range(2)]
    bot_id, conversation_id = add_conversation(admin, cafe)

    for tenant_id, expected in ((cafe, 1), (salon, 0)):
        async with tenant_session(tenant_id) as session:
            for table in TABLES:
                count = await session.scalar(text(f"select count(*) from app.{table}"))
                assert count == expected, table

    values = {"cafe": cafe, "salon": salon, "conversation": conversation_id, "bot": bot_id}
    for query in (
        # Pretending to be the other tenant, then linking to its conversation.
        "insert into app.messages (tenant_id, conversation_id, role, content)"
        " values (:cafe, :conversation, 'user', 'x')",
        "insert into app.messages (tenant_id, conversation_id, role, content)"
        " values (:salon, :conversation, 'user', 'x')",
        "insert into app.runs (id, tenant_id, conversation_id)"
        " values (gen_random_uuid(), :salon, :conversation)",
        "insert into app.leads (tenant_id, bot_id, client_id, name, contact, message, consent_text)"
        " values (:salon, :bot, gen_random_uuid(), 'x', 'x', 'x', 'x')",
    ):
        with pytest.raises(DBAPIError):
            async with tenant_session(salon) as session:
                await session.execute(text(query), values)
    await engine.dispose()


@pytest.mark.anyio
@pytest.mark.parametrize("change", ["delete from", "update"])
async def test_usage_cannot_be_changed(admin: psycopg.Connection, change: str) -> None:
    tenant_id = await get_or_create_workspace(uuid4())
    end = " set input_tokens = 0" if change == "update" else ""
    with pytest.raises(DBAPIError, match="permission denied"):
        async with tenant_session(tenant_id) as session:
            await session.execute(text(f"{change} app.usage_events{end}"))
    await engine.dispose()


def test_owner_cannot_chat_with_another_owners_bot(
    client: TestClient, admin: psycopg.Connection
) -> None:
    cafe, salon = login(), login()
    workspace = client.get("/v1/me", headers=cafe).json()["workspace"]["id"]
    bot_id, conversation_id = add_conversation(admin, workspace)
    url = f"/v1/bots/{bot_id}/test-messages"
    body = {"text": "Hi", "conversation_id": str(conversation_id)}

    assert client.post(url, headers=salon, json=body).status_code == 404
    assert client.post(url, json=body).status_code == 401

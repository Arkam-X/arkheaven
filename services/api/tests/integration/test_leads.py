import asyncio
from typing import Any
from uuid import UUID, uuid4

import httpx2
import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_public_chat import bot, claims, owner, post, refusal, visit  # noqa: F401

from arkheaven.core.db import engine, tenant_session
from arkheaven.leads.service import CONSENT_TEXT, NewLead, save_lead

pytestmark = pytest.mark.usefixtures("signing_key", "empty_queue")

URL = "/public/v1/leads"
Bot = dict[str, Any]
Headers = dict[str, str]


def form(**changes: Any) -> dict[str, Any]:
    return {
        "id": str(uuid4()),
        "name": "Asha",
        "contact": "+91 98765 43210",
        "message": "Is there parking?",
        "consent": True,
        **changes,
    }


def leave(client: TestClient, visitor: Headers, **changes: Any) -> httpx2.Response:
    return client.post(URL, headers=visitor, json=form(**changes))


def leads(admin: psycopg.Connection, bot: Bot) -> list[tuple[Any, ...]]:
    query = "select name, contact, message, conversation_id from app.leads where bot_id = %s"
    return admin.execute(query, [bot["id"]]).fetchall()


def workspace(client: TestClient, owner: Headers) -> UUID:
    return UUID(client.get("/v1/me", headers=owner).json()["workspace"]["id"])


def test_lead_is_saved_with_its_consent(
    client: TestClient,
    bot: Bot,
    admin: psycopg.Connection,
    caplog: pytest.LogCaptureFixture,
) -> None:
    visitor = visit(client, bot)
    post(client, visitor)
    assert leave(client, visitor).status_code == 204
    conversation_id = UUID(claims(visitor)["conversation_id"])
    assert leads(admin, bot) == [
        ("Asha", "+91 98765 43210", "Is there parking?", conversation_id),
    ]
    query = "select consent_text, now() - consent_at < '1 minute' from app.leads where bot_id = %s"
    assert admin.execute(query, [bot["id"]]).fetchone() == (CONSENT_TEXT, True)
    assert "98765" not in caplog.text


@pytest.mark.parametrize("consent", [False, None, "missing"])
def test_consent_is_required(
    client: TestClient,
    bot: Bot,
    admin: psycopg.Connection,
    consent: object,
) -> None:
    body = form(consent=consent)
    if consent == "missing":
        del body["consent"]
    assert client.post(URL, headers=visit(client, bot), json=body).status_code == 422
    assert leads(admin, bot) == []


@pytest.mark.parametrize(
    "contact", ["9876543210", "022-2345 6789", "(080) 1234.5678", "९८७६५४३२१०", "asha@example.com"]
)
def test_good_contacts(client: TestClient, bot: Bot, contact: str) -> None:
    assert leave(client, visit(client, bot), contact=contact).status_code == 204


@pytest.mark.parametrize(
    "contact", ["", "call me", "12345", "asha@", "1" * 16, "=1+1", "98765x4321"]
)
def test_bad_contacts(client: TestClient, bot: Bot, contact: str) -> None:
    assert leave(client, visit(client, bot), contact=contact).status_code == 422


def test_name_is_required(client: TestClient, bot: Bot) -> None:
    assert leave(client, visit(client, bot), name=" ").status_code == 422


def test_sending_twice_saves_one_lead(
    client: TestClient,
    bot: Bot,
    admin: psycopg.Connection,
) -> None:
    visitor, form_id = visit(client, bot), str(uuid4())
    assert [leave(client, visitor, id=form_id).status_code for _ in range(2)] == [204, 204]
    assert len(leads(admin, bot)) == 1


@pytest.mark.anyio
async def test_simultaneous_submits_save_one_lead(
    client: TestClient,
    owner: Headers,
    bot: Bot,
    admin: psycopg.Connection,
) -> None:
    tenant_id, bot_id = workspace(client, owner), UUID(bot["id"])
    client.__exit__(None, None, None)
    lead = NewLead.model_validate(form())

    async def submit() -> None:
        async with tenant_session(tenant_id) as session:
            await save_lead(session, tenant_id, bot_id, uuid4(), "203.0.113.7", lead)

    await asyncio.gather(*(submit() for _ in range(8)))
    await engine.dispose()
    client.__enter__()
    assert len(leads(admin, bot)) == 1
    query = "select count from app.rate_counters where bot_id = %s and scope = 'lead'"
    assert admin.execute(query, [bot["id"]]).fetchall() == [(1,)]


def test_limits_are_separate_from_messages(
    client: TestClient,
    owner: Headers,
    bot: Bot,
    admin: psycopg.Connection,
) -> None:
    admin.execute(
        "update app.tenants set entitlements ="
        """ '{"max_ip_messages": 0, "max_bot_messages": 0, "max_leads": 2}' where id = %s""",
        [workspace(client, owner)],
    )
    visitor = visit(client, bot)
    assert refusal(post(client, visitor)) == (429, "rate_limited")
    assert [leave(client, visitor).status_code for _ in range(2)] == [204, 204]
    assert refusal(leave(client, visit(client, bot))) == (429, "rate_limited")
    assert len(leads(admin, bot)) == 2


def test_token_and_published_bot_are_needed(
    client: TestClient,
    owner: Headers,
    bot: Bot,
) -> None:
    visitor = visit(client, bot)
    assert refusal(leave(client, {})) == (401, "unauthorized")
    assert refusal(leave(client, owner)) == (401, "unauthorized")
    client.post(f"/v1/bots/{bot['id']}/unpublish", headers=owner)
    assert refusal(leave(client, visitor)) == (403, "bot_not_live")


def test_lead_outlives_its_conversation_but_not_its_bot(
    client: TestClient,
    owner: Headers,
    bot: Bot,
    admin: psycopg.Connection,
) -> None:
    visitor = visit(client, bot)
    post(client, visitor)
    leave(client, visitor)
    admin.execute("delete from app.conversations where bot_id = %s", [bot["id"]])
    [(*_, conversation_id)] = leads(admin, bot)
    assert conversation_id is None

    leave(client, visitor)  # The conversation no longer exists.
    assert len(leads(admin, bot)) == 2
    assert client.delete(f"/v1/bots/{bot['id']}", headers=owner).status_code == 204
    assert leads(admin, bot) == []


@pytest.mark.anyio
async def test_leads_cannot_be_changed() -> None:
    with pytest.raises(DBAPIError, match="permission denied"):
        async with tenant_session(uuid4()) as session:
            await session.execute(text("update app.leads set consent_text = 'x'"))
    await engine.dispose()

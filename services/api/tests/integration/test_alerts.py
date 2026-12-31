import asyncio
from collections.abc import Iterator
from typing import Any
from uuid import UUID, uuid4

import httpx2
import psycopg
import pytest
from conftest import Serve, login, text_reply
from fastapi.testclient import TestClient
from pydantic import SecretStr
from test_conversations import provider
from test_indexing import make_retries_due, work
from test_leads import leads, leave, workspace
from test_public_chat import post, publish_bot, refusal, visit

from arkheaven.alerts import queue_key_email
from arkheaven.core.db import engine, tenant_session
from arkheaven.core.settings import settings

pytestmark = pytest.mark.usefixtures("signing_key", "empty_queue")

MAILBOX = "http://127.0.0.1:54324/api/v1"
Bot = dict[str, Any]
Headers = dict[str, str]


@pytest.fixture
def address() -> Iterator[str]:
    """The owner's own address. Its emails are deleted after the test."""
    address = f"owner-{uuid4()}@example.com"
    yield address
    httpx2.delete(f"{MAILBOX}/search", params={"query": f"to:{address}"}).raise_for_status()


@pytest.fixture
def owner(client: TestClient, serve: Serve, address: str) -> Headers:
    serve(provider(lambda request: text_reply("We open at 9.")))
    return login(email=address)


@pytest.fixture
def bot(client: TestClient, owner: Headers) -> Bot:
    return publish_bot(client, owner)


def inbox(address: str) -> list[dict[str, Any]]:
    response = httpx2.get(f"{MAILBOX}/search", params={"query": f"to:{address}"})
    ids = [message["ID"] for message in response.raise_for_status().json()["messages"]]
    return [httpx2.get(f"{MAILBOX}/message/{id}").raise_for_status().json() for id in ids]


def reject_key(serve: Serve, status: int = 401) -> None:
    serve(provider(lambda request: httpx2.Response(status, json={"error": {"message": "No"}})))


def test_new_lead_is_emailed_once(
    client: TestClient, bot: Bot, address: str, caplog: pytest.LogCaptureFixture
) -> None:
    visitor, form_id = visit(client, bot), str(uuid4())
    for _ in range(2):
        response = leave(
            client, visitor, id=form_id, contact="asha@example.com", message="क्या पार्किंग है?"
        )
        assert response.status_code == 204
    assert inbox(address) == []  # The visitor does not wait for this.

    work(client)
    [email] = inbox(address)
    assert email["Subject"] == "New enquiry from Cafe"
    assert email["From"]["Address"] == "alerts@arkheaven.test"
    assert [reply["Address"] for reply in email["ReplyTo"]] == ["asha@example.com"]
    for detail in ("Asha", "asha@example.com", "क्या पार्किंग है?"):
        assert detail in email["Text"]
        assert detail not in caplog.text


def test_visitor_cannot_add_headers(client: TestClient, bot: Bot, address: str) -> None:
    leave(client, visit(client, bot), name="Asha\r\nBcc: other@example.com", contact="9876543210")
    work(client)
    [email] = inbox(address)
    assert (email["Bcc"] or [], email["ReplyTo"]) == ([], [])


def test_name_with_a_line_break_still_sends(
    client: TestClient, owner: Headers, bot: Bot, address: str
) -> None:
    client.patch(f"/v1/bots/{bot['id']}", headers=owner, json={"name": "Asha\nCafe"})
    client.post(f"/v1/bots/{bot['id']}/publish", headers=owner)
    leave(client, visit(client, bot))
    work(client)
    assert [email["Subject"] for email in inbox(address)] == ["New enquiry from Asha Cafe"]


def test_mail_failure_is_retried_and_keeps_the_lead(
    client: TestClient,
    bot: Bot,
    address: str,
    admin: psycopg.Connection,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with monkeypatch.context() as broken:
        broken.setattr(settings, "smtp_port", 1)
        assert leave(client, visit(client, bot)).status_code == 204
        work(client)
    assert inbox(address) == []
    assert len(leads(admin, bot)) == 1
    assert "an alert email failed" in caplog.text
    assert address not in caplog.text

    make_retries_due(admin)
    work(client)
    assert len(inbox(address)) == 1


def test_deleted_lead_is_not_emailed(
    client: TestClient, bot: Bot, address: str, admin: psycopg.Connection
) -> None:
    leave(client, visit(client, bot))
    admin.execute("delete from app.leads where bot_id = %s", [bot["id"]])
    work(client)
    assert inbox(address) == []


def test_lead_is_emailed_after_unpublishing(
    client: TestClient, owner: Headers, bot: Bot, address: str
) -> None:
    leave(client, visit(client, bot))
    client.post(f"/v1/bots/{bot['id']}/unpublish", headers=owner)
    work(client)
    assert len(inbox(address)) == 1


def test_owner_can_turn_alerts_off(
    client: TestClient, owner: Headers, bot: Bot, address: str
) -> None:
    client.patch(f"/v1/bots/{bot['id']}", headers=owner, json={"alert_email": None})
    client.post(f"/v1/bots/{bot['id']}/publish", headers=owner)
    assert leave(client, visit(client, bot)).status_code == 204
    work(client)
    assert inbox(address) == []


@pytest.mark.parametrize(("status", "reason"), [(401, "rejected your key"), (402, "no credit")])
def test_key_problem_is_emailed_once_a_day(
    client: TestClient,
    owner: Headers,
    bot: Bot,
    address: str,
    serve: Serve,
    admin: psycopg.Connection,
    status: int,
    reason: str,
) -> None:
    reject_key(serve, status)
    for _ in range(3):
        post(client, visit(client, bot))
    work(client)
    [email] = inbox(address)
    assert email["Subject"] == "Cafe cannot reply to visitors"
    assert reason in email["Text"]

    admin.execute(
        "update app.tenants set key_alert_at = now() - interval '25 hours' where id = %s",
        [workspace(client, owner)],
    )
    post(client, visit(client, bot))
    work(client)
    assert len(inbox(address)) == 2


def test_missing_key_is_emailed(client: TestClient, owner: Headers, bot: Bot, address: str) -> None:
    [key] = client.get("/v1/credentials", headers=owner).json()
    client.delete(f"/v1/credentials/{key['id']}", headers=owner)
    for _ in range(2):
        assert refusal(post(client, visit(client, bot))) == (503, "cannot_reply")
    work(client)
    [email] = inbox(address)
    assert "no AI key" in email["Text"]


def test_no_email_for_what_the_owner_sees_or_cannot_fix(
    client: TestClient, owner: Headers, bot: Bot, address: str, serve: Serve
) -> None:
    reject_key(serve)
    client.post(f"/v1/bots/{bot['id']}/test-messages", headers=owner, json={"text": "Hi"})
    reject_key(serve, 500)  # the provider is down
    post(client, visit(client, bot))
    work(client)
    assert inbox(address) == []


def test_no_email_when_our_trial_key_fails(
    client: TestClient,
    owner: Headers,
    address: str,
    serve: Serve,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "trial_api_key", SecretStr("our-own-trial-key"))
    bot = client.post("/v1/bots", headers=owner, json={"name": "Cafe", "template": "cafe"}).json()
    client.post(f"/v1/bots/{bot['id']}/publish", headers=owner)
    reject_key(serve)
    post(client, visit(client, bot))
    work(client)
    assert inbox(address) == []


@pytest.mark.anyio
async def test_simultaneous_failures_cause_one_email(
    client: TestClient, owner: Headers, bot: Bot, admin: psycopg.Connection
) -> None:
    tenant_id, bot_id = workspace(client, owner), UUID(bot["id"])
    client.__exit__(None, None, None)

    async def fail() -> None:
        async with tenant_session(tenant_id) as session:
            await queue_key_email(session, tenant_id, bot_id, "key")

    await asyncio.gather(*(fail() for _ in range(8)))
    await engine.dispose()
    client.__enter__()
    query = "select count(*) from jobs.procrastinate_jobs where args->>'tenant_id' = %s"
    assert admin.execute(query, [str(tenant_id)]).fetchone() == (1,)

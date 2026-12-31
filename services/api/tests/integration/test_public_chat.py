import asyncio
import time
from typing import Any
from uuid import UUID, uuid4

import httpx2
import jwt
import psycopg
import pytest
from conftest import Serve, login, text_reply
from fastapi.testclient import TestClient
from test_conversations import KEY, messages, provider, runs, send

from arkheaven.channels.sessions import KEY as SESSION_KEY
from arkheaven.core.db import engine
from arkheaven.leads.service import CONSENT_TEXT
from arkheaven.runtime.limits import RateLimited, hash_subject
from arkheaven.runtime.service import AlreadySent, ConversationBusy, open_reply

pytestmark = pytest.mark.usefixtures("signing_key", "empty_queue")

URL = "/public/v1/messages"
LOOK = ("name", "welcome_message", "colour", "allowed_domains")


@pytest.fixture
def owner(client: TestClient, serve: Serve) -> dict[str, str]:
    serve(provider(lambda request: text_reply("We open at 9.")))
    return login()


@pytest.fixture
def bot(client: TestClient, owner: dict[str, str]) -> dict[str, Any]:
    return publish_bot(client, owner)


def publish_bot(client: TestClient, owner: dict[str, str]) -> dict[str, Any]:
    client.post("/v1/credentials", headers=owner, json={"provider": "openai", "key": KEY})
    body = {"name": "Cafe", "template": "cafe"}
    bot: dict[str, Any] = client.post("/v1/bots", headers=owner, json=body).json()
    assert client.post(f"/v1/bots/{bot['id']}/publish", headers=owner).status_code == 200
    return bot


def visit(client: TestClient, bot: dict[str, Any]) -> dict[str, str]:
    """Headers for a new visitor."""
    response = client.post(f"/public/v1/bots/{bot['public_id']}/sessions", json={})
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def read(client: TestClient, visitor: dict[str, str]) -> list[str]:
    response = client.get(URL, headers=visitor)
    assert response.status_code == 200, response.text
    return [message["content"] for message in response.json()]


def claims(visitor: dict[str, str]) -> dict[str, Any]:
    token = visitor["Authorization"].removeprefix("Bearer ")
    decoded: dict[str, Any] = jwt.decode(token, options={"verify_signature": False})
    return decoded


def signed(changes: dict[str, Any], key: bytes = SESSION_KEY) -> dict[str, str]:
    return {"Authorization": f"Bearer {jwt.encode(changes, key, algorithm='HS256')}"}


def refusal(response: httpx2.Response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def post(client: TestClient, visitor: dict[str, str], text: str = "Hi") -> httpx2.Response:
    return client.post(URL, headers=visitor, json={"id": str(uuid4()), "text": text})


def test_visitor_chats_with_the_published_bot(client: TestClient, bot: dict[str, Any]) -> None:
    visitor = visit(client, bot)
    assert read(client, visitor) == []

    events = send(client, visitor, URL, "Open?", id=str(uuid4()))
    assert events[0] == ("token", {"text": "We open at 9."})
    assert events[-1][0] == "done"
    send(client, visitor, URL, "And Sunday?", id=str(uuid4()))
    assert read(client, visitor) == ["Open?", "We open at 9.", "And Sunday?", "We open at 9."]


def test_page_shows_only_the_published_look(
    client: TestClient, owner: dict[str, str], bot: dict[str, Any]
) -> None:
    changes = {"name": "Draft name", "colour": "#ff0000"}
    client.patch(f"/v1/bots/{bot['id']}", headers=owner, json=changes)
    settings = bot["settings"]
    look = {name: settings[name] for name in LOOK} | {"consent_text": CONSENT_TEXT}
    url = f"/public/v1/bots/{bot['public_id']}"
    assert client.get(url).json() == look

    client.post(f"/v1/bots/{bot['id']}/unpublish", headers=owner)
    assert refusal(client.get(url)) == (403, "bot_not_live")


def test_visitors_read_only_their_own_conversation(client: TestClient, bot: dict[str, Any]) -> None:
    first, second = visit(client, bot), visit(client, bot)
    send(client, first, URL, "My secret", id=str(uuid4()))
    send(client, second, URL, "Hello", id=str(uuid4()))
    assert read(client, second) == ["Hello", "We open at 9."]


def test_token_works_for_one_bot(
    client: TestClient, bot: dict[str, Any], admin: psycopg.Connection
) -> None:
    other_bot = publish_bot(client, login())
    visitor = visit(client, bot)
    send(client, visitor, URL, "My secret", id=str(uuid4()))
    # Even if we signed a token that mixed them up, it could not read or add to the conversation.
    mixed = signed({**claims(visitor), "bot": other_bot["public_id"]})
    assert read(client, mixed) == []
    assert refusal(post(client, mixed)) == (404, "not_found")
    assert len(messages(admin, claims(visitor)["conversation_id"])) == 2


@pytest.mark.parametrize(
    "case", ["missing", "altered", "expired", "no expiry", "unsigned", "other key", "owner"]
)
def test_bad_tokens_are_refused(
    client: TestClient, bot: dict[str, Any], owner: dict[str, str], case: str
) -> None:
    visitor = visit(client, bot)
    good = claims(visitor)
    header, _, signature = visitor["Authorization"].split(".")
    changed = signed({**good, "conversation_id": str(uuid4())})["Authorization"].split(".")[1]
    bad: dict[str, str] = {
        "missing": {},
        "altered": {"Authorization": f"{header}.{changed}.{signature}"},
        "expired": signed({**good, "exp": time.time() - 1}),
        "no expiry": signed({name: good[name] for name in good if name != "exp"}),
        "unsigned": {"Authorization": f"Bearer {jwt.encode(good, '', algorithm='none')}"},
        "other key": signed(good, b"another key that is thirty-two bytes"),
        "owner": owner,
    }[case]
    assert refusal(client.get(URL, headers=bad)) == (401, "unauthorized")
    assert refusal(post(client, bad)) == (401, "unauthorized")


def test_visitor_token_does_not_open_the_studio(client: TestClient, bot: dict[str, Any]) -> None:
    assert client.get("/v1/bots", headers=visit(client, bot)).status_code == 401


def test_token_lasts_a_day(client: TestClient, bot: dict[str, Any]) -> None:
    assert claims(visit(client, bot))["exp"] == pytest.approx(time.time() + 24 * 3600, abs=60)


def test_retried_message_is_answered_once(
    client: TestClient, bot: dict[str, Any], serve: Serve
) -> None:
    visitor = visit(client, bot)
    requests = serve(provider(lambda request: text_reply("Yes")))
    message_id = str(uuid4())
    send(client, visitor, URL, "Open?", id=message_id)
    calls = len(requests)
    retry = client.post(URL, headers=visitor, json={"id": message_id, "text": "Open?"})
    assert refusal(retry) == (409, "already_sent")
    assert len(requests) == calls
    assert read(client, visitor) == ["Open?", "Yes"]

    send(client, visitor, URL, "Sure?", id=str(uuid4()))  # the refusal did not block the chat


@pytest.mark.anyio
async def test_simultaneous_retries_are_answered_once(
    client: TestClient, owner: dict[str, str], bot: dict[str, Any], admin: psycopg.Connection
) -> None:
    tenant_id = UUID(client.get("/v1/me", headers=owner).json()["workspace"]["id"])
    conversation_id, message_id = uuid4(), uuid4()
    client.__exit__(None, None, None)

    async def attempt() -> bool:
        try:
            async with open_reply(
                tenant_id, UUID(bot["id"]), "link", conversation_id, "Hi", client_id=message_id
            ):
                return True
        except (AlreadySent, ConversationBusy):
            return False

    results = await asyncio.gather(*(attempt() for _ in range(8)))
    await engine.dispose()
    client.__enter__()
    assert results.count(True) == 1
    assert messages(admin, conversation_id) == [("user", "Hi")]


def test_visitor_limit(
    client: TestClient, owner: dict[str, str], bot: dict[str, Any], admin: psycopg.Connection
) -> None:
    workspace = client.get("/v1/me", headers=owner).json()["workspace"]["id"]
    admin.execute(
        "update app.tenants set entitlements ="
        """ '{"max_visitor_messages": 1, "max_ip_messages": 2}' where id = %s""",
        [workspace],
    )
    first = visit(client, bot)
    assert post(client, first).status_code == 200
    assert refusal(post(client, first)) == (RateLimited.status, RateLimited.code)
    assert post(client, visit(client, bot)).status_code == 200
    # A third visitor at the same address.
    assert refusal(post(client, visit(client, bot))) == (429, "rate_limited")

    query = "select subject_hash from app.rate_counters where bot_id = %s and scope = 'ip'"
    expected = hash_subject(UUID(bot["id"]), "ip", "203.0.113.7")
    assert admin.execute(query, [bot["id"]]).fetchall() == [(expected,)]


def test_unknown_bot(client: TestClient) -> None:
    assert refusal(client.post("/public/v1/bots/nope/sessions", json={})) == (404, "not_found")


def test_unpublished_bot_does_not_answer(
    client: TestClient, owner: dict[str, str], bot: dict[str, Any]
) -> None:
    visitor = visit(client, bot)
    client.post(f"/v1/bots/{bot['id']}/unpublish", headers=owner)
    assert refusal(post(client, visitor)) == (403, "bot_not_live")
    sessions = f"/public/v1/bots/{bot['public_id']}/sessions"
    assert refusal(client.post(sessions, json={})) == (403, "bot_not_live")


def test_visitors_do_not_hear_about_the_owners_key(
    client: TestClient,
    owner: dict[str, str],
    bot: dict[str, Any],
    serve: Serve,
    admin: psycopg.Connection,
) -> None:
    visitor = visit(client, bot)
    serve(provider(lambda request: httpx2.Response(401)))
    [(name, error)] = send(client, visitor, URL, "Hi", id=str(uuid4()))
    assert (name, error["code"]) == ("error", "model_unavailable")
    # We still keep the real reason.
    assert runs(admin, claims(visitor)["conversation_id"]) == [("failed", "key_rejected")]

    for credential in client.get("/v1/credentials", headers=owner).json():
        client.delete(f"/v1/credentials/{credential['id']}", headers=owner)
    assert refusal(post(client, visitor)) == (503, "cannot_reply")


@pytest.mark.parametrize("changes", [{"text": " "}, {"text": "x" * 2001}, {"id": "1"}])
def test_bad_messages(client: TestClient, bot: dict[str, Any], changes: dict[str, str]) -> None:
    body = {"id": str(uuid4()), "text": "Hi", **changes}
    response = client.post(URL, headers=visit(client, bot), json=body)
    assert response.status_code == 422

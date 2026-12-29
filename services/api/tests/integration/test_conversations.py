import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID, uuid4

import httpx2
import psycopg
import pytest
from conftest import Answer, Serve, login, model_reply, text_reply
from fastapi.testclient import TestClient

from arkheaven.core.db import engine
from arkheaven.knowledge.embeddings import DIMENSIONS
from arkheaven.main import app
from arkheaven.models.client import ModelError
from arkheaven.runtime.events import Done
from arkheaven.runtime.service import ConversationBusy, open_reply, write_reply

pytestmark = pytest.mark.usefixtures("signing_key", "database")

KEY = "sk-test-0123456789abcdefghij-WXYZ"


def provider(answer: Answer) -> Answer:
    """Embeds everything the same way, and lets the test answer the chat calls."""

    def respond(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/embeddings"):
            count = len(json.loads(request.content)["input"])
            data = [{"index": i, "embedding": [1.0] * DIMENSIONS} for i in range(count)]
            return httpx2.Response(200, json={"data": data})
        return answer(request)

    return respond


@pytest.fixture
def owner(client: TestClient, serve: Serve) -> dict[str, str]:
    """An owner with an OpenAI key and a cafe bot."""
    serve(provider(lambda request: text_reply("Hi")))
    headers = login()
    client.post("/v1/bots", headers=headers, json={"name": "Cafe", "template": "cafe"})
    client.post("/v1/credentials", headers=headers, json={"provider": "openai", "key": KEY})
    return headers


@pytest.fixture
def url(client: TestClient, owner: dict[str, str]) -> str:
    [bot] = client.get("/v1/bots", headers=owner).json()
    return f"/v1/bots/{bot['id']}/test-messages"


@pytest.fixture
def ids(client: TestClient, owner: dict[str, str], url: str) -> tuple[UUID, UUID]:
    """The workspace and the bot."""
    workspace = client.get("/v1/me", headers=owner).json()["workspace"]["id"]
    return UUID(workspace), UUID(url.split("/")[3])


def send(
    client: TestClient, owner: dict[str, str], url: str, text: str, **body: Any
) -> list[tuple[str, Any]]:
    response = client.post(url, headers=owner, json={"text": text, **body})
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    events = []
    for block in response.text.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((fields["event"], json.loads(fields["data"])))
    return events


def messages(admin: psycopg.Connection, conversation_id: Any) -> list[tuple[Any, ...]]:
    query = "select role, content from app.messages where conversation_id = %s order by position"
    return admin.execute(query, [conversation_id]).fetchall()


def runs(admin: psycopg.Connection, conversation_id: Any) -> list[tuple[Any, ...]]:
    query = "select status, error from app.runs where conversation_id = %s order by started_at"
    return admin.execute(query, [conversation_id]).fetchall()


def is_free(admin: psycopg.Connection, conversation_id: Any) -> bool:
    query = "select active_run_id is null from app.conversations where id = %s"
    row = admin.execute(query, [conversation_id]).fetchone()
    assert row
    return bool(row[0])


def test_reply_is_streamed_and_saved(
    client: TestClient,
    owner: dict[str, str],
    url: str,
    ids: tuple[UUID, UUID],
    serve: Serve,
    admin: psycopg.Connection,
) -> None:
    tenant_id, bot_id = ids
    document = admin.execute(
        "insert into app.documents (tenant_id, bot_id, source_type, title, content, status)"
        " values (%s, %s, 'text', 'Menu', 'x', 'ready') returning id",
        [tenant_id, bot_id],
    ).fetchone()
    assert document
    admin.execute(
        "insert into app.chunks (tenant_id, bot_id, document_id, heading, text, embedding)"
        " values (%s, %s, %s, 'Menu > Chai', 'Rs 35', %s::extensions.vector)",
        [tenant_id, bot_id, document[0], str([1.0] * DIMENSIONS)],
    )
    requests = serve(provider(lambda request: text_reply("Chai ₹35 ki hai [1].")))
    *tokens, sources, done = send(client, owner, url, "chai kitne ki hai?")

    assert "".join(data["text"] for name, data in tokens if name == "token") == "Chai ₹35 ki hai."
    source = {"document_id": str(document[0]), "heading": "Menu > Chai"}
    assert sources == ("sources", [source])
    assert done[0] == "done"

    conversation_id = done[1]["conversation_id"]
    assert messages(admin, conversation_id) == [
        ("user", "chai kitne ki hai?"),
        ("assistant", "Chai ₹35 ki hai."),
    ]
    saved = admin.execute(
        "select sources from app.messages where conversation_id = %s and role = 'assistant'",
        [conversation_id],
    )
    assert saved.fetchone() == ([source],)
    assert runs(admin, conversation_id) == [("done", None)]
    usage = admin.execute(
        "select provider, model, input_tokens, output_tokens, est_cost::float"
        " from app.usage_events where tenant_id = %s",
        [tenant_id],
    )
    assert usage.fetchall() == [("openai", "gpt-6-luna", 10, 2, 0.000002)]
    assert is_free(admin, conversation_id)
    assert requests[-1].headers["Authorization"] == f"Bearer {KEY}"


def test_conversation_remembers_earlier_messages(
    client: TestClient, owner: dict[str, str], url: str, serve: Serve
) -> None:
    conversation = send(client, owner, url, "Do you have chai?")[-1][1]
    requests = serve(provider(lambda request: text_reply("Rs 35")))
    assert send(client, owner, url, "How much?", **conversation)[-1] == ("done", conversation)

    system, *rest = json.loads(requests[-1].content)["messages"]
    assert [m["content"] for m in rest] == ["Do you have chai?", "Hi", "How much?"]


def test_history_stays_in_order_when_the_clock_goes_back(
    client: TestClient, owner: dict[str, str], url: str, serve: Serve, admin: psycopg.Connection
) -> None:
    requests = serve(provider(lambda request: text_reply("Yes")))
    conversation_id = send(client, owner, url, "First")[-1][1]["conversation_id"]
    admin.execute(
        "update app.messages set created_at = now() + interval '1 hour' where conversation_id = %s",
        [conversation_id],
    )
    send(client, owner, url, "Second", conversation_id=conversation_id)
    send(client, owner, url, "Third", conversation_id=conversation_id)
    sent = [m["content"] for m in json.loads(requests[-1].content)["messages"]]
    assert [text for text in sent if text in ("First", "Second", "Third")] == [
        "First",
        "Second",
        "Third",
    ]


def test_provider_error_is_reported_and_the_chat_continues(
    client: TestClient,
    owner: dict[str, str],
    url: str,
    serve: Serve,
    admin: psycopg.Connection,
    caplog: pytest.LogCaptureFixture,
) -> None:
    serve(provider(lambda request: httpx2.Response(401, json={"error": {"message": KEY}})))
    [(name, error)] = send(client, owner, url, "private question")
    assert name == "error"
    assert error["code"] == "key_rejected"
    conversation_id = error["conversation_id"]
    assert runs(admin, conversation_id) == [("failed", "key_rejected")]

    # The connection drops after the first words.
    words: dict[str, object] = {"choices": [{"delta": {"content": "We are"}}]}
    serve(provider(lambda request: model_reply(words, done=False)))
    events = send(client, owner, url, "Open?", conversation_id=conversation_id)
    assert [name for name, _ in events] == ["token", "error"]

    serve(provider(lambda request: text_reply("Yes")))
    send(client, owner, url, "Hello?", conversation_id=conversation_id)
    assert [content for _, content in messages(admin, conversation_id)] == [
        "private question",
        "Open?",
        "We are",
        "Hello?",
        "Yes",
    ]
    assert "private question" not in caplog.text
    assert KEY not in caplog.text


def test_second_message_during_a_reply_is_refused(
    client: TestClient, owner: dict[str, str], url: str, admin: psycopg.Connection
) -> None:
    conversation = send(client, owner, url, "Hi")[-1][1]
    conversation_id = conversation["conversation_id"]
    # As a server that crashed in the middle of a reply would leave it.
    [run_id] = admin.execute(
        "insert into app.runs (id, tenant_id, conversation_id)"
        " select gen_random_uuid(), tenant_id, id from app.conversations where id = %s"
        " returning id",
        [conversation_id],
    ).fetchone() or [None]
    admin.execute(
        "update app.conversations set active_run_id = %s, lease_until = now() + interval '5 s'"
        " where id = %s",
        [run_id, conversation_id],
    )
    refused = client.post(url, headers=owner, json={"text": "Hello?", **conversation})
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "conversation_busy"

    admin.execute(
        "update app.conversations set lease_until = now() - interval '1 s' where id = %s",
        [conversation_id],
    )
    assert send(client, owner, url, "Hello?", **conversation)[-1][0] == "done"
    assert runs(admin, conversation_id) == [
        ("done", None),
        ("failed", "interrupted"),
        ("done", None),
    ]


@pytest.mark.anyio
async def test_only_one_of_many_simultaneous_messages_gets_through(
    client: TestClient, owner: dict[str, str], url: str, ids: tuple[UUID, UUID]
) -> None:
    conversation_id = UUID(send(client, owner, url, "Hi")[-1][1]["conversation_id"])
    client.__exit__(None, None, None)  # so that this test's own event loop gets the connections
    everyone_tried = asyncio.Barrier(6)

    async def attempt() -> bool:
        try:
            async with open_reply(*ids, "test", conversation_id, "Hello?"):
                await everyone_tried.wait()
            return True
        except ConversationBusy:
            await everyone_tried.wait()
            return False

    results = await asyncio.gather(*(attempt() for _ in range(6)))
    await engine.dispose()
    client.__enter__()
    assert results.count(True) == 1


@pytest.mark.anyio
@pytest.mark.parametrize("status", [200, 401])
async def test_conversation_is_free_before_the_visitor_hears_the_reply_ended(
    client: TestClient,
    ids: tuple[UUID, UUID],
    serve: Serve,
    admin: psycopg.Connection,
    status: int,
) -> None:
    client.__exit__(None, None, None)
    serve(provider(lambda request: text_reply("Yes") if status == 200 else httpx2.Response(401)))
    async with open_reply(*ids, "test", None, "Open?") as reply:
        try:
            async for event in write_reply(reply):
                if isinstance(event, Done):
                    assert is_free(admin, reply.conversation_id)
        except ModelError:
            assert is_free(admin, reply.conversation_id)
    await engine.dispose()
    client.__enter__()
    assert runs(admin, reply.conversation_id) == [
        ("done", None) if status == 200 else ("failed", "key_rejected")
    ]


@pytest.mark.anyio
async def test_visitor_leaving_saves_the_reply_so_far(
    client: TestClient,
    owner: dict[str, str],
    url: str,
    serve: Serve,
    admin: psycopg.Connection,
) -> None:
    conversation = send(client, owner, url, "Hi")[-1][1]
    client.__exit__(None, None, None)
    closed = asyncio.Event()
    left = asyncio.Event()

    class EndlessReply(httpx2.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            chunk = {"choices": [{"delta": {"content": "We are open"}}]}
            yield f"data: {json.dumps(chunk)}\n\n".encode()
            await asyncio.sleep(30)

        async def aclose(self) -> None:
            closed.set()

    serve(provider(lambda request: httpx2.Response(200, stream=EndlessReply())))
    body = json.dumps({"text": "Open?", **conversation}).encode()
    received = [{"type": "http.request", "body": body, "more_body": False}]

    async def receive() -> dict[str, Any]:
        if received:
            return received.pop()
        await left.wait()
        return {"type": "http.disconnect"}

    async def send_to_visitor(message: Any) -> None:
        if b"We are" in message.get("body", b""):
            left.set()

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": url,
        "raw_path": url.encode(),
        "query_string": b"",
        "headers": [
            (b"authorization", owner["Authorization"].encode()),
            (b"content-type", b"application/json"),
        ],
    }
    async with asyncio.timeout(10):
        await app(scope, receive, send_to_visitor)
        await closed.wait()
    await engine.dispose()
    client.__enter__()

    conversation_id = conversation["conversation_id"]
    assert messages(admin, conversation_id)[-1] == ("assistant", "We are open")
    assert runs(admin, conversation_id)[-1] == ("cancelled", None)
    assert is_free(admin, conversation_id)


def test_conversation_deleted_during_a_reply(
    client: TestClient, owner: dict[str, str], url: str, serve: Serve, admin: psycopg.Connection
) -> None:
    conversation = send(client, owner, url, "Hi")[-1][1]

    def delete_then_reply(request: httpx2.Request) -> httpx2.Response:
        admin.execute(
            "delete from app.conversations where id = %s", [conversation["conversation_id"]]
        )
        return text_reply("Hi")

    serve(provider(delete_then_reply))
    assert send(client, owner, url, "Hello?", **conversation)[-1][0] == "done"


def test_late_reply_does_not_disturb_the_next_one(
    client: TestClient, owner: dict[str, str], url: str, serve: Serve, admin: psycopg.Connection
) -> None:
    conversation = send(client, owner, url, "Hi")[-1][1]
    conversation_id = conversation["conversation_id"]

    def next_reply_takes_over(request: httpx2.Request) -> httpx2.Response:
        admin.execute(
            "update app.conversations set active_run_id = gen_random_uuid() where id = %s",
            [conversation_id],
        )
        return text_reply("Too late")

    serve(provider(next_reply_takes_over))
    send(client, owner, url, "Hello?", **conversation)
    assert not is_free(admin, conversation_id)
    assert messages(admin, conversation_id)[-1] == ("user", "Hello?")


def test_owners_choice_of_model_is_used(
    client: TestClient, owner: dict[str, str], url: str, serve: Serve
) -> None:
    bot_url = url.removesuffix("/test-messages")
    model = {"provider": "gemini", "id": "gemini-3.5-flash-lite"}
    client.patch(bot_url, headers=owner, json={"model": model})
    refused = client.post(url, headers=owner, json={"text": "Hi"})
    assert (refused.status_code, refused.json()["error"]["code"]) == (400, "key_needed")

    client.post("/v1/credentials", headers=owner, json={"provider": "gemini", "key": KEY})
    requests = serve(provider(lambda request: text_reply("Hi")))
    send(client, owner, url, "Hi")
    assert json.loads(requests[-1].content)["model"] == "gemini-3.5-flash-lite"


@pytest.mark.parametrize("body", [{"text": "  "}, {"text": "x" * 2001}, {}])
def test_bad_messages(
    client: TestClient, owner: dict[str, str], url: str, body: dict[str, str]
) -> None:
    assert client.post(url, headers=owner, json=body).status_code == 422


def test_unknown_conversation(client: TestClient, owner: dict[str, str], url: str) -> None:
    body = {"text": "Hi", "conversation_id": str(uuid4())}
    assert client.post(url, headers=owner, json=body).status_code == 404

import json
import logging
from collections.abc import Callable

import httpx2
import pytest

from arkheaven.knowledge.embeddings import EmbeddingError, embed_passages, embed_query

pytestmark = pytest.mark.anyio

Answer = Callable[[httpx2.Request], httpx2.Response]
Serve = Callable[[Answer], list[httpx2.Request]]


@pytest.fixture
def serve(monkeypatch: pytest.MonkeyPatch) -> Serve:
    """Answer HTTP calls with a function and return the list of requests it receives."""

    def start(answer: Answer) -> list[httpx2.Request]:
        requests: list[httpx2.Request] = []

        async def handle(self: object, request: httpx2.Request) -> httpx2.Response:
            requests.append(request)
            return answer(request)

        monkeypatch.setattr(httpx2.AsyncHTTPTransport, "handle_async_request", handle)
        return requests

    return start


def vectors(request: httpx2.Request) -> httpx2.Response:
    """One vector per text, holding the text's length, listed in reverse order."""
    texts = json.loads(request.content)["input"]
    data = [{"index": i, "embedding": [float(len(t))] * 768} for i, t in enumerate(texts)]
    return httpx2.Response(200, json={"data": data[::-1]})


async def test_query_and_passages_get_their_own_prefix(serve: Serve) -> None:
    requests = serve(vectors)
    await embed_query("chai?")
    await embed_passages(["Masala chai Rs 35"])

    query, passage = (json.loads(r.content)["input"] for r in requests)
    assert query == ["task: search result | query: chai?"]
    assert passage == ["title: none | text: Masala chai Rs 35"]
    assert requests[0].headers["Authorization"] == "Bearer test-key"


async def test_passages_are_batched_and_keep_their_order(serve: Serve) -> None:
    requests = serve(vectors)
    texts = ["x" * n for n in range(70)]
    result = await embed_passages(texts)

    assert [len(json.loads(r.content)["input"]) for r in requests] == [32, 32, 6]
    lengths = [vector[0] for vector in result]
    assert lengths == sorted(lengths) and len(set(lengths)) == 70


async def test_no_passages_makes_no_call(serve: Serve) -> None:
    requests = serve(vectors)
    assert await embed_passages([]) == []
    assert requests == []


def refuse_connection(request: httpx2.Request) -> httpx2.Response:
    raise httpx2.ConnectError("refused")


@pytest.mark.parametrize(
    "answer",
    [
        refuse_connection,
        lambda request: httpx2.Response(401, json={"error": "bad key: test-key"}),
        lambda request: httpx2.Response(200, text="not json"),
        lambda request: httpx2.Response(200, json={"error": "no data"}),
        lambda request: httpx2.Response(200, json={"data": []}),
        lambda request: httpx2.Response(
            200, json={"data": [{"index": 0, "embedding": [0.1] * 1536}]}
        ),
    ],
    ids=["offline", "bad-key", "not-json", "no-data", "missing-vector", "wrong-size"],
)
async def test_failures_give_a_clear_error_without_leaking(
    serve: Serve, caplog: pytest.LogCaptureFixture, answer: Answer
) -> None:
    serve(answer)
    with caplog.at_level(logging.DEBUG), pytest.raises(EmbeddingError, match="Search is not"):
        await embed_query("my private question")

    assert "embeddings API" in caplog.text
    assert "test-key" not in caplog.text
    assert "private" not in caplog.text

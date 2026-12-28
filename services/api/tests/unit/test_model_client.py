import json
from typing import Any

import httpx2
import pytest
from conftest import Answer, Serve, model_reply, text_reply

from arkheaven.models.catalogue import CATALOGUE, Model, models_for
from arkheaven.models.client import Finished, ModelError, TextDelta, ToolCall, generate

pytestmark = pytest.mark.anyio

QUESTION = [{"role": "user", "content": "chai kitne ki hai"}]
TOOL = {"type": "function", "function": {"name": "search", "parameters": {"type": "object"}}}

every_provider = pytest.mark.parametrize(
    "model",
    [models_for({provider})[0] for provider in ("openai", "gemini", "openrouter")],
    ids=lambda model: model.provider,
)


async def collect(model: Model, **options: Any) -> tuple[str, Finished]:
    events = [event async for event in generate(model, "test-key", QUESTION, **options)]
    *deltas, finished = events
    assert isinstance(finished, Finished)
    return "".join(d.text for d in deltas if isinstance(d, TextDelta)), finished


def tool_part(index: int, function: dict[str, str], **extra: object) -> dict[str, object]:
    part = {"index": index, "function": function, **extra}
    return {"choices": [{"delta": {"tool_calls": [part]}}]}


@every_provider
async def test_text_is_streamed_with_token_counts(serve: Serve, model: Model) -> None:
    requests = serve(
        lambda request: model_reply(
            {"choices": [{"delta": {"role": "assistant", "content": ""}}]},
            {"choices": [{"delta": {"content": "₹35 "}}]},
            {"choices": [{"delta": {"content": "है"}, "finish_reason": "stop"}]},
            {"choices": [], "usage": {"prompt_tokens": 12, "completion_tokens": 5}},
        )
    )

    assert await collect(model) == ("₹35 है", Finished(input_tokens=12, output_tokens=5))
    body = json.loads(requests[0].content)
    assert body["model"] == model.id
    assert body["reasoning_effort"] == model.reasoning_effort
    assert "tools" not in body
    assert requests[0].headers["Authorization"] == "Bearer test-key"


@every_provider
async def test_tool_calls_are_joined_from_pieces(serve: Serve, model: Model) -> None:
    signature = {"google": {"thought_signature": "abc"}}
    requests = serve(
        lambda request: model_reply(
            tool_part(0, {"name": "search"}, id="a", extra_content=signature),
            tool_part(0, {"arguments": '{"query":'}),
            tool_part(0, {"arguments": ' "chai"}'}),
            tool_part(1, {"name": "search", "arguments": "{}"}, id="b"),
            {"choices": [{"delta": {}, "finish_reason": "tool_calls"}]},
        )
    )
    _, finished = await collect(model, tools=[TOOL])

    assert finished.tool_calls == [
        ToolCall("a", "search", '{"query": "chai"}', signature),
        ToolCall("b", "search", "{}"),
    ]
    assert json.loads(requests[0].content)["tools"] == [TOOL]


@every_provider
async def test_reply_length_is_limited(serve: Serve, model: Model) -> None:
    requests = serve(lambda request: text_reply("Hi"))
    await collect(model, max_output_tokens=50)

    name = "max_tokens" if model.provider == "openrouter" else "max_completion_tokens"
    assert json.loads(requests[0].content)[name] == 50


async def test_tools_can_be_switched_off(serve: Serve) -> None:
    requests = serve(lambda request: text_reply("Hi"))
    await collect(CATALOGUE[0], tools=[TOOL], can_use_tools=False)

    body = json.loads(requests[0].content)
    assert (body["tools"], body["tool_choice"]) == ([TOOL], "none")


async def test_cut_off_reply_is_marked(serve: Serve) -> None:
    serve(
        lambda request: model_reply(
            {"choices": [{"delta": {"content": "We are"}, "finish_reason": "length"}]}
        )
    )
    _, finished = await collect(CATALOGUE[0])
    assert finished.truncated


def refuse_connection(request: httpx2.Request) -> httpx2.Response:
    raise httpx2.ConnectError("refused")


def refuse(status: int, message: str = "") -> Answer:
    return lambda request: httpx2.Response(status, json={"error": {"message": message}})


@pytest.mark.parametrize(
    ("provider", "answer", "problem"),
    [
        ("openai", refuse(401), "key"),
        ("gemini", refuse(400, "Please pass a valid API key"), "key"),
        ("gemini", refuse(403), "key"),
        ("gemini", refuse(400, "Bad request"), "unavailable"),
        ("openai", refuse(429, "insufficient_quota"), "credit"),
        ("openai", refuse(429, "Slow down"), "unavailable"),
        ("openrouter", refuse(402), "credit"),
        ("openrouter", refuse(403, "Key limit exceeded"), "credit"),
        ("openrouter", refuse(403, "Message was flagged"), "unavailable"),
        ("openai", refuse(500), "unavailable"),
        ("openai", refuse_connection, "unavailable"),
        ("openai", lambda request: httpx2.Response(200, text="data: not json\n\n"), "unavailable"),
        ("openai", lambda request: model_reply(done=True), "unavailable"),
        (
            "openrouter",
            lambda request: model_reply(
                {"choices": [{"delta": {"content": "We"}}]},
                {"error": {"code": 502}, "choices": [{"delta": {}, "finish_reason": "error"}]},
            ),
            "unavailable",
        ),
    ],
)
async def test_failures_say_who_must_act(
    serve: Serve, provider: str, answer: Answer, problem: str
) -> None:
    serve(answer)
    with pytest.raises(ModelError) as error:
        await collect(models_for({provider})[0])
    assert error.value.problem == problem


async def test_provider_comments_are_ignored(serve: Serve) -> None:
    reply = text_reply("Hi").text
    serve(lambda request: httpx2.Response(200, text=": OPENROUTER PROCESSING\n\n" + reply))
    assert (await collect(CATALOGUE[0]))[0] == "Hi"

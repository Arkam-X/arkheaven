"""Calls a chat model and streams its reply.

OpenAI, Gemini and OpenRouter all offer the same chat completions API, so one client serves
all three. The few differences between them are handled here.
"""

import json
import logging
from collections.abc import AsyncGenerator, AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Literal

import httpx2

from arkheaven.core.errors import AppError
from arkheaven.models.catalogue import Model, models_for

log = logging.getLogger(__name__)

BASE_URLS = {
    "openai": "https://api.openai.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "openrouter": "https://openrouter.ai/api/v1",
}
TIMEOUT = httpx2.Timeout(60, connect=10)

Problem = Literal["key", "credit", "unavailable"]


class ModelError(AppError):
    """The provider did not answer. The problem says whether the owner must act."""

    def __init__(self, problem: Problem) -> None:
        self.status = 503 if problem == "unavailable" else 400
        self.code = {
            "key": "key_rejected",
            "credit": "no_credit",
            "unavailable": "model_unavailable",
        }[problem]
        self.problem = problem
        super().__init__(
            {
                "key": "The provider rejected this key. Check that it is correct and active.",
                "credit": "This key has no credit left. Add credit with the provider.",
                "unavailable": "The AI provider is not responding. Please try again.",
            }[problem]
        )


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # JSON, exactly as the model wrote it
    # Gemini adds a signature here and requires it back on the next call.
    extra_content: dict[str, Any] | None = None

    def as_message(self) -> dict[str, Any]:
        """The call in the form the provider expects back in the conversation."""
        function = {"name": self.name, "arguments": self.arguments}
        message = {"id": self.id, "type": "function", "function": function}
        return message | ({"extra_content": self.extra_content} if self.extra_content else {})


@dataclass
class TextDelta:
    text: str


@dataclass
class Finished:
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    truncated: bool = False


async def generate(
    model: Model,
    key: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    max_output_tokens: int = 1000,
    can_use_tools: bool = True,
) -> AsyncGenerator[TextDelta | Finished]:
    """Yield the reply as it is written, then one Finished. Raises ModelError on any failure."""
    # OpenRouter silently ignores settings a model does not list, and most list only max_tokens.
    limit = "max_tokens" if model.provider == "openrouter" else "max_completion_tokens"
    body: dict[str, Any] = {
        "model": model.id,
        "messages": messages,
        limit: max_output_tokens,
        "reasoning_effort": model.reasoning_effort,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if tools:
        body["tools"] = tools
        # Some providers refuse earlier tool calls in the messages if the tools are left out.
        if not can_use_tools:
            body["tool_choice"] = "none"

    try:
        async with (
            httpx2.AsyncClient(timeout=TIMEOUT) as client,
            client.stream(
                "POST",
                f"{BASE_URLS[model.provider]}/chat/completions",
                json=body,
                headers={"Authorization": f"Bearer {key}"},
            ) as response,
        ):
            if response.status_code != 200:
                text = (await response.aread()).decode(errors="replace")
                raise _error(model.provider, response.status_code, text)
            async for event in _read_stream(model.provider, response):
                yield event
    except (httpx2.HTTPError, ValueError, KeyError, TypeError) as exc:
        log.error("%s call failed: %s", model.provider, type(exc).__name__)
        raise ModelError("unavailable") from exc


async def check_key(provider: str, key: str) -> None:
    """Raise ModelError unless the key can really be used. Costs a few tokens."""
    model = models_for({provider})[0]
    async for _ in generate(model, key, [{"role": "user", "content": "Hi"}], None, 16):
        pass


async def _read_stream(
    provider: str, response: httpx2.Response
) -> AsyncIterator[TextDelta | Finished]:
    result = Finished()
    calls: dict[int, ToolCall] = {}
    finish_reason = None

    async for line in response.aiter_lines():
        if not line.startswith("data:"):
            continue
        data = line.removeprefix("data:").strip()
        if data == "[DONE]":
            break
        chunk = json.loads(data)
        if error := chunk.get("error"):
            raise _error(provider, error.get("code"), json.dumps(error))
        if usage := chunk.get("usage"):
            result.input_tokens = usage["prompt_tokens"]
            result.output_tokens = usage["completion_tokens"]
        for choice in chunk.get("choices", []):
            finish_reason = choice.get("finish_reason") or finish_reason
            delta = choice.get("delta") or {}
            if delta.get("content"):
                yield TextDelta(delta["content"])
            for part in delta.get("tool_calls") or []:
                _add_tool_call(result.tool_calls, calls, part)

    if finish_reason is None:
        log.error("%s stream ended early", provider)
        raise ModelError("unavailable")
    result.truncated = finish_reason == "length"
    yield result


def _add_tool_call(
    tool_calls: list[ToolCall], by_index: dict[int, ToolCall], part: dict[str, Any]
) -> None:
    """Tool calls arrive in pieces: the first has an id and name, the rest add arguments."""
    index = part.get("index", 0)
    function = part.get("function") or {}
    current = by_index.get(index)
    if current is None or (part.get("id") and part["id"] != current.id):
        current = ToolCall(part["id"], function["name"], "")
        by_index[index] = current
        tool_calls.append(current)
    current.arguments += function.get("arguments") or ""
    current.extra_content = part.get("extra_content") or current.extra_content


def _error(provider: str, status: int | str | None, text: str) -> ModelError:
    # Log only the status: providers sometimes repeat part of the key in the message.
    log.warning("%s refused the call with status %s", provider, status)
    text = text.lower()
    # OpenRouter also answers 403 when it blocks a message or a key reaches its limit.
    if (
        status == 401
        or (status == 403 and provider != "openrouter")
        or (status == 400 and "api key" in text)
    ):
        return ModelError("key")
    if status == 402 or "insufficient_quota" in text or (status == 403 and "limit" in text):
        return ModelError("credit")
    return ModelError("unavailable")

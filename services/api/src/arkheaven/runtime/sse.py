"""Turns a reply into the event stream that every chat page reads."""

import logging
from collections.abc import AsyncGenerator
from contextlib import aclosing
from typing import Any

from fastapi.sse import ServerSentEvent

from arkheaven.core.errors import AppError
from arkheaven.runtime.events import ContactForm, Done, Event, Sources, Token
from arkheaven.runtime.service import Reply, describe_sources, write_reply

log = logging.getLogger(__name__)


async def stream(reply: Reply) -> AsyncGenerator[ServerSentEvent]:
    conversation = {"conversation_id": str(reply.conversation_id)}
    try:
        async with aclosing(write_reply(reply)) as events:
            async for event in events:
                name, data = _describe(event)
                yield ServerSentEvent(event=name, data=conversation if name == "done" else data)
    except AppError as exc:
        error = {"code": exc.code, "message": exc.message}
        yield ServerSentEvent(event="error", data=error | conversation)
    except Exception as exc:
        log.error("run %s failed: %s", reply.run_id, type(exc).__name__)
        error = {"code": "internal_error", "message": "Something went wrong"}
        yield ServerSentEvent(event="error", data=error | conversation)


def _describe(event: Event) -> tuple[str, Any]:
    match event:
        case Token(text):
            return "token", {"text": text}
        case Sources():
            return "sources", describe_sources(event)
        case ContactForm():
            return "contact_form", {}
        case Done():
            return "done", {}

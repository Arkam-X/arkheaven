import logging
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import aclosing
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, ConfigDict, Field

from arkheaven.core.errors import AppError
from arkheaven.identity.routes import CurrentTenant
from arkheaven.runtime.events import ContactForm, Done, Event, Sources, Token
from arkheaven.runtime.service import Reply, describe_sources, open_reply, write_reply

log = logging.getLogger(__name__)

router = APIRouter(prefix="/v1")


class NewMessage(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=2000)
    conversation_id: UUID | None = None


async def test_reply(
    bot_id: UUID, body: NewMessage, tenant_id: CurrentTenant
) -> AsyncIterator[Reply]:
    # A dependency, so errors here still get a proper status code, and the reply is saved
    # after the response ends even if the visitor has gone.
    async with open_reply(tenant_id, bot_id, "test", body.conversation_id, body.text) as reply:
        yield reply


@router.post("/bots/{bot_id}/test-messages", response_class=EventSourceResponse)
async def send_test_message(
    reply: Annotated[Reply, Depends(test_reply)],
) -> AsyncIterator[ServerSentEvent]:
    """Chat with the bot's draft."""
    async with aclosing(stream(reply)) as events:
        async for event in events:
            yield event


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

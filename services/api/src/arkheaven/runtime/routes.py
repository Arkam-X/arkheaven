from collections.abc import AsyncIterator
from contextlib import aclosing
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, ConfigDict, Field

from arkheaven.identity.routes import CurrentTenant
from arkheaven.runtime.service import Reply, open_reply
from arkheaven.runtime.sse import stream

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

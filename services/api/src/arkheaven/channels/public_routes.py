"""What our own chat page calls for visitors. Not a supported API for customers."""

from collections.abc import AsyncIterator
from contextlib import aclosing
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, ConfigDict, Field

from arkheaven.bots.service import find_public_bot
from arkheaven.bots.settings import BotSettings
from arkheaven.channels.sessions import CurrentSession, create_token
from arkheaven.core.db import tenant_session
from arkheaven.leads.service import CONSENT_TEXT, NewLead, save_lead
from arkheaven.runtime.service import Reply, check_live, list_messages, open_reply
from arkheaven.runtime.sse import stream

router = APIRouter(prefix="/public/v1")


class PublicBot(BaseModel):
    name: str
    welcome_message: str
    colour: str
    allowed_domains: list[str]
    consent_text: str = CONSENT_TEXT


class NewSession(BaseModel):
    channel: Literal["link", "widget"] = "link"


class SessionOut(BaseModel):
    token: str


class VisitorMessage(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    # Chosen by the browser. Sending the same one again never gets a second reply.
    id: UUID
    text: str = Field(min_length=1, max_length=2000)


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    role: str
    content: str
    sources: list[dict[str, Any]]


@router.get("/bots/{public_id}")
async def get_bot(public_id: str) -> PublicBot:
    tenant_id, bot_id = await find_public_bot(public_id)
    async with tenant_session(tenant_id) as session:
        _, version = await check_live(session, bot_id)
    settings = BotSettings.model_validate(version.config)
    return PublicBot.model_validate(settings, from_attributes=True)


@router.post("/bots/{public_id}/sessions", status_code=201)
async def start_session(public_id: str, body: NewSession) -> SessionOut:
    tenant_id, bot_id = await find_public_bot(public_id)
    async with tenant_session(tenant_id) as session:
        await check_live(session, bot_id)
    return SessionOut(token=create_token(public_id, body.channel))


@router.get("/messages")
async def get_messages(visitor: CurrentSession) -> list[MessageOut]:
    """The visitor's own conversation, to show again after a reload or a lost connection."""
    tenant_id, bot_id = await find_public_bot(visitor.bot)
    async with tenant_session(tenant_id) as session:
        messages = await list_messages(session, bot_id, visitor.conversation_id)
        return [MessageOut.model_validate(message) for message in messages]


async def visitor_reply(
    body: VisitorMessage, visitor: CurrentSession, request: Request
) -> AsyncIterator[Reply]:
    tenant_id, bot_id = await find_public_bot(visitor.bot)
    # uvicorn fills this in from X-Forwarded-For, but only when a trusted proxy sent it.
    assert request.client
    async with open_reply(
        tenant_id,
        bot_id,
        visitor.channel,
        visitor.conversation_id,
        body.text,
        senders={"visitor": str(visitor.conversation_id), "ip": request.client.host},
        client_id=body.id,
    ) as reply:
        yield reply


@router.post("/messages", response_class=EventSourceResponse)
async def send_message(
    reply: Annotated[Reply, Depends(visitor_reply)],
) -> AsyncIterator[ServerSentEvent]:
    async with aclosing(stream(reply)) as events:
        async for event in events:
            yield event


@router.post("/leads", status_code=204)
async def leave_details(body: NewLead, visitor: CurrentSession, request: Request) -> None:
    tenant_id, bot_id = await find_public_bot(visitor.bot)
    assert request.client  # see visitor_reply
    async with tenant_session(tenant_id) as session:
        await check_live(session, bot_id)
        await save_lead(
            session, tenant_id, bot_id, visitor.conversation_id, request.client.host, body
        )

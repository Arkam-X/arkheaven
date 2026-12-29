"""Answers a message in a conversation, and saves what happened."""

import logging
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import aclosing, asynccontextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal
from functools import partial
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, or_, select, update

from arkheaven.bots.service import get_bot
from arkheaven.bots.settings import BotSettings
from arkheaven.bots.versions import get_live_version
from arkheaven.core.db import TenantSession, tenant_session
from arkheaven.core.errors import AppError, NotFound
from arkheaven.credentials.service import get_key, list_credentials
from arkheaven.credentials.trial import return_trial_reply, use_trial_reply
from arkheaven.identity.models import Tenant
from arkheaven.knowledge.search import search
from arkheaven.models.catalogue import Model, models_for
from arkheaven.models.client import ModelError
from arkheaven.runtime.agent import HISTORY_LENGTH, MAX_SECONDS, run_agent
from arkheaven.runtime.events import Done, Event, Sources, Token
from arkheaven.runtime.limits import Scope, count_message
from arkheaven.runtime.models import Conversation, Message, Run, UsageEvent

log = logging.getLogger(__name__)

# Longer than any reply can take, so a lease only runs out if the server crashed.
LEASE = timedelta(seconds=MAX_SECONDS + 30)


class KeyNeeded(AppError):
    code = "key_needed"

    def __init__(self) -> None:
        super().__init__("Add your own AI key to go on chatting")


class BotNotLive(AppError):
    status = 403
    code = "bot_not_live"

    def __init__(self) -> None:
        super().__init__("This assistant is not available right now")


class Suspended(AppError):
    status = 403
    code = "suspended"

    def __init__(self) -> None:
        super().__init__("This assistant has been suspended. Contact us to restore it.")


class ConversationBusy(AppError):
    status = 409
    code = "conversation_busy"

    def __init__(self) -> None:
        super().__init__("Wait for the current reply to finish")


@dataclass
class Reply:
    """A reply being written."""

    run_id: UUID
    tenant_id: UUID
    bot_id: UUID
    conversation_id: UUID
    settings: BotSettings
    model: Model
    key: str = field(repr=False)
    history: list[dict[str, str]] = field(repr=False)
    question: str = field(repr=False)
    is_trial: bool

    text: str = field(default="", repr=False)
    sources: list[dict[str, Any]] = field(default_factory=list, repr=False)
    usage: Done | None = None
    error: str | None = None
    saved: bool = False


@asynccontextmanager
async def open_reply(
    tenant_id: UUID,
    bot_id: UUID,
    channel: str,
    conversation_id: UUID | None,
    question: str,
    senders: dict[Scope, str] | None = None,
) -> AsyncIterator[Reply]:
    """Claim the conversation for one reply. Saves the result however the reply ends.

    Senders are who to count the message for, such as {"visitor": "...", "ip": "..."}.
    """
    async with tenant_session(tenant_id) as session:
        reply = await _start(
            session, tenant_id, bot_id, channel, conversation_id, question, senders or {}
        )
    try:
        yield reply
    finally:
        await _save(reply)


async def write_reply(reply: Reply) -> AsyncGenerator[Event]:
    """Yield the reply's events. No database connection is held while the model writes."""
    events = run_agent(
        reply.settings,
        reply.model,
        reply.key,
        reply.history,
        reply.question,
        partial(search, reply.tenant_id, reply.bot_id),
    )
    try:
        async with aclosing(events):
            async for event in events:
                if isinstance(event, Token):
                    reply.text += event.text
                elif isinstance(event, Sources):
                    reply.sources = describe_sources(event)
                elif isinstance(event, Done):
                    reply.usage = event
                    # Before the visitor hears that the reply is done, so they can write again.
                    await _save(reply)
                yield event
    except Exception as exc:
        reply.error = exc.code if isinstance(exc, AppError) else "internal_error"
        await _save(reply)
        if reply.is_trial and isinstance(exc, ModelError) and exc.problem != "unavailable":
            # Owners cannot fix our key, so do not tell them to.
            log.error("the free trial key failed: %s", exc.code)
            raise ModelError("unavailable") from None
        raise


def describe_sources(sources: Sources) -> list[dict[str, Any]]:
    return [
        {"document_id": str(chunk.document_id), "heading": chunk.heading}
        for chunk in sources.chunks
    ]


async def _start(
    session: TenantSession,
    tenant_id: UUID,
    bot_id: UUID,
    channel: str,
    conversation_id: UUID | None,
    question: str,
    senders: dict[Scope, str],
) -> Reply:
    bot = await get_bot(session, bot_id)
    if "suspended" in (bot.status, await session.scalar(select(Tenant.status))):
        raise Suspended if channel == "test" else BotNotLive
    # Owners test their draft. Visitors always get the published version.
    version = None if channel == "test" else await get_live_version(session, bot)
    if channel != "test" and version is None:
        raise BotNotLive
    settings = BotSettings.model_validate(version.config if version else bot.draft_config)
    await count_message(session, tenant_id, bot_id, senders)
    own_key = await _choose_model(session, settings)
    choice = own_key or await use_trial_reply(session, tenant_id)
    if choice is None:
        raise KeyNeeded
    model, key = choice

    run_id = uuid4()
    if conversation_id is None:
        conversation_id = uuid4()
        session.add(
            Conversation(
                id=conversation_id,
                tenant_id=tenant_id,
                bot_id=bot_id,
                channel=channel,
                active_run_id=run_id,
                lease_until=func.now() + LEASE,
            )
        )
        await session.flush()
    else:
        await _claim(session, bot_id, channel, conversation_id, run_id)

    history = await _load_history(session, conversation_id)
    owner = {"tenant_id": tenant_id, "conversation_id": conversation_id}
    session.add(Message(**owner, role="user", content=question))
    session.add(Run(**owner, id=run_id, bot_version_id=version.id if version else None))
    return Reply(
        run_id,
        tenant_id,
        bot_id,
        conversation_id,
        settings,
        model,
        key,
        history,
        question,
        is_trial=own_key is None,
    )


async def _choose_model(session: TenantSession, settings: BotSettings) -> tuple[Model, str] | None:
    """The model the owner chose, or else the first one their keys can use."""
    credentials = await list_credentials(session)
    available = models_for({c.provider for c in credentials if c.status == "active"})
    if choice := settings.model:
        available = [m for m in available if (m.provider, m.id) == (choice.provider, choice.id)]
    key = await get_key(session, available[0].provider) if available else None
    return (available[0], key) if key else None


async def _claim(
    session: TenantSession, bot_id: UUID, channel: str, conversation_id: UUID, run_id: UUID
) -> None:
    conversation = await session.scalar(
        select(Conversation.id).where(
            Conversation.id == conversation_id,
            Conversation.bot_id == bot_id,
            Conversation.channel == channel,
        )
    )
    if conversation is None:
        raise NotFound("conversation")

    # One statement, so two messages sent at once cannot both succeed.
    claimed = await session.scalar(
        update(Conversation)
        .where(
            Conversation.id == conversation_id,
            or_(Conversation.active_run_id.is_(None), Conversation.lease_until < func.now()),
        )
        .values(active_run_id=run_id, lease_until=func.now() + LEASE)
        .returning(Conversation.id)
    )
    if claimed is None:
        raise ConversationBusy

    # Anything still marked as running here belongs to a server that crashed.
    await session.execute(
        update(Run)
        .where(Run.conversation_id == conversation_id, Run.status == "running")
        .values(status="failed", error="interrupted", finished_at=func.now())
    )


async def _load_history(session: TenantSession, conversation_id: UUID) -> list[dict[str, str]]:
    query = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.desc())
        .limit(HISTORY_LENGTH)
    )
    latest_first = (await session.scalars(query)).all()
    return [{"role": m.role, "content": m.content} for m in reversed(latest_first)]


async def _save(reply: Reply) -> None:
    if reply.saved:
        return
    async with tenant_session(reply.tenant_id) as session:
        await _finish(session, reply)
    reply.saved = True


async def _finish(session: TenantSession, reply: Reply) -> None:
    if reply.is_trial and reply.error and not reply.text:
        await return_trial_reply(session, reply.tenant_id)
    if reply.usage:
        model, usage = reply.model, reply.usage
        cost = usage.input_tokens * model.input_price + usage.output_tokens * model.output_price
        session.add(
            UsageEvent(
                tenant_id=reply.tenant_id,
                run_id=reply.run_id,
                provider=model.provider,
                model=model.id,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                est_cost=Decimal(cost) / 1_000_000,
            )
        )

    released = await session.scalar(
        update(Conversation)
        .where(Conversation.id == reply.conversation_id, Conversation.active_run_id == reply.run_id)
        .values(active_run_id=None, lease_until=None)
        .returning(Conversation.id)
    )
    if released is None:
        return  # The conversation was deleted, or its lease ran out and another run has it.

    if text := reply.text.strip():
        session.add(
            Message(
                tenant_id=reply.tenant_id,
                conversation_id=reply.conversation_id,
                role="assistant",
                content=text,
                sources=reply.sources,
            )
        )
    status = "done" if reply.usage else "failed" if reply.error else "cancelled"
    await session.execute(
        update(Run)
        .where(Run.id == reply.run_id)
        .values(status=status, error=reply.error, finished_at=func.now())
    )

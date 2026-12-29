import secrets
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, func, select, text, update

from arkheaven.bots.models import Bot
from arkheaven.bots.settings import BotSettings
from arkheaven.core.db import TenantSession, engine
from arkheaven.core.errors import AppError, NotFound
from arkheaven.identity.limits import LimitReached, lock_and_get_limit
from arkheaven.models.catalogue import CATALOGUE


class ModelNotOffered(AppError):
    status = 422
    code = "model_not_offered"


async def create_bot(session: TenantSession, tenant_id: UUID, settings: BotSettings) -> Bot:
    limit = await lock_and_get_limit(session, "max_bots")
    count = await session.scalar(select(func.count()).select_from(Bot))
    if (count or 0) >= limit:
        raise LimitReached(f"Your plan allows {limit} bot{'s' if limit != 1 else ''}")

    bot = Bot(
        tenant_id=tenant_id,
        public_id=secrets.token_urlsafe(12),
        draft_config=settings.model_dump(),
    )
    session.add(bot)
    await session.flush()
    await session.refresh(bot)
    return bot


async def list_bots(session: TenantSession) -> Sequence[Bot]:
    return (await session.scalars(select(Bot).order_by(Bot.created_at))).all()


async def get_bot(session: TenantSession, bot_id: UUID, lock: bool = False) -> Bot:
    bot = await session.get(Bot, bot_id, with_for_update=lock)
    if bot is None:
        raise NotFound("bot")
    return bot


async def find_public_bot(public_id: str) -> tuple[UUID, UUID]:
    """The workspace and bot behind a public ID."""
    query = text("select tenant_id, bot_id from app.bot_for_public_id(:public_id)")
    async with engine.connect() as conn:
        found = (await conn.execute(query, {"public_id": public_id})).one_or_none()
    if found is None:
        raise NotFound("bot")
    return found.tenant_id, found.bot_id


async def update_draft(session: TenantSession, bot_id: UUID, changes: BotSettings) -> Bot:
    """Change only the settings that were sent, so edits in two tabs do not undo each other."""
    choice = changes.model
    if choice and not any((m.provider, m.id) == (choice.provider, choice.id) for m in CATALOGUE):
        raise ModelNotOffered("This model is not available")

    sent = changes.model_dump(exclude_unset=True)
    query = (
        update(Bot)
        .where(Bot.id == bot_id)
        .values(draft_config=Bot.draft_config.concat(sent), updated_at=func.now())
        .returning(Bot)
    )
    bot = await session.scalar(query)
    if bot is None:
        raise NotFound("bot")
    return bot


async def delete_bot(session: TenantSession, bot_id: UUID) -> None:
    deleted = await session.scalar(delete(Bot).where(Bot.id == bot_id).returning(Bot.id))
    if deleted is None:
        raise NotFound("bot")

"""Publishing. Visitors talk to a published version, never to the owner's draft."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, select

from arkheaven.bots.models import Bot, BotVersion
from arkheaven.bots.service import get_bot
from arkheaven.core.db import TenantSession
from arkheaven.core.errors import NotFound


async def publish(session: TenantSession, bot_id: UUID) -> Bot:
    """Freeze the draft as a new version and make it live."""
    bot = await get_bot(session, bot_id, lock=True)
    latest = next(iter(await list_versions(session, bot_id)), None)
    if latest is None or latest.config != bot.draft_config:
        latest = BotVersion(
            tenant_id=bot.tenant_id,
            bot_id=bot_id,
            number=latest.number + 1 if latest else 1,
            config=bot.draft_config,
        )
        session.add(latest)
        await session.flush()
    bot.live_version_id = latest.id
    return bot


async def roll_back(session: TenantSession, bot_id: UUID, number: int) -> Bot:
    """Make an earlier version live. The draft goes back too, so the owner edits what is live."""
    bot = await get_bot(session, bot_id, lock=True)
    version = await session.scalar(
        select(BotVersion).where(BotVersion.bot_id == bot_id, BotVersion.number == number)
    )
    if version is None:
        raise NotFound("version")
    bot.live_version_id = version.id
    bot.draft_config = version.config
    bot.updated_at = func.now()
    await session.flush()
    await session.refresh(bot)
    return bot


async def unpublish(session: TenantSession, bot_id: UUID) -> Bot:
    bot = await get_bot(session, bot_id, lock=True)
    bot.live_version_id = None
    return bot


async def list_versions(session: TenantSession, bot_id: UUID) -> Sequence[BotVersion]:
    """Newest first."""
    query = select(BotVersion).where(BotVersion.bot_id == bot_id).order_by(BotVersion.number.desc())
    return (await session.scalars(query)).all()


async def get_live_version(session: TenantSession, bot: Bot) -> BotVersion | None:
    return await session.get(BotVersion, bot.live_version_id) if bot.live_version_id else None

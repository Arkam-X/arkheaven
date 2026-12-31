"""Emails that tell owners about new leads and AI key problems.

Background jobs send them, so a mail server that is down never affects visitors.
"""

import asyncio
import logging
from datetime import timedelta
from typing import Literal
from uuid import UUID

from procrastinate import RetryStrategy
from sqlalchemy import func, or_, update

from arkheaven.bots.models import Bot
from arkheaven.bots.settings import BotSettings
from arkheaven.bots.versions import get_live_version
from arkheaven.core.db import TenantSession, driver_connection, tenant_session
from arkheaven.core.email import send_email
from arkheaven.identity.models import Tenant
from arkheaven.jobs import app
from arkheaven.leads.models import Lead

log = logging.getLogger(__name__)

# The waits between attempts grow from 5 seconds to 22 hours.
RETRY = RetryStrategy(max_attempts=7, exponential_wait=5)

KeyProblem = Literal["key", "credit", "missing"]

KEY_PROBLEMS: dict[KeyProblem, str] = {
    "key": "The AI provider rejected your key. Check that it is correct and active.",
    "credit": "Your AI key has no credit left. Add credit with the provider.",
    "missing": "It has no AI key to use. Your free messages may have run out.",
}


class AlertFailed(Exception):
    pass


async def queue_lead_email(session: TenantSession, tenant_id: UUID, lead_id: UUID) -> None:
    """Add the job in the caller's transaction, so the lead and its email are saved together."""
    job = email_lead.configure(connection=await driver_connection(session))
    await job.defer_async(tenant_id=str(tenant_id), lead_id=str(lead_id))


async def queue_key_email(
    session: TenantSession, tenant_id: UUID, bot_id: UUID, problem: KeyProblem
) -> None:
    """Tell the owner that visitors get no replies, unless we already did in the last day."""
    # One statement, so many visitors at once still cause one email.
    due = await session.scalar(
        update(Tenant)
        .where(
            Tenant.id == tenant_id,
            or_(
                Tenant.key_alert_at.is_(None),
                Tenant.key_alert_at < func.now() - timedelta(days=1),
            ),
        )
        .values(key_alert_at=func.now())
        .returning(Tenant.id)
    )
    if due:
        job = email_key_problem.configure(connection=await driver_connection(session))
        await job.defer_async(tenant_id=str(tenant_id), bot_id=str(bot_id), problem=problem)


@app.task(name="email_lead", retry=RETRY)
async def email_lead(tenant_id: str, lead_id: str) -> None:
    async with tenant_session(UUID(tenant_id)) as session:
        lead = await session.get(Lead, UUID(lead_id))
        if lead is None:
            return  # deleted in the meantime
        settings = await _bot_settings(session, lead.bot_id)
    if settings is None:
        return
    await _send(
        settings,
        subject=f"New enquiry from {settings.name}",
        body=(
            f"A visitor left their details with {settings.name}.\n\n"
            f"Name: {lead.name}\nContact: {lead.contact}\n\nMessage:\n{lead.message or '(none)'}\n"
        ),
        reply_to=lead.contact if "@" in lead.contact else None,
    )


@app.task(name="email_key_problem", retry=RETRY)
async def email_key_problem(tenant_id: str, bot_id: str, problem: KeyProblem) -> None:
    async with tenant_session(UUID(tenant_id)) as session:
        settings = await _bot_settings(session, UUID(bot_id))
    if settings is None:
        return
    await _send(
        settings,
        subject=f"{settings.name} cannot reply to visitors",
        body=(
            f"{settings.name} could not reply to a visitor.\n\n{KEY_PROBLEMS[problem]}\n\n"
            "To change your AI keys, log in to Arkheaven and open Account. Until this is fixed, "
            "visitors can still leave their details.\n"
        ),
    )


async def _bot_settings(session: TenantSession, bot_id: UUID) -> BotSettings | None:
    """The published settings, or the draft if the bot was unpublished in the meantime."""
    bot = await session.get(Bot, bot_id)
    if bot is None:
        return None
    version = await get_live_version(session, bot)
    return BotSettings.model_validate(version.config if version else bot.draft_config)


async def _send(
    settings: BotSettings, subject: str, body: str, reply_to: str | None = None
) -> None:
    if settings.alert_email is None:
        return
    try:
        await asyncio.to_thread(send_email, settings.alert_email, subject, body, reply_to)
    except Exception as exc:
        log.error("an alert email failed: %s", type(exc).__name__)
        # The queue logs whatever is raised, and a mail error can quote the owner's address.
        raise AlertFailed from None

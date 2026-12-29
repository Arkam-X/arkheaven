"""The free trial: a few replies on our own key, before the owner adds theirs."""

from uuid import UUID

from sqlalchemy import text, update

from arkheaven.core.db import TenantSession
from arkheaven.core.errors import AppError
from arkheaven.core.settings import settings
from arkheaven.identity.models import Tenant
from arkheaven.models.catalogue import Model, models_for

MAX_REPLIES_PER_DAY = 500  # for all workspaces together, to protect our bill


class TrialPaused(AppError):
    status = 429
    code = "trial_paused"

    def __init__(self) -> None:
        super().__init__("Free messages are paused until tomorrow. Add your own AI key to go on.")


async def use_trial_reply(session: TenantSession, tenant_id: UUID) -> tuple[Model, str] | None:
    """Count one free reply and return our model and key. None if the trial is over."""
    key = settings.trial_api_key.get_secret_value()
    if not key:
        return None
    left = await session.scalar(
        update(Tenant)
        .where(Tenant.id == tenant_id, Tenant.trial_replies_left > 0)
        .values(trial_replies_left=Tenant.trial_replies_left - 1)
        .returning(Tenant.trial_replies_left)
    )
    if left is None:
        return None

    counted = await session.scalar(
        text("""
            insert into app.trial_days as t (day, replies)
            values ((now() at time zone 'Asia/Kolkata')::date, 1)
            on conflict (day) do update set replies = t.replies + 1 where t.replies < :limit
            returning replies
        """),
        {"limit": MAX_REPLIES_PER_DAY},
    )
    if counted is None:
        raise TrialPaused
    return models_for({settings.trial_provider})[0], key


async def return_trial_reply(session: TenantSession, tenant_id: UUID) -> None:
    """Give a free reply back when we failed to write one. The daily total still counts it."""
    await session.execute(
        update(Tenant)
        .where(Tenant.id == tenant_id)
        .values(trial_replies_left=Tenant.trial_replies_left + 1)
    )


async def end_trial(session: TenantSession, tenant_id: UUID) -> None:
    """Once owners add their own key, we never go back to ours."""
    await session.execute(update(Tenant).where(Tenant.id == tenant_id).values(trial_replies_left=0))

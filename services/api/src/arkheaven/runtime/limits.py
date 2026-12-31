"""Stops one visitor, address, API key or bot from using up an owner's money."""

import hmac
from ipaddress import IPv6Address, ip_address, ip_network
from typing import Literal
from uuid import UUID

from sqlalchemy import text

from arkheaven.core.db import TenantSession
from arkheaven.core.errors import AppError
from arkheaven.core.keys import derive_key
from arkheaven.identity.limits import get_limits

Scope = Literal["visitor", "ip", "lead", "api_key", "bot"]

# The name of each limit, the period it covers, and what people read when they reach it.
LIMITS: dict[Scope, tuple[str, str, str]] = {
    "visitor": (
        "max_visitor_messages",
        "hour",
        "You have sent a lot of messages. Please try again in an hour.",
    ),
    "ip": (
        "max_ip_messages",
        "hour",
        "Too many messages came from your network. Please try again in an hour.",
    ),
    # Separate from messages, so visitors who reach those limits can still leave their details.
    "lead": (
        "max_leads",
        "hour",
        "Too many forms came from your network. Please try again in an hour.",
    ),
    "api_key": ("max_api_requests", "minute", "Too many requests. Try again in a minute."),
    "bot": (
        "max_bot_messages",
        "day",
        "This assistant has reached its limit for today. Please try again tomorrow.",
    ),
}


class RateLimited(AppError):
    status = 429
    code = "rate_limited"


async def count_message(
    session: TenantSession, tenant_id: UUID, bot_id: UUID, senders: dict[Scope, str]
) -> None:
    """Count one message for its senders and its bot, or refuse it if any limit is reached."""
    for scope, subject in senders.items():
        await count(session, tenant_id, bot_id, scope, subject)
    await count(session, tenant_id, bot_id, "bot", "")


async def count(
    session: TenantSession, tenant_id: UUID, bot_id: UUID, scope: Scope, subject: str
) -> None:
    """Refusing rolls back the transaction, so whatever is refused is not counted."""
    allowed = await get_limits(session)
    name, period, message = LIMITS[scope]
    # One statement, so messages sent at once cannot slip past the limit together.
    counted = await session.scalar(
        text("""
            insert into app.rate_counters as c
                (tenant_id, bot_id, scope, subject_hash, window_start, count)
            select :tenant_id, :bot_id, :scope, :subject_hash,
                date_trunc(:period, now(), 'Asia/Kolkata'), 1
            where :limit > 0
            on conflict (tenant_id, bot_id, scope, subject_hash, window_start)
                do update set count = c.count + 1 where c.count < :limit
            returning count
        """),
        {
            "tenant_id": tenant_id,
            "bot_id": bot_id,
            "scope": scope,
            "subject_hash": hash_subject(bot_id, scope, subject),
            "period": period,
            "limit": allowed[name],
        },
    )
    if counted is None:
        raise RateLimited(message)


def hash_subject(bot_id: UUID, scope: Scope, subject: str) -> bytes:
    """Hide who sent a message. Without our key, nobody can find an address by trying them all."""
    if scope in ("ip", "lead"):
        subject = _network(subject)
    return hmac.digest(derive_key("rate limits"), f"{bot_id}:{scope}:{subject}".encode(), "sha256")


def _network(address: str) -> str:
    """One home gets billions of IPv6 addresses, so count its whole network as one."""
    ip = ip_address(address)
    if isinstance(ip, IPv6Address):
        return str(ip.ipv4_mapped or ip_network((ip, 64), strict=False))
    return str(ip)

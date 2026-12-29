from sqlalchemy import select

from arkheaven.core.db import TenantSession
from arkheaven.core.errors import AppError
from arkheaven.identity.models import Tenant

# What every workspace gets, unless its own entitlements say otherwise.
DEFAULT_LIMITS = {"max_bots": 1, "max_typed_documents": 100, "max_files": 10, "max_pages": 50}


class LimitReached(AppError):
    status = 403
    code = "limit_reached"


async def lock_and_get_limit(session: TenantSession, name: str) -> int:
    """Return a workspace's limit, making simultaneous requests check it one at a time."""
    entitlements = await session.scalar(select(Tenant.entitlements).with_for_update())
    return int((entitlements or {}).get(name, DEFAULT_LIMITS[name]))

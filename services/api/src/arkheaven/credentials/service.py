from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from arkheaven.core.db import TenantSession
from arkheaven.core.errors import NotFound
from arkheaven.credentials.crypto import decrypt, encrypt
from arkheaven.credentials.models import ProviderCredential


def _context(tenant_id: UUID, provider: str) -> str:
    return f"{tenant_id}:{provider}"


async def save_key(
    session: TenantSession, tenant_id: UUID, provider: str, key: str
) -> ProviderCredential:
    """Store a key, replacing any earlier key for the same provider."""
    ciphertext, wrapped_key = encrypt(key, _context(tenant_id, provider))
    values = {"ciphertext": ciphertext, "wrapped_key": wrapped_key, "last4": key[-4:]}
    query = (
        insert(ProviderCredential)
        .values(tenant_id=tenant_id, provider=provider, **values)
        .on_conflict_do_update(
            index_elements=["tenant_id", "provider"],
            set_={**values, "status": "active", "updated_at": func.now()},
        )
        .returning(ProviderCredential)
    )
    return (await session.scalars(query)).one()


async def get_key(session: TenantSession, provider: str) -> str | None:
    """Return the real key, for calling the provider. Never log it or send it to a client."""
    credential = await session.scalar(
        select(ProviderCredential).where(ProviderCredential.provider == provider)
    )
    if credential is None:
        return None
    context = _context(credential.tenant_id, provider)
    return decrypt(credential.ciphertext, credential.wrapped_key, context)


async def list_credentials(session: TenantSession) -> Sequence[ProviderCredential]:
    query = select(ProviderCredential).order_by(ProviderCredential.provider)
    return (await session.scalars(query)).all()


async def delete_credential(session: TenantSession, credential_id: UUID) -> None:
    query = delete(ProviderCredential).where(ProviderCredential.id == credential_id)
    deleted = await session.scalar(query.returning(ProviderCredential.id))
    if deleted is None:
        raise NotFound("key")

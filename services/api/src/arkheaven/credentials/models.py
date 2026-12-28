from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, FetchedValue, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from arkheaven.core.db import Base


class ProviderCredential(Base):
    __tablename__ = "provider_credentials"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=FetchedValue())
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("app.tenants.id"))
    provider: Mapped[str]
    ciphertext: Mapped[bytes]
    wrapped_key: Mapped[bytes]
    last4: Mapped[str]
    status: Mapped[str] = mapped_column(server_default=FetchedValue())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=FetchedValue()
    )

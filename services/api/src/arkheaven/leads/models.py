from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, FetchedValue
from sqlalchemy.orm import Mapped, mapped_column

from arkheaven.core.db import Base


class Lead(Base):
    __tablename__ = "leads"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=FetchedValue())
    tenant_id: Mapped[UUID]
    bot_id: Mapped[UUID]
    conversation_id: Mapped[UUID | None]
    client_id: Mapped[UUID]
    name: Mapped[str]
    contact: Mapped[str]
    message: Mapped[str]
    consent_text: Mapped[str]
    consent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=FetchedValue()
    )

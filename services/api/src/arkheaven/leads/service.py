"""Contact details that visitors leave when the bot cannot help. Never log them."""

import re
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, TypeAdapter
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from arkheaven.alerts import queue_lead_email
from arkheaven.core.db import TenantSession
from arkheaven.leads.models import Lead
from arkheaven.runtime.limits import count
from arkheaven.runtime.models import Conversation

# Shown next to the box that visitors tick, and saved with each lead.
CONSENT_TEXT = (
    "I agree that this business may save these details and use them to contact me "
    "about my question."
)

email = TypeAdapter(EmailStr)


def check_contact(value: str) -> str:
    """Accept an email address, or a phone number however people write it."""
    if "@" in value:
        return email.validate_python(value)
    digits = re.sub(r"[\s().+-]", "", value)
    if not re.fullmatch(r"\d{8,15}", digits):
        raise ValueError("Enter a phone number or an email address")
    return value


class NewLead(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    # Chosen by the browser. Sending the same one again saves nothing new.
    id: UUID
    name: str = Field(min_length=1, max_length=100)
    contact: Annotated[str, Field(max_length=254), AfterValidator(check_contact)]
    message: str = Field(max_length=2000)
    consent: Literal[True]


async def save_lead(
    session: TenantSession,
    tenant_id: UUID,
    bot_id: UUID,
    conversation_id: UUID,
    address: str,
    lead: NewLead,
) -> None:
    # The owner may have deleted the conversation in the meantime.
    conversation = select(Conversation.id).where(
        Conversation.id == conversation_id, Conversation.bot_id == bot_id
    )
    saved = await session.scalar(
        insert(Lead)
        .values(
            tenant_id=tenant_id,
            bot_id=bot_id,
            conversation_id=conversation.scalar_subquery(),
            client_id=lead.id,
            name=lead.name,
            contact=lead.contact,
            message=lead.message,
            consent_text=CONSENT_TEXT,
        )
        .on_conflict_do_nothing()
        .returning(Lead.id)
    )
    if saved:
        await count(session, tenant_id, bot_id, "lead", address)
        await queue_lead_email(session, tenant_id, saved)

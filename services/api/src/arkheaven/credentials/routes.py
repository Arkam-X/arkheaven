from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, SecretStr

from arkheaven.core.db import tenant_session
from arkheaven.credentials import service
from arkheaven.credentials.trial import end_trial
from arkheaven.identity.routes import CurrentTenant
from arkheaven.models.client import check_key

router = APIRouter(prefix="/v1/credentials")


def check_characters(key: SecretStr) -> SecretStr:
    value = key.get_secret_value()
    if not value.isascii() or not value.isprintable() or " " in value:
        raise ValueError("A key cannot contain spaces or special characters")
    return key


class NewCredential(BaseModel):
    provider: Literal["openai", "gemini", "openrouter"]
    key: Annotated[
        SecretStr, Field(min_length=20, max_length=500), AfterValidator(check_characters)
    ]


class CredentialOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    provider: str
    last4: str
    status: str
    updated_at: datetime


@router.get("")
async def list_credentials(tenant_id: CurrentTenant) -> list[CredentialOut]:
    async with tenant_session(tenant_id) as session:
        credentials = await service.list_credentials(session)
    return [CredentialOut.model_validate(c) for c in credentials]


@router.post("", status_code=201)
async def save_credential(body: NewCredential, tenant_id: CurrentTenant) -> CredentialOut:
    key = body.key.get_secret_value()
    await check_key(body.provider, key)
    async with tenant_session(tenant_id) as session:
        credential = await service.save_key(session, tenant_id, body.provider, key)
        await end_trial(session, tenant_id)
    return CredentialOut.model_validate(credential)


@router.delete("/{credential_id}", status_code=204)
async def delete_credential(credential_id: UUID, tenant_id: CurrentTenant) -> None:
    async with tenant_session(tenant_id) as session:
        await service.delete_credential(session, credential_id)

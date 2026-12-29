from datetime import datetime
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from arkheaven.bots import service, versions
from arkheaven.bots.models import Bot
from arkheaven.bots.settings import BotSettings
from arkheaven.bots.templates import TEMPLATES, Template
from arkheaven.core.db import TenantSession, tenant_session
from arkheaven.core.errors import NotFound
from arkheaven.identity.routes import CurrentTenant, CurrentUser

router = APIRouter(prefix="/v1")


class NewBot(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=80)
    template: str


class BotOut(BaseModel):
    id: UUID
    public_id: str
    settings: BotSettings
    updated_at: datetime
    live_version: int | None
    has_unpublished_changes: bool


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    number: int
    published_at: datetime


class Rollback(BaseModel):
    number: int


async def bot_out(session: TenantSession, bot: Bot) -> BotOut:
    live = await versions.get_live_version(session, bot)
    return BotOut(
        id=bot.id,
        public_id=bot.public_id,
        settings=BotSettings.model_validate(bot.draft_config),
        updated_at=bot.updated_at,
        live_version=live.number if live else None,
        has_unpublished_changes=live is None or live.config != bot.draft_config,
    )


@router.get("/templates")
async def list_templates(user: CurrentUser) -> list[Template]:
    return TEMPLATES


@router.get("/bots")
async def list_bots(tenant_id: CurrentTenant) -> list[BotOut]:
    async with tenant_session(tenant_id) as session:
        return [await bot_out(session, bot) for bot in await service.list_bots(session)]


@router.post("/bots", status_code=201)
async def create_bot(body: NewBot, user: CurrentUser, tenant_id: CurrentTenant) -> BotOut:
    template = next((t for t in TEMPLATES if t.id == body.template), None)
    if template is None:
        raise NotFound("template")
    values = template.settings.model_dump()
    settings = BotSettings(**{**values, "name": body.name, "alert_email": user.email or None})
    async with tenant_session(tenant_id) as session:
        return await bot_out(session, await service.create_bot(session, tenant_id, settings))


@router.get("/bots/{bot_id}")
async def get_bot(bot_id: UUID, tenant_id: CurrentTenant) -> BotOut:
    async with tenant_session(tenant_id) as session:
        return await bot_out(session, await service.get_bot(session, bot_id))


@router.patch("/bots/{bot_id}")
async def update_bot(bot_id: UUID, body: BotSettings, tenant_id: CurrentTenant) -> BotOut:
    async with tenant_session(tenant_id) as session:
        return await bot_out(session, await service.update_draft(session, bot_id, body))


@router.delete("/bots/{bot_id}", status_code=204)
async def delete_bot(bot_id: UUID, tenant_id: CurrentTenant) -> None:
    async with tenant_session(tenant_id) as session:
        await service.delete_bot(session, bot_id)


@router.get("/bots/{bot_id}/versions")
async def list_versions(bot_id: UUID, tenant_id: CurrentTenant) -> list[VersionOut]:
    async with tenant_session(tenant_id) as session:
        await service.get_bot(session, bot_id)
        found = await versions.list_versions(session, bot_id)
        return [VersionOut.model_validate(version) for version in found]


@router.post("/bots/{bot_id}/publish")
async def publish(bot_id: UUID, tenant_id: CurrentTenant) -> BotOut:
    async with tenant_session(tenant_id) as session:
        return await bot_out(session, await versions.publish(session, bot_id))


@router.post("/bots/{bot_id}/rollback")
async def roll_back(bot_id: UUID, body: Rollback, tenant_id: CurrentTenant) -> BotOut:
    async with tenant_session(tenant_id) as session:
        return await bot_out(session, await versions.roll_back(session, bot_id, body.number))


@router.post("/bots/{bot_id}/unpublish")
async def unpublish(bot_id: UUID, tenant_id: CurrentTenant) -> BotOut:
    async with tenant_session(tenant_id) as session:
        return await bot_out(session, await versions.unpublish(session, bot_id))

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from arkheaven.core.db import tenant_session
from arkheaven.core.settings import settings
from arkheaven.identity.auth import User, current_user
from arkheaven.identity.models import Tenant
from arkheaven.identity.service import get_or_create_workspace

router = APIRouter(prefix="/v1")

CurrentUser = Annotated[User, Depends(current_user)]


async def current_tenant(user: CurrentUser) -> UUID:
    return await get_or_create_workspace(user.id)


CurrentTenant = Annotated[UUID, Depends(current_tenant)]


class Workspace(BaseModel):
    id: UUID
    name: str


class Me(BaseModel):
    email: str
    workspace: Workspace
    trial_replies_left: int


@router.get("/me")
async def me(user: CurrentUser, tenant_id: CurrentTenant) -> Me:
    async with tenant_session(tenant_id) as session:
        tenant = await session.get_one(Tenant, tenant_id)
    return Me(
        email=user.email,
        workspace=Workspace(id=tenant.id, name=tenant.name),
        trial_replies_left=tenant.trial_replies_left if settings.trial_api_key else 0,
    )

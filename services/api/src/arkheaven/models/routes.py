from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from arkheaven.core.db import tenant_session
from arkheaven.credentials.service import list_credentials
from arkheaven.identity.routes import CurrentTenant
from arkheaven.models.catalogue import models_for

router = APIRouter(prefix="/v1/models")


class ModelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    provider: str
    id: str
    name: str
    input_price: float
    output_price: float


@router.get("")
async def list_models(tenant_id: CurrentTenant) -> list[ModelOut]:
    """The models this owner's saved keys can use."""
    async with tenant_session(tenant_id) as session:
        credentials = await list_credentials(session)
    providers = {c.provider for c in credentials if c.status == "active"}
    return [ModelOut.model_validate(model) for model in models_for(providers)]

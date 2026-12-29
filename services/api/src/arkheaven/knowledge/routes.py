from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from arkheaven.core.db import tenant_session
from arkheaven.identity.routes import CurrentTenant
from arkheaven.knowledge import imports, service
from arkheaven.knowledge.uploads import receive_file

router = APIRouter(prefix="/v1")


class DocumentIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=300)
    content: str = Field(min_length=1, max_length=20_000)


class NewDocument(DocumentIn):
    source_type: Literal["text", "qa"]


class DocumentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    source_type: str
    url: str | None
    title: str
    status: str
    error: str | None
    updated_at: datetime


class DocumentOut(DocumentSummary):
    content: str


class NewImport(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    url: str = Field(min_length=1, max_length=2000)


class ImportedPage(BaseModel):
    url: str
    title: str
    problem: str | None


class ImportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    url: str
    status: str
    error: str | None
    pages: list[ImportedPage]


class ChosenPages(BaseModel):
    urls: list[str] = Field(min_length=1, max_length=50)


@router.get("/bots/{bot_id}/documents")
async def list_documents(bot_id: UUID, tenant_id: CurrentTenant) -> list[DocumentSummary]:
    async with tenant_session(tenant_id) as session:
        documents = await service.list_documents(session, bot_id)
        return [DocumentSummary.model_validate(document) for document in documents]


@router.post("/bots/{bot_id}/documents", status_code=201)
async def add_document(bot_id: UUID, body: NewDocument, tenant_id: CurrentTenant) -> DocumentOut:
    async with tenant_session(tenant_id) as session:
        document = await service.add_document(
            session, tenant_id, bot_id, body.source_type, body.title, body.content
        )
        return DocumentOut.model_validate(document)


@router.post("/bots/{bot_id}/files", status_code=201)
async def upload_file(
    bot_id: UUID,
    name: Annotated[str, Query(min_length=1, max_length=300)],
    request: Request,
    tenant_id: CurrentTenant,
) -> DocumentSummary:
    """The request body is the file itself, so that a large one can be refused early."""
    data = await receive_file(name, request.stream())
    async with tenant_session(tenant_id) as session:
        document = await service.add_file(session, tenant_id, bot_id, name, data)
        return DocumentSummary.model_validate(document)


@router.post("/bots/{bot_id}/imports", status_code=201)
async def start_import(bot_id: UUID, body: NewImport, tenant_id: CurrentTenant) -> ImportOut:
    async with tenant_session(tenant_id) as session:
        site = await imports.start_import(session, tenant_id, bot_id, body.url)
        return ImportOut.model_validate(site)


@router.get("/bots/{bot_id}/imports")
async def list_imports(bot_id: UUID, tenant_id: CurrentTenant) -> list[ImportOut]:
    async with tenant_session(tenant_id) as session:
        sites = await imports.list_imports(session, bot_id)
        return [ImportOut.model_validate(site) for site in sites]


@router.get("/imports/{import_id}")
async def get_import(import_id: UUID, tenant_id: CurrentTenant) -> ImportOut:
    async with tenant_session(tenant_id) as session:
        return ImportOut.model_validate(await imports.get_import(session, import_id))


@router.delete("/imports/{import_id}", status_code=204)
async def delete_import(import_id: UUID, tenant_id: CurrentTenant) -> None:
    async with tenant_session(tenant_id) as session:
        await imports.delete_import(session, import_id)


@router.delete("/bots/{bot_id}/pages", status_code=204)
async def delete_pages(bot_id: UUID, tenant_id: CurrentTenant) -> None:
    async with tenant_session(tenant_id) as session:
        await service.delete_pages(session, bot_id)


@router.post("/imports/{import_id}/documents", status_code=201)
async def add_pages(
    import_id: UUID, body: ChosenPages, tenant_id: CurrentTenant
) -> list[DocumentSummary]:
    """Index the pages the owner chose. The rest of the list is deleted."""
    async with tenant_session(tenant_id) as session:
        documents = await imports.add_pages(session, import_id, body.urls)
        return [DocumentSummary.model_validate(document) for document in documents]


@router.get("/documents/{document_id}")
async def get_document(document_id: UUID, tenant_id: CurrentTenant) -> DocumentOut:
    async with tenant_session(tenant_id) as session:
        return DocumentOut.model_validate(await service.get_document(session, document_id))


@router.put("/documents/{document_id}")
async def update_document(
    document_id: UUID, body: DocumentIn, tenant_id: CurrentTenant
) -> DocumentOut:
    async with tenant_session(tenant_id) as session:
        document = await service.update_document(session, document_id, body.title, body.content)
        return DocumentOut.model_validate(document)


@router.post("/documents/{document_id}/retry")
async def retry_document(document_id: UUID, tenant_id: CurrentTenant) -> DocumentOut:
    async with tenant_session(tenant_id) as session:
        return DocumentOut.model_validate(await service.retry_document(session, document_id))


@router.delete("/documents/{document_id}", status_code=204)
async def delete_document(document_id: UUID, tenant_id: CurrentTenant) -> None:
    async with tenant_session(tenant_id) as session:
        await service.delete_document(session, document_id)

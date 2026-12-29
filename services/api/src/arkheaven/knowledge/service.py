from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.orm import defer

from arkheaven.bots.service import get_bot
from arkheaven.core.db import TenantSession, driver_connection
from arkheaven.core.errors import AppError, NotFound
from arkheaven.identity.limits import LimitReached, lock_and_get_limit
from arkheaven.knowledge.indexing import index_document
from arkheaven.knowledge.models import Document, DocumentFile


async def add_document(
    session: TenantSession,
    tenant_id: UUID,
    bot_id: UUID,
    source_type: str,
    title: str,
    content: str,
) -> Document:
    await get_bot(session, bot_id)
    limit = await lock_and_get_limit(session, "max_typed_documents")
    if await _count(session, bot_id, "text", "qa") >= limit:
        raise LimitReached(f"Your plan allows {limit} texts and answers per bot")

    document = Document(
        tenant_id=tenant_id, bot_id=bot_id, source_type=source_type, title=title, content=content
    )
    await add_and_index(session, document)
    return document


async def add_file(
    session: TenantSession, tenant_id: UUID, bot_id: UUID, name: str, data: bytes
) -> Document:
    await get_bot(session, bot_id)
    limit = await lock_and_get_limit(session, "max_files")
    if await _count(session, bot_id, "file") >= limit:
        raise LimitReached(f"Your plan allows {limit} files per bot")

    document = Document(
        tenant_id=tenant_id, bot_id=bot_id, source_type="file", title=name, content=""
    )
    await add_and_index(session, document)
    session.add(
        DocumentFile(document_id=document.id, tenant_id=tenant_id, bot_id=bot_id, data=data)
    )
    return document


async def _count(session: TenantSession, bot_id: UUID, *source_types: str) -> int:
    query = select(func.count()).where(
        Document.bot_id == bot_id, Document.source_type.in_(source_types)
    )
    return await session.scalar(query) or 0


async def list_documents(session: TenantSession, bot_id: UUID) -> Sequence[Document]:
    await get_bot(session, bot_id)
    query = select(Document).where(Document.bot_id == bot_id).order_by(Document.created_at)
    # The text of a file can be long, and lists do not show it.
    return (await session.scalars(query.options(defer(Document.content)))).all()


async def get_document(session: TenantSession, document_id: UUID, lock: bool = False) -> Document:
    document = await session.get(Document, document_id, with_for_update=lock)
    if document is None:
        raise NotFound("document")
    return document


async def update_document(
    session: TenantSession, document_id: UUID, title: str, content: str
) -> Document:
    """Save new text. The old text stays searchable until the new one is ready."""
    document = await get_document(session, document_id, lock=True)
    if document.source_type == "file":
        raise AppError("Files cannot be edited. Delete this one and upload the new version.")
    if document.source_type == "page":
        raise AppError("Website pages cannot be edited. Import the website again instead.")
    await change_text(session, document, title, content)
    return document


async def change_text(session: TenantSession, document: Document, title: str, content: str) -> None:
    if (document.title, document.content) != (title, content):
        document.title = title
        document.content = content
        document.updated_at = func.now()
        await _start_indexing(session, document)


async def retry_document(session: TenantSession, document_id: UUID) -> Document:
    document = await get_document(session, document_id, lock=True)
    if document.status == "failed":
        await _start_indexing(session, document)
    return document


async def delete_document(session: TenantSession, document_id: UUID) -> None:
    query = delete(Document).where(Document.id == document_id).returning(Document.id)
    if await session.scalar(query) is None:
        raise NotFound("document")


async def delete_pages(session: TenantSession, bot_id: UUID) -> None:
    """Delete everything that was imported from websites."""
    await get_bot(session, bot_id)
    await session.execute(
        delete(Document).where(Document.bot_id == bot_id, Document.source_type == "page")
    )


async def add_and_index(session: TenantSession, document: Document) -> None:
    session.add(document)
    await session.flush()
    await session.refresh(document)
    await _queue_indexing(session, document)


async def _start_indexing(session: TenantSession, document: Document) -> None:
    document.status = "pending"
    document.error = None
    await session.flush()
    await session.refresh(document)
    await _queue_indexing(session, document)


async def _queue_indexing(session: TenantSession, document: Document) -> None:
    """Add the job in the caller's transaction, so the text and its job are saved together."""
    job = index_document.configure(
        connection=await driver_connection(session),
        # One document is indexed by one job at a time.
        lock=str(document.id),
        lock_mode="mutex",
    )
    await job.defer_async(tenant_id=str(document.tenant_id), document_id=str(document.id))

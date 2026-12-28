import logging
from uuid import UUID

from procrastinate import JobContext, RetryStrategy
from sqlalchemy import delete

from arkheaven.core.db import tenant_session
from arkheaven.core.settings import settings
from arkheaven.jobs import app
from arkheaven.knowledge.chunking import split_text
from arkheaven.knowledge.embeddings import embed_passages
from arkheaven.knowledge.models import Chunk, Document

log = logging.getLogger(__name__)

MAX_RETRIES = 3


class IndexingFailed(Exception):
    pass


# The waits between attempts are 5, 25 and 125 seconds.
@app.task(
    name="index_document",
    pass_context=True,
    retry=RetryStrategy(max_attempts=MAX_RETRIES, exponential_wait=5),
)
async def index_document(context: JobContext, tenant_id: str, document_id: str) -> None:
    try:
        await _index(UUID(tenant_id), UUID(document_id))
    except Exception as exc:
        log.error("indexing document %s failed: %s", document_id, type(exc).__name__)
        if context.job.attempts >= MAX_RETRIES:
            await _mark_failed(UUID(tenant_id), UUID(document_id))
        # The queue logs whatever is raised, and a database error can quote the owner's text.
        raise IndexingFailed from None


async def _index(tenant_id: UUID, document_id: UUID) -> None:
    async with tenant_session(tenant_id) as session:
        document = await session.get(Document, document_id)
    if document is None or document.status == "ready":
        return

    pieces = split_text(document.title, document.content)
    # This can take a while, so no transaction is open here.
    vectors = await embed_passages([f"{piece.heading}\n{piece.text}" for piece in pieces])

    async with tenant_session(tenant_id) as session:
        current = await session.get(Document, document_id, with_for_update=True)
        if current is None:
            return
        if (current.title, current.content) != (document.title, document.content):
            return  # Edited meanwhile. That edit queued its own job.

        await session.execute(delete(Chunk).where(Chunk.document_id == document_id))
        session.add_all(
            Chunk(
                tenant_id=tenant_id,
                bot_id=current.bot_id,
                document_id=document_id,
                heading=piece.heading,
                text=piece.text,
                embedding=vector,
            )
            for piece, vector in zip(pieces, vectors, strict=True)
        )
        current.status = "ready"
        current.error = None
        current.embedding_model = settings.embeddings_model


async def _mark_failed(tenant_id: UUID, document_id: UUID) -> None:
    async with tenant_session(tenant_id) as session:
        document = await session.get(Document, document_id, with_for_update=True)
        if document:
            document.status = "failed"
            document.error = "We could not prepare this text. Please try again."

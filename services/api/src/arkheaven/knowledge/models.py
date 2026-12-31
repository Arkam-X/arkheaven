from datetime import datetime
from typing import Any
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, FetchedValue, select
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, column_property, mapped_column

from arkheaven.core.db import Base
from arkheaven.knowledge.embeddings import DIMENSIONS


class Document(Base):
    """Something the owner told us.

    For a Q&A, the title is the question. For a file, it is the file's name, and the content is
    empty until the text has been read. For a website page, there is also a URL.
    """

    __tablename__ = "documents"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=FetchedValue())
    tenant_id: Mapped[UUID]
    bot_id: Mapped[UUID]
    source_type: Mapped[str]
    url: Mapped[str | None]
    title: Mapped[str]
    content: Mapped[str]
    status: Mapped[str] = mapped_column(default="pending")
    error: Mapped[str | None]
    embedding_model: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=FetchedValue()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=FetchedValue()
    )


class DocumentFile(Base):
    """An uploaded file. It is deleted once its text has been read."""

    __tablename__ = "document_files"

    document_id: Mapped[UUID] = mapped_column(primary_key=True)
    tenant_id: Mapped[UUID]
    bot_id: Mapped[UUID]
    data: Mapped[bytes]


class Import(Base):
    """The pages found on a website. It is deleted once the owner has chosen some of them."""

    __tablename__ = "imports"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=FetchedValue())
    tenant_id: Mapped[UUID]
    bot_id: Mapped[UUID]
    url: Mapped[str]
    status: Mapped[str] = mapped_column(default="finding")
    error: Mapped[str | None]
    pages: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=FetchedValue()
    )


class Chunk(Base):
    """A searchable piece of a document."""

    __tablename__ = "chunks"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=FetchedValue())
    tenant_id: Mapped[UUID]
    bot_id: Mapped[UUID]
    document_id: Mapped[UUID] = mapped_column()
    heading: Mapped[str]
    text: Mapped[str]
    # Deferred columns are used inside queries, and not loaded with the chunk.
    embedding: Mapped[list[float]] = mapped_column(Vector(DIMENSIONS), deferred=True)
    search: Mapped[str] = mapped_column(TSVECTOR, server_default=FetchedValue(), deferred=True)
    # The address of the website page it came from, if any.
    url: Mapped[str | None] = column_property(
        select(Document.url).where(Document.id == document_id).scalar_subquery()
    )

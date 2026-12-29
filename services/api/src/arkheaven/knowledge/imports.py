"""Imports a website: we find its pages, the owner chooses, and the chosen ones are indexed."""

import logging
from collections.abc import Sequence
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, func, select

from arkheaven.bots.service import get_bot
from arkheaven.core.db import TenantSession, driver_connection, tenant_session
from arkheaven.core.errors import AppError, NotFound
from arkheaven.core.safe_fetch import FetchError
from arkheaven.identity.limits import LimitReached, lock_and_get_limit
from arkheaven.jobs import app
from arkheaven.knowledge.crawler import crawl
from arkheaven.knowledge.models import Document, Import
from arkheaven.knowledge.service import add_and_index, change_text

log = logging.getLogger(__name__)

# Longer than a crawl can take, so an older one has died.
STUCK_AFTER = timedelta(minutes=10)


class ImportNotReady(AppError):
    status = 409
    code = "import_not_ready"


async def start_import(session: TenantSession, tenant_id: UUID, bot_id: UUID, url: str) -> Import:
    """Look for a website's pages. This replaces the bot's previous list of found pages."""
    await get_bot(session, bot_id, lock=True)
    previous = await session.scalar(select(Import).where(Import.bot_id == bot_id))
    if previous:
        recent = previous.created_at > datetime.now(UTC) - STUCK_AFTER
        if previous.status == "finding" and recent:
            raise ImportNotReady("We are still looking at a website. Please wait for it to finish.")
        await session.delete(previous)
        await session.flush()

    site = Import(tenant_id=tenant_id, bot_id=bot_id, url=url)
    session.add(site)
    await session.flush()
    await session.refresh(site)
    job = find_pages.configure(connection=await driver_connection(session))
    await job.defer_async(tenant_id=str(tenant_id), import_id=str(site.id))
    return site


async def list_imports(session: TenantSession, bot_id: UUID) -> Sequence[Import]:
    """A bot has at most one."""
    await get_bot(session, bot_id)
    return (await session.scalars(select(Import).where(Import.bot_id == bot_id))).all()


async def get_import(session: TenantSession, import_id: UUID, lock: bool = False) -> Import:
    site = await session.get(Import, import_id, with_for_update=lock)
    if site is None:
        raise NotFound("import")
    return site


async def delete_import(session: TenantSession, import_id: UUID) -> None:
    await session.delete(await get_import(session, import_id, lock=True))


@app.task(name="find_pages")
async def find_pages(tenant_id: str, import_id: str) -> None:
    async with tenant_session(UUID(tenant_id)) as session:
        site = await session.get(Import, UUID(import_id))
    if site is None or site.status != "finding":
        return

    status, error, pages = "ready", None, []
    try:
        pages = [asdict(page) for page in await crawl(site.url)]
    except FetchError as exc:
        status, error = "failed", exc.message
    except Exception as exc:
        log.error("import %s failed: %s", import_id, type(exc).__name__)
        status, error = "failed", "Something went wrong. Please try again."

    async with tenant_session(UUID(tenant_id)) as session:
        current = await session.get(Import, UUID(import_id), with_for_update=True)
        if current:
            current.status, current.error, current.pages = status, error, pages


async def add_pages(
    session: TenantSession, import_id: UUID, urls: Sequence[str]
) -> Sequence[Document]:
    """Index the chosen pages. A page that was imported before is updated."""
    site = await get_import(session, import_id, lock=True)
    if site.status != "ready":
        raise ImportNotReady("The pages of this website are not ready.")
    chosen = {page["url"]: page for page in site.pages if page["url"] in urls}
    if len(chosen) != len(set(urls)) or any(page["problem"] for page in chosen.values()):
        raise AppError("Choose pages from the list we found.")

    limit = await lock_and_get_limit(session, "max_pages")
    imported = (Document.bot_id == site.bot_id, Document.source_type == "page")
    others = select(func.count()).where(*imported, Document.url.not_in(chosen))
    if (await session.scalar(others) or 0) + len(chosen) > limit:
        raise LimitReached(f"Your plan allows {limit} website pages per bot")

    query = select(Document).where(*imported, Document.url.in_(chosen)).with_for_update()
    existing = {document.url: document for document in await session.scalars(query)}
    documents = []
    for url, page in chosen.items():
        if document := existing.get(url):
            await change_text(session, document, page["title"], page["content"])
        else:
            document = Document(
                tenant_id=site.tenant_id,
                bot_id=site.bot_id,
                source_type="page",
                url=url,
                title=page["title"],
                content=page["content"],
            )
            await add_and_index(session, document)
        documents.append(document)

    await session.execute(delete(Import).where(Import.id == import_id))
    return documents

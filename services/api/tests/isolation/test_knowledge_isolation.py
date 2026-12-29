from uuid import UUID

import psycopg
import pytest
from conftest import login
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError

from arkheaven.core.db import engine, tenant_session
from arkheaven.identity.service import get_or_create_workspace
from arkheaven.knowledge.embeddings import DIMENSIONS
from arkheaven.knowledge.indexing import _index
from arkheaven.knowledge.models import Chunk, Document, DocumentFile, Import

pytestmark = pytest.mark.usefixtures("signing_key", "empty_queue")

TEXT = {"source_type": "text", "title": "Menu", "content": "Chai Rs 35"}


def test_owner_cannot_reach_another_owners_text(client: TestClient) -> None:
    cafe, salon = login(), login()
    bot = client.post("/v1/bots", headers=cafe, json={"name": "Cafe", "template": "cafe"}).json()
    list_url = f"/v1/bots/{bot['id']}/documents"
    document = client.post(list_url, headers=cafe, json=TEXT).json()
    url = f"/v1/documents/{document['id']}"

    assert client.get(list_url, headers=salon).status_code == 404
    assert client.post(list_url, headers=salon, json=TEXT).status_code == 404
    files_url = f"/v1/bots/{bot['id']}/files?name=menu.txt"
    assert client.post(files_url, headers=salon, content=b"Chai").status_code == 404
    assert client.post(files_url, content=b"Chai").status_code == 401
    imports_url = f"/v1/bots/{bot['id']}/imports"
    site = client.post(imports_url, headers=cafe, json={"url": "shop.test"}).json()
    choose = f"/v1/imports/{site['id']}/documents"
    assert client.post(imports_url, headers=salon, json={"url": "shop.test"}).status_code == 404
    assert client.get(f"/v1/imports/{site['id']}", headers=salon).status_code == 404
    assert client.get(imports_url, headers=salon).status_code == 404
    assert client.delete(f"/v1/imports/{site['id']}", headers=salon).status_code == 404
    assert client.delete(f"/v1/bots/{bot['id']}/pages", headers=salon).status_code == 404
    assert client.post(choose, headers=salon, json={"urls": ["x"]}).status_code == 404
    assert client.get(url, headers=salon).status_code == 404
    assert client.put(url, headers=salon, json=TEXT).status_code == 404
    assert client.post(f"{url}/retry", headers=salon).status_code == 404
    assert client.delete(url, headers=salon).status_code == 404
    assert client.get(url, headers=cafe).json() == document
    assert client.get(url).status_code == 401


@pytest.mark.anyio
async def test_jobs_and_chunks_stay_with_their_tenant(admin: psycopg.Connection) -> None:
    cafe, salon = [await get_or_create_workspace(UUID(int=n)) for n in (101, 102)]
    row = admin.execute(
        "insert into app.bots (tenant_id, public_id, draft_config) values (%s, 'iso', '{}')"
        " returning id",
        [cafe],
    ).fetchone()
    assert row
    async with tenant_session(cafe) as session:
        document = Document(tenant_id=cafe, bot_id=row[0], **TEXT)
        session.add(document)
        await session.flush()
        ids = {"tenant_id": cafe, "bot_id": row[0], "document_id": document.id}
        session.add(Chunk(**ids, heading="Menu", text="Chai", embedding=[1.0] * DIMENSIONS))
        session.add(DocumentFile(**ids, data=b"Chai"))
        session.add(Import(tenant_id=cafe, bot_id=row[0], url="shop.test"))

    async with tenant_session(salon) as session:
        assert await session.scalar(select(func.count()).select_from(Chunk)) == 0
        assert await session.scalar(select(func.count()).select_from(Document)) == 0
        assert await session.scalar(select(func.count()).select_from(DocumentFile)) == 0
        assert await session.scalar(select(func.count()).select_from(Import)) == 0

    # A job with the wrong tenant finds nothing. With no fake server here, embedding would fail.
    await _index(salon, document.id)

    # Neither can a tenant attach its own row to another tenant's document.
    for tenant_id in (cafe, salon):
        with pytest.raises(DBAPIError):
            async with tenant_session(salon) as session:
                chunk = Chunk(**{**ids, "tenant_id": tenant_id}, heading="x", text="x")
                chunk.embedding = [1.0] * DIMENSIONS
                session.add(chunk)
    await engine.dispose()

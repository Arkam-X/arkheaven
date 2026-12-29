import sys
import zipfile
from io import BytesIO
from pathlib import Path
from typing import Any

import docx
import httpx2
import psycopg
import pytest
from conftest import Serve, login
from fastapi.testclient import TestClient
from test_indexing import FAILING, chunks, embed, make_retries_due, work

from arkheaven.knowledge import uploads
from arkheaven.knowledge.parsers import UnreadableFile

pytestmark = pytest.mark.usefixtures("signing_key", "empty_queue")

FILES = Path(__file__).parent.parent / "files"


@pytest.fixture
def owner(client: TestClient) -> dict[str, str]:
    return login()


@pytest.fixture
def bot_url(client: TestClient, owner: dict[str, str]) -> str:
    body = {"name": "Chai Junction", "template": "cafe"}
    return f"/v1/bots/{client.post('/v1/bots', headers=owner, json=body).json()['id']}"


@pytest.fixture
def upload(client: TestClient, owner: dict[str, str], bot_url: str) -> Any:
    def send(name: str, data: bytes) -> httpx2.Response:
        url = f"{bot_url}/files"
        return client.post(url, headers=owner, params={"name": name}, content=data)

    return send


def stored_files(admin: psycopg.Connection, document: dict[str, Any]) -> int:
    query = "select count(*) from app.document_files where document_id = %s"
    row = admin.execute(query, [document["id"]]).fetchone()
    assert row
    return int(row[0])


def test_file_becomes_searchable(
    client: TestClient, owner: dict[str, str], upload: Any, serve: Serve, admin: psycopg.Connection
) -> None:
    serve(embed)
    response = upload("मेनू.md", "# Chai\nMasala chai ₹35".encode())
    assert response.status_code == 201, response.text
    document = response.json()
    assert (document["source_type"], document["title"]) == ("file", "मेनू.md")
    assert (document["status"], stored_files(admin, document)) == ("pending", 1)

    work(client)
    url = f"/v1/documents/{document['id']}"
    assert client.get(url, headers=owner).json()["status"] == "ready"
    assert chunks(admin, document) == [("मेनू.md > Chai", "Masala chai ₹35")]
    assert stored_files(admin, document) == 0  # Only its text is kept.

    edit = client.put(url, headers=owner, json={"title": "Menu", "content": "Chai"})
    assert edit.status_code == 400


def test_unreadable_file_is_reported_without_retries(
    client: TestClient,
    owner: dict[str, str],
    upload: Any,
    serve: Serve,
    admin: psycopg.Connection,
    caplog: pytest.LogCaptureFixture,
) -> None:
    requests = serve(embed)
    locked = upload("locked.pdf", (FILES / "locked.pdf").read_bytes()).json()
    broken = upload("broken.docx", b"PK\x03\x04 private words").json()
    work(client)

    def error(document: dict[str, Any]) -> str:
        shown = client.get(f"/v1/documents/{document['id']}", headers=owner).json()
        assert shown["status"] == "failed"
        return str(shown["error"])

    assert "password" in error(locked)
    assert "damaged" in error(broken)
    assert requests == []
    assert "private words" not in caplog.text
    jobs = admin.execute(
        "select count(*) from jobs.procrastinate_jobs"
        " where task_name = 'index_document' and status = 'todo'"
    )
    assert jobs.fetchone() == (0,)

    # "Try again" reads the same file again.
    client.post(f"/v1/documents/{locked['id']}/retry", headers=owner)
    work(client)
    assert "password" in error(locked)


def test_file_is_kept_until_it_is_indexed(
    client: TestClient, upload: Any, serve: Serve, admin: psycopg.Connection
) -> None:
    serve(FAILING)
    document = upload("menu.txt", b"Chai Rs 35").json()
    work(client)
    assert stored_files(admin, document) == 1

    serve(embed)
    make_retries_due(admin)
    work(client)
    assert chunks(admin, document) == [("menu.txt", "Chai Rs 35")]


def test_deleting_a_file_that_is_waiting(
    client: TestClient, owner: dict[str, str], upload: Any, admin: psycopg.Connection
) -> None:
    document = upload("menu.txt", b"Chai Rs 35").json()
    assert client.delete(f"/v1/documents/{document['id']}", headers=owner).status_code == 204
    assert stored_files(admin, document) == 0
    work(client)


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("menu.exe", b"MZ"),
        ("menu.doc", b"\xd0\xcf\x11\xe0"),
        ("menu", b"Chai"),
        ("menu.pdf", b"Chai"),
        ("menu.docx", b"\xd0\xcf\x11\xe0"),  # what Word writes when a file has a password
        ("menu.txt", b"\x89PNG\0\0"),
        ("menu.txt", b""),
    ],
)
def test_wrong_types_are_refused(upload: Any, name: str, data: bytes) -> None:
    response = upload(name, data)
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "unsupported_file"


def test_size_limit(upload: Any) -> None:
    assert upload("a.txt", b"a" * uploads.MAX_SIZE).status_code == 201
    response = upload("a.txt", b"a" * (uploads.MAX_SIZE + 1))
    assert (response.status_code, response.json()["error"]["code"]) == (413, "file_too_large")


def test_files_and_texts_have_separate_limits(
    client: TestClient, owner: dict[str, str], bot_url: str, upload: Any, admin: psycopg.Connection
) -> None:
    workspace = client.get("/v1/me", headers=owner).json()["workspace"]["id"]
    limits = '{"max_files": 1, "max_typed_documents": 1}'
    admin.execute("update app.tenants set entitlements = %s where id = %s", [limits, workspace])
    text = {"source_type": "text", "title": "Menu", "content": "Chai"}

    assert upload("a.txt", b"Chai").status_code == 201
    assert client.post(f"{bot_url}/documents", headers=owner, json=text).status_code == 201
    assert upload("b.txt", b"Chai").json()["error"]["code"] == "limit_reached"
    assert client.post(f"{bot_url}/documents", headers=owner, json=text).status_code == 403


@pytest.mark.anyio
async def test_slow_file_is_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(uploads, "MAX_SECONDS", 0.01)
    with pytest.raises(UnreadableFile, match="too long"):
        await uploads.extract_text("a.txt", b"Chai")


@pytest.mark.anyio
@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such memory limit")
async def test_file_that_needs_too_much_memory_is_stopped() -> None:
    """A small Word file that grows to 600 MB when it is opened."""
    original, bomb = BytesIO(), BytesIO()
    docx.Document().save(original)
    with zipfile.ZipFile(original) as source, zipfile.ZipFile(bomb, "w", 8) as target:
        for name in source.namelist():
            if name != "word/document.xml":
                target.writestr(name, source.read(name))
        with target.open("word/document.xml", "w") as part:
            for _ in range(600):
                part.write(b" " * 1024 * 1024)
    assert len(bomb.getvalue()) < uploads.MAX_SIZE

    with pytest.raises(UnreadableFile, match="could not read"):
        await uploads.extract_text("a.docx", bomb.getvalue())

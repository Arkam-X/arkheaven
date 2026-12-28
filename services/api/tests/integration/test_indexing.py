import json
import os
import subprocess
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import httpx2
import psycopg
import pytest
from conftest import Answer, Serve, login
from fastapi.testclient import TestClient

from arkheaven.jobs import app as jobs
from arkheaven.jobs import retry_stalled_jobs
from arkheaven.knowledge.embeddings import DIMENSIONS

pytestmark = pytest.mark.usefixtures("signing_key", "database")

MENU = {"title": "Menu", "content": "## Chai\nMasala chai Rs 35\n## Snacks\nVada pav Rs 30"}
FAILING: Answer = lambda request: httpx2.Response(500)  # noqa: E731


def embed(request: httpx2.Request) -> httpx2.Response:
    texts = json.loads(request.content)["input"]
    data = [{"index": i, "embedding": [1.0] * DIMENSIONS} for i in range(len(texts))]
    return httpx2.Response(200, json={"data": data})


@pytest.fixture
def owner(client: TestClient) -> dict[str, str]:
    return login()


@pytest.fixture
def documents_url(client: TestClient, owner: dict[str, str]) -> str:
    body = {"name": "Chai Junction", "template": "cafe"}
    bot = client.post("/v1/bots", headers=owner, json=body).json()
    return f"/v1/bots/{bot['id']}/documents"


@pytest.fixture(autouse=True)
def empty_queue(admin: psycopg.Connection) -> Iterator[None]:
    yield
    admin.execute("set search_path = jobs")  # its triggers need this
    admin.execute("delete from procrastinate_jobs")


def add(client: TestClient, owner: dict[str, str], url: str, **changes: str) -> dict[str, Any]:
    response = client.post(url, headers=owner, json={"source_type": "text", **MENU, **changes})
    assert response.status_code == 201, response.text
    document: dict[str, Any] = response.json()
    return document


def work(client: TestClient) -> None:
    """Run every job that is due, as the worker would."""

    async def run() -> None:
        async with jobs.open_async():
            await jobs.run_worker_async(
                wait=False, listen_notify=False, install_signal_handlers=False
            )

    assert client.portal
    client.portal.call(run)


def make_retries_due(admin: psycopg.Connection) -> None:
    admin.execute("update jobs.procrastinate_jobs set scheduled_at = null where status = 'todo'")


def chunks(admin: psycopg.Connection, document: dict[str, Any]) -> list[tuple[Any, ...]]:
    query = "select heading, text from app.chunks where document_id = %s order by heading"
    return admin.execute(query, [document["id"]]).fetchall()


def test_text_becomes_searchable(
    client: TestClient,
    owner: dict[str, str],
    documents_url: str,
    serve: Serve,
    admin: psycopg.Connection,
) -> None:
    requests = serve(embed)
    document = add(client, owner, documents_url)
    assert document["status"] == "pending"
    assert requests == []  # The owner does not wait for this.

    work(client)
    [listed] = client.get(documents_url, headers=owner).json()
    assert listed["status"] == "ready"
    assert "content" not in listed
    assert chunks(admin, document) == [
        ("Menu > Chai", "Masala chai Rs 35"),
        ("Menu > Snacks", "Vada pav Rs 30"),
    ]
    assert "Menu > Chai\nMasala chai Rs 35" in json.loads(requests[0].content)["input"][0]


def test_unchanged_text_is_skipped(
    client: TestClient, owner: dict[str, str], documents_url: str, serve: Serve
) -> None:
    requests = serve(embed)
    url = f"/v1/documents/{add(client, owner, documents_url)['id']}"
    work(client)
    saved = client.put(url, headers=owner, json=MENU).json()
    work(client)

    assert saved["status"] == "ready"
    assert len(requests) == 1


def test_old_text_stays_until_the_new_text_is_ready(
    client: TestClient,
    owner: dict[str, str],
    documents_url: str,
    serve: Serve,
    admin: psycopg.Connection,
) -> None:
    serve(embed)
    document = add(client, owner, documents_url)
    url = f"/v1/documents/{document['id']}"
    work(client)
    old = chunks(admin, document)

    edited = client.put(url, headers=owner, json={"title": "Menu", "content": "Chai Rs 40"})
    assert edited.json()["status"] == "pending"
    serve(FAILING)
    work(client)
    assert chunks(admin, document) == old

    serve(embed)
    make_retries_due(admin)
    work(client)
    assert chunks(admin, document) == [("Menu", "Chai Rs 40")]
    assert client.get(url, headers=owner).json()["status"] == "ready"


def test_text_edited_while_it_is_being_indexed(
    client: TestClient,
    owner: dict[str, str],
    documents_url: str,
    serve: Serve,
    admin: psycopg.Connection,
) -> None:
    document = add(client, owner, documents_url)

    def edit_then_embed(request: httpx2.Request) -> httpx2.Response:
        admin.execute(
            "update app.documents set content = 'Chai Rs 40' where id = %s", [document["id"]]
        )
        return embed(request)

    serve(edit_then_embed)
    work(client)
    assert chunks(admin, document) == []
    status = client.get(f"/v1/documents/{document['id']}", headers=owner).json()["status"]
    assert status == "pending"


def test_failure_is_shown_and_can_be_retried(
    client: TestClient,
    owner: dict[str, str],
    documents_url: str,
    serve: Serve,
    admin: psycopg.Connection,
    caplog: pytest.LogCaptureFixture,
) -> None:
    requests = serve(FAILING)
    url = f"/v1/documents/{add(client, owner, documents_url)['id']}"
    for _ in range(5):
        work(client)
        make_retries_due(admin)

    failed = client.get(url, headers=owner).json()
    assert failed["status"] == "failed"
    assert "try again" in failed["error"]
    assert len(requests) == 4  # One attempt and three retries.
    assert "Masala chai" not in caplog.text

    serve(embed)
    assert client.post(f"{url}/retry", headers=owner).json()["status"] == "pending"
    work(client)
    ready = client.get(url, headers=owner).json()
    assert (ready["status"], ready["error"]) == ("ready", None)


def test_worker_crash_does_not_lose_the_job(
    client: TestClient,
    owner: dict[str, str],
    documents_url: str,
    serve: Serve,
    admin: psycopg.Connection,
) -> None:
    document = add(client, owner, documents_url)
    reached, finish = threading.Event(), threading.Event()

    class SlowEmbeddings(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            reached.set()
            finish.wait(30)

    server = HTTPServer(("127.0.0.1", 0), SlowEmbeddings)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    # A real worker in its own process, killed while it waits for the embeddings.
    worker = subprocess.Popen(
        [sys.executable, "-m", "procrastinate", "--app=arkheaven.jobs.app", "worker"],
        env={**os.environ, "EMBEDDINGS_URL": f"http://127.0.0.1:{server.server_port}"},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        assert reached.wait(20), "the worker did not start the job"
    finally:
        worker.kill()
        worker.wait()
        finish.set()
        server.shutdown()
        server.server_close()

    serve(embed)
    work(client)
    assert chunks(admin, document) == []  # Still held by the dead worker.

    admin.execute(
        "update jobs.procrastinate_workers set last_heartbeat = now() - interval '1 minute'"
    )

    async def recover() -> None:
        async with jobs.open_async():
            await retry_stalled_jobs(timestamp=0)

    assert client.portal
    client.portal.call(recover)
    work(client)
    assert len(chunks(admin, document)) == 2


def test_deleting_removes_the_chunks(
    client: TestClient,
    owner: dict[str, str],
    documents_url: str,
    serve: Serve,
    admin: psycopg.Connection,
) -> None:
    serve(embed)
    first, second = (add(client, owner, documents_url) for _ in range(2))
    work(client)
    assert client.delete(f"/v1/documents/{first['id']}", headers=owner).status_code == 204
    assert chunks(admin, first) == []

    client.delete(documents_url.removesuffix("/documents"), headers=owner)
    assert chunks(admin, second) == []


def test_document_deleted_before_its_job_runs(
    client: TestClient, owner: dict[str, str], documents_url: str, serve: Serve
) -> None:
    requests = serve(embed)
    document = add(client, owner, documents_url)
    client.delete(f"/v1/documents/{document['id']}", headers=owner)
    work(client)
    assert requests == []


def test_refused_text_leaves_no_job(
    client: TestClient, owner: dict[str, str], documents_url: str, admin: psycopg.Connection
) -> None:
    workspace = client.get("/v1/me", headers=owner).json()["workspace"]["id"]
    limit = """update app.tenants set entitlements = '{"max_typed_documents": 1}' where id = %s"""
    admin.execute(limit, [workspace])
    add(client, owner, documents_url)

    body = {"source_type": "qa", "title": "Delivery?", "content": "Yes"}
    refused = client.post(documents_url, headers=owner, json=body)
    assert refused.json()["error"]["code"] == "limit_reached"
    blank = client.post(documents_url, headers=owner, json={**body, "content": "  "})
    assert blank.status_code == 422
    count = admin.execute(
        "select count(*) from jobs.procrastinate_jobs where task_name = 'index_document'"
    )
    assert count.fetchone() == (1,)

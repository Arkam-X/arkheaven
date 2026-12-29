from typing import Any

import psycopg
import pytest
from conftest import Serve, login
from fastapi.testclient import TestClient
from test_indexing import chunks, embed, work

from arkheaven.core.safe_fetch import FetchError
from arkheaven.knowledge import imports
from arkheaven.knowledge.crawler import FoundPage

pytestmark = pytest.mark.usefixtures("signing_key", "empty_queue")

HOME = FoundPage("https://shop.test/", "Asha Cafe", "Open 9 am to 10 pm", None)
MENU = FoundPage("https://shop.test/menu", "Menu", "# Chai\nMasala chai ₹35", None)
APP = FoundPage("https://shop.test/app", "App", "", "This page needs JavaScript")


@pytest.fixture
def owner(client: TestClient) -> dict[str, str]:
    return login()


@pytest.fixture
def bot_url(client: TestClient, owner: dict[str, str]) -> str:
    body = {"name": "Chai Junction", "template": "cafe"}
    return f"/v1/bots/{client.post('/v1/bots', headers=owner, json=body).json()['id']}"


@pytest.fixture
def website(monkeypatch: pytest.MonkeyPatch) -> list[FoundPage]:
    """The pages the crawler finds."""
    pages = [HOME, MENU, APP]

    async def crawl(address: str) -> list[FoundPage]:
        return list(pages)

    monkeypatch.setattr(imports, "crawl", crawl)
    return pages


@pytest.fixture
def find(client: TestClient, owner: dict[str, str], bot_url: str, website: list[FoundPage]) -> Any:
    """Import the website, up to the point where the owner chooses pages."""

    def run() -> dict[str, Any]:
        started = client.post(f"{bot_url}/imports", headers=owner, json={"url": " shop.test "})
        assert started.status_code == 201, started.text
        assert (started.json()["status"], started.json()["url"]) == ("finding", "shop.test")
        work(client)
        site: dict[str, Any] = client.get(url(started.json()), headers=owner).json()
        return site

    return run


def url(site: dict[str, Any]) -> str:
    return f"/v1/imports/{site['id']}"


def test_owner_chooses_pages(
    client: TestClient,
    owner: dict[str, str],
    bot_url: str,
    find: Any,
    serve: Serve,
    admin: psycopg.Connection,
) -> None:
    requests = serve(embed)
    site = find()
    assert site["status"] == "ready"
    assert site["pages"][1] == {"url": MENU.url, "title": "Menu", "problem": None}
    assert site["pages"][2]["problem"] == APP.problem
    assert client.get(f"{bot_url}/documents", headers=owner).json() == []
    assert requests == []  # Nothing is indexed before the owner chooses.

    body = {"urls": [MENU.url]}
    response = client.post(f"{url(site)}/documents", headers=owner, json=body)
    assert response.status_code == 201, response.text
    [document] = response.json()
    assert (document["source_type"], document["url"]) == ("page", MENU.url)
    work(client)
    assert chunks(admin, document) == [("Menu > Chai", "Masala chai ₹35")]
    assert client.get(url(site), headers=owner).status_code == 404

    edit = client.put(
        f"/v1/documents/{document['id']}", headers=owner, json={"title": "a", "content": "b"}
    )
    assert edit.status_code == 400


def test_importing_again_updates_the_same_page(
    client: TestClient,
    owner: dict[str, str],
    bot_url: str,
    find: Any,
    website: list[FoundPage],
    serve: Serve,
    admin: psycopg.Connection,
) -> None:
    requests = serve(embed)
    body = {"urls": [HOME.url, MENU.url]}
    client.post(f"{url(find())}/documents", headers=owner, json=body)
    work(client)
    assert len(requests) == 2

    website[1] = FoundPage(MENU.url, "Menu", "Masala chai ₹40", None)
    client.post(f"{url(find())}/documents", headers=owner, json=body)
    work(client)
    assert len(requests) == 3  # The home page did not change.
    documents = client.get(f"{bot_url}/documents", headers=owner).json()
    assert len(documents) == 2
    [menu] = [document for document in documents if document["url"] == MENU.url]
    assert chunks(admin, menu) == [("Menu", "Masala chai ₹40")]


def test_only_usable_pages_from_the_list(
    client: TestClient, owner: dict[str, str], find: Any
) -> None:
    site = find()
    for urls in ([APP.url], [MENU.url, "https://other.test/"]):
        response = client.post(f"{url(site)}/documents", headers=owner, json={"urls": urls})
        assert response.status_code == 400
    empty = client.post(f"{url(site)}/documents", headers=owner, json={"urls": []})
    assert empty.status_code == 422


def test_page_limit(
    client: TestClient, owner: dict[str, str], find: Any, admin: psycopg.Connection
) -> None:
    workspace = client.get("/v1/me", headers=owner).json()["workspace"]["id"]
    limit = """update app.tenants set entitlements = '{"max_pages": 1}' where id = %s"""
    admin.execute(limit, [workspace])

    def choose(*urls: str) -> int:
        body = {"urls": urls}
        return client.post(f"{url(find())}/documents", headers=owner, json=body).status_code

    assert choose(HOME.url, MENU.url) == 403
    assert choose(MENU.url) == 201
    assert choose(MENU.url) == 201  # Updating a page does not count twice.
    assert choose(HOME.url) == 403


@pytest.mark.parametrize(
    ("problem", "message"),
    [
        (FetchError("This website asks not to be read"), "This website asks not to be read"),
        (ValueError("private words"), "Something went wrong. Please try again."),
    ],
)
def test_failed_import(
    client: TestClient,
    owner: dict[str, str],
    find: Any,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    problem: Exception,
    message: str,
) -> None:
    async def fail(address: str) -> None:
        raise problem

    monkeypatch.setattr(imports, "crawl", fail)
    site = find()
    assert (site["status"], site["error"], site["pages"]) == ("failed", message, [])
    assert "private words" not in caplog.text
    choose = client.post(f"{url(site)}/documents", headers=owner, json={"urls": [HOME.url]})
    assert choose.status_code == 409


def test_one_import_at_a_time(
    client: TestClient, owner: dict[str, str], bot_url: str, find: Any, admin: psycopg.Connection
) -> None:
    def start() -> int:
        body = {"url": "shop.test"}
        return client.post(f"{bot_url}/imports", headers=owner, json=body).status_code

    first = find()
    assert start() == 201  # The old list is finished, so it is replaced.
    assert client.get(url(first), headers=owner).status_code == 404
    assert start() == 409
    admin.execute("update app.imports set created_at = now() - interval '11 minutes'")
    assert start() == 201


def test_dismissing_an_import(
    client: TestClient, owner: dict[str, str], bot_url: str, find: Any
) -> None:
    site = find()
    assert client.get(f"{bot_url}/imports", headers=owner).json() == [site]
    assert client.delete(url(site), headers=owner).status_code == 204
    assert client.get(f"{bot_url}/imports", headers=owner).json() == []


def test_deleting_all_pages_keeps_the_rest(
    client: TestClient,
    owner: dict[str, str],
    bot_url: str,
    find: Any,
    serve: Serve,
    admin: psycopg.Connection,
) -> None:
    serve(embed)
    body = {"urls": [HOME.url, MENU.url]}
    pages = client.post(f"{url(find())}/documents", headers=owner, json=body).json()
    text = {"source_type": "text", "title": "Parking", "content": "Free"}
    client.post(f"{bot_url}/documents", headers=owner, json=text)
    work(client)
    assert chunks(admin, pages[0])

    assert client.delete(f"{bot_url}/pages", headers=owner).status_code == 204
    left = client.get(f"{bot_url}/documents", headers=owner).json()
    assert [document["title"] for document in left] == ["Parking"]
    assert chunks(admin, pages[0]) == []  # So the bot can no longer find it.

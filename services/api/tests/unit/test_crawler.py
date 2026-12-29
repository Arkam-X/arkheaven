import pytest

from arkheaven.core.safe_fetch import FetchError, Page
from arkheaven.knowledge import crawler
from arkheaven.knowledge.crawler import crawl

pytestmark = pytest.mark.anyio

SHOP = "https://shop.test"
LONG = "We sell fresh snacks and tea every day of the week, made in our own kitchen in Pune. " * 2


class Site:
    """A website made of a dictionary. A string starting with "-> " is a redirect."""

    def __init__(self, pages: dict[str, str]) -> None:
        self.pages = {"/robots.txt": "", **pages}
        self.status: dict[str, int] = {}
        self.opened: list[str] = []

    async def fetch(self, url: str) -> Page:
        self.opened.append(url)
        path = url.removeprefix(SHOP) or "/"
        body = self.pages.get(path)
        if body is None:
            return Page(url, self.status.get(path, 404), "text/html", b"Not found")
        if body.startswith("-> "):
            return await self.fetch(body.removeprefix("-> "))
        kind = "application/pdf" if body == "PDF" else "text/html; charset=utf-8"
        return Page(url, self.status.get(path, 200), kind, body.encode())


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> Site:
    site = Site({})
    monkeypatch.setattr(crawler, "fetch", site.fetch)
    monkeypatch.setattr(crawler, "PAUSE", 0)
    return site


def links(*targets: str) -> str:
    return "".join(f'<a href="{target}">link</a>' for target in targets)


async def test_follows_links_on_the_same_site(site: Site) -> None:
    same_page = ("/menu/", "/menu#top", f"{SHOP}/menu", "http://www.shop.test/menu")
    elsewhere = ("https://other.test/", "https://blog.shop.test/", "mailto:a@shop.test", "tel:98")
    files = ("/menu.pdf", "/photo.JPG", "/brochure", "http://[")
    site.pages |= {
        "/": f"<title>Home</title><p>{LONG}{links('/about', *same_page, *elsewhere, *files)}",
        "/about": f"<p>About. {LONG}{links('/', 'team.html', '/missing')}",
        "/menu/": f"<p>Menu. {LONG}",
        "/team.html": f"<p>Team. {LONG}",
        "/brochure": "PDF",
    }
    pages = await crawl("shop.test")
    urls = [page.url for page in pages]
    assert urls == [SHOP, f"{SHOP}/about", f"{SHOP}/menu/", f"{SHOP}/team.html"]
    assert [page.title for page in pages] == ["Home", "about", "menu", "team.html"]
    assert not any(page.problem for page in pages)
    assert len(site.opened) == len(set(site.opened))
    assert all(url.startswith(SHOP) for url in site.opened)


async def test_robots_rules(site: Site) -> None:
    site.pages |= {
        "/robots.txt": "User-agent: *\nDisallow: /private\nDisallow: /*?sort=\nAllow: /private/ok",
        "/": LONG + links("/private/a", "/private/ok", "/menu?sort=price"),
        "/private/a": "Secret",
        "/private/ok": f"Fine. {LONG}",
        "/menu?sort=price": "Sorted",
    }
    assert [page.url for page in await crawl(SHOP)] == [SHOP, f"{SHOP}/private/ok"]
    assert f"{SHOP}/private/a" not in site.opened


async def test_robots_rules_that_forbid_everything(site: Site) -> None:
    site.pages |= {"/robots.txt": "User-agent: ArkheavenBot\nDisallow: /", "/": LONG}
    with pytest.raises(FetchError, match="asks not to be read"):
        await crawl(SHOP)
    assert site.opened == [f"{SHOP}/robots.txt"]


async def test_robots_rules_that_cannot_be_read(site: Site) -> None:
    site.status["/robots.txt"] = 503
    with pytest.raises(FetchError, match="not working right now"):
        await crawl(SHOP)


async def test_stops_at_the_page_limit(site: Site) -> None:
    site.pages["/"] = LONG + links(*(f"/p?id={n}" for n in range(30)), *map(str, range(40)))
    site.pages |= {f"/{n}": f"Page {n}. {LONG}" for n in range(40)}
    site.pages |= {f"/p?id={n}": f"Query {n}. {LONG}" for n in range(30)}
    urls = [page.url for page in await crawl(SHOP)]
    assert len(urls) == crawler.MAX_PAGES
    assert sum("?" in url for url in urls) == 9  # These come after all 40 plain addresses.


async def test_stops_when_time_is_up(site: Site, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(crawler, "MAX_SECONDS", 0)
    site.pages |= {"/": LONG + links("/a"), "/a": LONG}
    site.pages["/robots.txt"] = "User-agent: *\nCrawl-delay: 5"
    assert len(await crawl(SHOP)) == 1


async def test_pages_that_need_javascript(site: Site) -> None:
    site.pages |= {
        "/": "<div id=app></div><script src=app.js></script>"
        f"<noscript>Turn on JavaScript</noscript>{links('/empty', '/short')}",
        "/empty": "<p> </p>",
        "/short": "<p>Call 98200 00000</p>",
    }
    home, empty, short = await crawl(SHOP)
    assert home.problem and "JavaScript" in home.problem and home.content == ""
    assert empty.problem == "This page has no text."
    assert (short.problem, short.content) == (None, "Call 98200 00000")


async def test_header_and_footer_are_kept_once(site: Site) -> None:
    def page(body: str) -> str:
        return f"<p>Asha Cafe</p>{body}{links('/a', '/b', '/c')}<footer>Open 9-9<br>Pune</footer>"

    site.pages |= {
        "/": page("<p>Welcome</p>"),
        "/a": page("<p>Chai</p><p>In stock</p><p>Hot</p>"),
        "/b": page("<p>Vada</p><p>In stock</p><p>Spicy</p>"),
        "/c": page("<p>Samosa</p><p>In stock</p><p>Fresh</p>"),
    }
    home, first, *_ = await crawl(SHOP)
    assert home.content.splitlines() == ["Asha Cafe", "Welcome", "linklinklink", "Open 9-9", "Pune"]
    assert first.content.splitlines() == ["Chai", "In stock", "Hot"]


async def test_copies_and_redirects(site: Site) -> None:
    site.pages |= {
        "/": LONG + links("/index.html", "/old", "/away", "/new"),
        "/index.html": LONG + links("/index.html", "/old", "/away", "/new"),
        "/old": f"-> {SHOP}/new",
        "/new": f"New. {LONG}",
        "/away": "-> https://other.test/",
    }
    assert [page.url for page in await crawl(SHOP)] == [SHOP, f"{SHOP}/new"]


@pytest.mark.parametrize(
    ("status", "message"), [(403, "does not let us read it"), (404, "could not open")]
)
async def test_first_page_fails(site: Site, status: int, message: str) -> None:
    site.pages["/"] = LONG
    site.status["/"] = status
    with pytest.raises(FetchError, match=message):
        await crawl(SHOP)


async def test_first_page_leads_to_another_site(site: Site) -> None:
    site.pages |= {"/": "-> https://other.test/", "https://other.test/": LONG}
    with pytest.raises(FetchError, match=r"leads to other\.test"):
        await crawl(SHOP)

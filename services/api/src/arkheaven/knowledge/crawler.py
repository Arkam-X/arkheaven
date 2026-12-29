"""Finds the pages of a website and reads their text."""

import asyncio
import time
from collections import Counter, deque
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import PurePosixPath

import httpx2
from protego import Protego

from arkheaven.core.safe_fetch import USER_AGENT, FetchError, Page, fetch
from arkheaven.knowledge.extract import PageText, read_page

MAX_PAGES = 50
MAX_SECONDS = 300
PAUSE = 0.5  # seconds between pages, unless the site asks for more
MAX_TEXT = 100_000  # characters per page
MIN_TEXT = 100

PAGE_ENDINGS = ("", ".html", ".htm", ".php", ".asp", ".aspx", ".jsp")


@dataclass
class FoundPage:
    url: str
    title: str
    content: str
    problem: str | None  # why this page cannot be used


async def crawl(address: str) -> list[FoundPage]:
    """Follow links from the given page, nearest pages first."""
    try:
        start = httpx2.URL(address if "://" in address else f"https://{address}")
    except httpx2.InvalidURL:
        raise FetchError("Enter a normal website address, such as https://example.com.") from None
    robots = await _read_robots(start)
    if not robots.can_fetch(str(start), USER_AGENT):
        raise FetchError("This website asks not to be read by programs like ours.")
    pause = robots.crawl_delay(USER_AGENT) or PAUSE

    first = await _open_first(start)
    pages = {first.url: await asyncio.to_thread(read_page, first.body)}
    seen = {_key(start), _key(httpx2.URL(first.url))}
    # Addresses with a "?" are often the same page sorted another way, so they come last.
    plain: deque[httpx2.URL] = deque()
    with_query: deque[httpx2.URL] = deque()

    def queue_links(page: PageText, base: str) -> None:
        for url in _page_links(page, httpx2.URL(base)):
            if _site(url) == _site(start) and _key(url) not in seen:
                seen.add(_key(url))
                if robots.can_fetch(str(url), USER_AGENT):
                    (with_query if url.query else plain).append(url)

    queue_links(pages[first.url], first.url)
    deadline = time.monotonic() + MAX_SECONDS
    while (plain or with_query) and len(pages) < MAX_PAGES:
        if time.monotonic() + pause > deadline:
            break
        await asyncio.sleep(pause)
        url = (plain or with_query).popleft()
        try:
            page = await fetch(str(url))
        except FetchError:
            continue  # A broken link should not stop the import.
        final = httpx2.URL(page.url)
        moved = _key(final) != _key(url)
        if moved and (_site(final) != _site(start) or _key(final) in seen):
            continue
        if not _is_html(page) or not robots.can_fetch(page.url, USER_AGENT):
            continue
        seen.add(_key(final))
        text = await asyncio.to_thread(read_page, page.body)
        if all(text.lines != other.lines for other in pages.values()) or not text.lines:
            pages[page.url] = text
        queue_links(text, page.url)

    _remove_repeats(list(pages.values()))
    return [_describe(url, page) for url, page in pages.items()]


async def _read_robots(start: httpx2.URL) -> Protego:
    page = await fetch(str(start.join("/robots.txt")))
    if page.status >= 500:  # The rules are unknown, so stay away.
        raise FetchError("This website is not working right now. Please try again later.")
    rules = page.body.decode("utf-8", "ignore") if page.status == 200 else ""
    return Protego.parse(rules)


async def _open_first(start: httpx2.URL) -> Page:
    page = await fetch(str(start))
    if page.status in (401, 403, 429):
        raise FetchError("This website does not let us read it. Type the details in instead.")
    if not _is_html(page):
        raise FetchError("We could not open this page. Check the address.")
    final = httpx2.URL(page.url)
    if _site(final) != _site(start):
        raise FetchError(f"This address leads to {final.host}. Enter that address instead.")
    return page


def _is_html(page: Page) -> bool:
    kind = page.content_type.split(";")[0].strip().lower()
    return page.status == 200 and kind in ("text/html", "application/xhtml+xml")


def _site(url: httpx2.URL) -> str:
    return url.host.removeprefix("www.")


def _key(url: httpx2.URL) -> tuple[str, str, bytes]:
    """The same for addresses that differ only in http, www, a last "/" or a "#" part."""
    return _site(url), url.path.rstrip("/"), url.query


def _page_links(page: PageText, base: httpx2.URL) -> Iterator[httpx2.URL]:
    for link in page.links:
        try:
            url = base.join(link.strip()).copy_with(fragment=None)
        except httpx2.InvalidURL:
            continue
        ending = PurePosixPath(url.path).suffix.lower()
        if url.scheme in ("http", "https") and ending in PAGE_ENDINGS:
            yield url


def _remove_repeats(pages: list[PageText]) -> None:
    """Keep the site's header and footer on the first page only.

    The footer often holds the address and opening hours, so it cannot simply be dropped.
    """
    counts = Counter(line for page in pages for line in set(page.lines))
    repeated = {line for line, count in counts.items() if count > max(2, len(pages) / 2)}
    for page in pages[1:]:
        # Only from the top and bottom: "In stock" on every product page must stay.
        start, end = 0, len(page.lines)
        while start < end and page.lines[start] in repeated:
            start += 1
        while end > start and page.lines[end - 1] in repeated:
            end -= 1
        page.lines = page.lines[start:end]


def _describe(url: str, page: PageText) -> FoundPage:
    content = "\n".join(page.lines)
    problem = None
    if len(content) < MIN_TEXT and page.has_scripts:
        problem = "This page needs JavaScript, so we could not read it. Type the details instead."
    elif not content:
        problem = "This page has no text."
    elif len(content) > MAX_TEXT:
        problem = "This page has too much text."
    title = (page.title or httpx2.URL(url).path.strip("/") or url)[:300]
    return FoundPage(url, title, "" if problem else content, problem)

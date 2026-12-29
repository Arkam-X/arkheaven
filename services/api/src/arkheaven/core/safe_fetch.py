"""Downloads a public web page whose address was typed by a user.

Such an address could point at our own server, database or cloud account. So we look up the
host ourselves, refuse anything that is not public, and connect to the exact IP we checked.
"""

import asyncio
import socket
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv6Address, IPv6Network, ip_address

import httpx2

from arkheaven.core.errors import AppError

MAX_SIZE = 5 * 1024 * 1024
MAX_SECONDS = 15  # for the whole download, with redirects
MAX_REDIRECTS = 5
USER_AGENT = "ArkheavenBot/1.0"
HEADERS = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"}

PUBLIC_IPV6 = IPv6Network("2000::/3")
IPV4_INSIDE_IPV6 = IPv6Network("2002::/16")


class FetchError(AppError):
    code = "page_unavailable"


@dataclass
class Page:
    url: str  # after redirects
    status: int
    content_type: str
    body: bytes


async def fetch(address: str) -> Page:
    try:
        async with asyncio.timeout(MAX_SECONDS):
            url = httpx2.URL(address)
            for _ in range(MAX_REDIRECTS + 1):
                result = await _fetch_once(url)
                if isinstance(result, Page):
                    return result
                url = result
    except TimeoutError:
        raise FetchError("This page took too long to answer.") from None
    except (httpx2.HTTPError, httpx2.InvalidURL, OSError, UnicodeError):
        raise FetchError("We could not open this page. Check the address.") from None
    raise FetchError("This page redirects too many times.")


async def _fetch_once(url: httpx2.URL) -> Page | httpx2.URL:
    """Return the page, or the address it redirects to."""
    ip = await _public_ip(url)
    # Asking for the IP means there is no second lookup, which could give another answer.
    # The site still sees its own name, and its certificate is checked against that name.
    host = url.raw_host.decode("ascii")
    # No proxy settings from the environment: a proxy would do its own lookup.
    async with httpx2.AsyncClient(timeout=MAX_SECONDS, trust_env=False) as client:
        async with client.stream(
            "GET",
            url.copy_with(host=str(ip)),
            headers={**HEADERS, "Host": host},
            extensions={"sni_hostname": host},
        ) as response:
            if response.has_redirect_location:
                return url.join(response.headers["location"])
            return Page(
                url=str(url),
                status=response.status_code,
                content_type=response.headers.get("content-type", ""),
                body=await _read(response),
            )


async def _public_ip(url: httpx2.URL) -> IPv4Address | IPv6Address:
    # The port is None when it is the normal one for http or https.
    if url.scheme not in ("http", "https") or not url.host or url.port is not None:
        raise FetchError("Enter a normal website address, such as https://example.com.")

    loop = asyncio.get_running_loop()
    host = url.raw_host.decode("ascii")
    found = await loop.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    ips = [ip_address(address[0]) for *_, address in found]
    if not all(is_public(ip) for ip in ips):
        raise FetchError("This address is not a public website.")
    return min(ips, key=lambda ip: ip.version)  # Not every server can use IPv6.


def is_public(ip: IPv4Address | IPv6Address) -> bool:
    if isinstance(ip, IPv6Address) and (ip not in PUBLIC_IPV6 or ip in IPV4_INSIDE_IPV6):
        return False
    return ip.is_global and not ip.is_multicast


async def _read(response: httpx2.Response) -> bytes:
    # Data compressed several times over can grow without limit in a single step.
    if response.headers.get("content-encoding", "gzip").lower() not in ("gzip", "identity"):
        raise FetchError("We could not read this page.")
    body = bytearray()
    async for part in response.aiter_bytes():
        body += part
        if len(body) > MAX_SIZE:
            raise FetchError("This page is too large.")
    return bytes(body)

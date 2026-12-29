import asyncio
import gzip
import re
import socket
from collections.abc import AsyncIterator, Callable
from ipaddress import ip_address
from typing import Any

import httpx2
import pytest
from conftest import Serve

from arkheaven.core import safe_fetch
from arkheaven.core.safe_fetch import FetchError, fetch, is_public

pytestmark = pytest.mark.anyio

SHOP_IP = "93.184.215.14"
SetDns = Callable[..., list[str]]


@pytest.fixture
def dns(monkeypatch: pytest.MonkeyPatch) -> SetDns:
    """Set the answers to DNS lookups. Returns the list of names that are looked up."""

    def start(**answers: list[str]) -> list[str]:
        lookups: list[str] = []

        def getaddrinfo(host: str, port: object, *args: object, **kw: object) -> list[Any]:
            lookups.append(host)
            name = host.split(".")[0]
            if name not in answers and not re.fullmatch(r"[\d.]+", host):
                raise socket.gaierror
            ips = answers.get(name, [host])
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0)) for ip in ips]

        monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
        return lookups

    return start


def ok(request: httpx2.Request) -> httpx2.Response:
    return httpx2.Response(200, html="<h1>Chai</h1>")


@pytest.mark.parametrize(
    "ip",
    [
        "0.0.0.0",
        "10.0.0.5",
        "100.64.0.1",  # shared by internet providers
        "100.100.100.200",  # metadata on Alibaba Cloud
        "127.0.0.1",
        "169.254.169.254",  # metadata on AWS and most other clouds
        "172.17.0.1",  # Docker
        "192.168.1.1",
        "224.0.0.1",
        "240.0.0.1",
        "255.255.255.255",
        "::",
        "::1",
        "::7f00:1",  # the next few are 127.0.0.1 or 169.254.169.254 written as IPv6
        "::ffff:127.0.0.1",
        "::ffff:169.254.169.254",
        "64:ff9b::a9fe:a9fe",
        "2002:7f00:1::",
        "2001:0:7f00:1::",
        "fc00::1",
        "fd00:ec2::254",  # metadata on AWS
        "fe80::1",
        "fe80::1%eth0",
        "fec0::1",
        "ff02::1",
    ],
)
async def test_internal_addresses_are_blocked(dns: SetDns, serve: Serve, ip: str) -> None:
    assert not is_public(ip_address(ip))
    dns(evil=[ip], mixed=[SHOP_IP, ip])
    requests = serve(ok)
    for host in ("evil.test", "mixed.test"):
        with pytest.raises(FetchError, match="not a public website"):
            await fetch(f"http://{host}/")
    assert requests == []


@pytest.mark.parametrize("ip", ["8.8.8.8", SHOP_IP, "2606:4700:4700::1111"])
async def test_public_addresses_are_allowed(ip: str) -> None:
    assert is_public(ip_address(ip))


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/",
        "http://127.0.0.1/",
        "http://2130706433/",
        "http://127.1/",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://user@127.0.0.1/",
    ],
)
async def test_other_ways_to_write_this_computer(serve: Serve, url: str) -> None:
    """These use the real lookup."""
    requests = serve(ok)
    with pytest.raises(FetchError):
        await fetch(url)
    assert requests == []


@pytest.mark.parametrize(
    "url", ["ftp://shop.test/", "file:///etc/passwd", "shop.test", "", "http://shop.test:5432/"]
)
async def test_only_normal_web_addresses(dns: SetDns, serve: Serve, url: str) -> None:
    lookups = dns(shop=[SHOP_IP])
    serve(ok)
    with pytest.raises(FetchError, match="normal website address"):
        await fetch(url)
    assert lookups == []


async def test_connects_to_the_checked_ip(dns: SetDns, serve: Serve) -> None:
    """DNS that changes after the check has no effect, because there is only one lookup."""
    lookups = dns(shop=["2606:4700:4700::1111", SHOP_IP])
    requests = serve(ok)
    page = await fetch("https://shop.test/menu?day=1")

    assert (page.url, page.status, page.body) == (
        "https://shop.test/menu?day=1",
        200,
        b"<h1>Chai</h1>",
    )
    assert page.content_type.startswith("text/html")
    [request] = requests
    assert str(request.url) == f"https://{SHOP_IP}/menu?day=1"
    assert request.headers.get_list("host") == ["shop.test"]
    assert request.extensions["sni_hostname"] == "shop.test"
    assert lookups == ["shop.test"]


async def test_dns_that_changes_between_redirects(
    dns: SetDns, serve: Serve, monkeypatch: pytest.MonkeyPatch
) -> None:
    answers = [SHOP_IP]
    dns(shop=answers)

    def redirect(request: httpx2.Request) -> httpx2.Response:
        answers[:] = ["127.0.0.1"]
        return httpx2.Response(302, headers={"Location": "/next"})

    requests = serve(redirect)
    with pytest.raises(FetchError, match="not a public website"):
        await fetch("http://shop.test/")
    assert len(requests) == 1


@pytest.mark.parametrize(
    "target",
    ["http://169.254.169.254/latest/meta-data/", "//10.0.0.5/", "file:///etc/passwd", "http://["],
)
async def test_redirects_are_checked(dns: SetDns, serve: Serve, target: str) -> None:
    dns(shop=[SHOP_IP])
    requests = serve(lambda request: httpx2.Response(301, headers={"Location": target}))
    with pytest.raises(FetchError):
        await fetch("https://shop.test/")
    assert len(requests) == 1


async def test_redirect_to_another_site(dns: SetDns, serve: Serve) -> None:
    dns(shop=[SHOP_IP], www=["8.8.8.8"])

    def answer(request: httpx2.Request) -> httpx2.Response:
        if request.headers["host"] == "shop.test":
            return httpx2.Response(301, headers={"Location": "https://www.shop.test/home"})
        return ok(request)

    requests = serve(answer)
    assert (await fetch("http://shop.test/")).url == "https://www.shop.test/home"
    assert [request.url.host for request in requests] == [SHOP_IP, "8.8.8.8"]


async def test_redirect_loop(dns: SetDns, serve: Serve) -> None:
    dns(shop=[SHOP_IP])
    requests = serve(lambda request: httpx2.Response(302, headers={"Location": "/"}))
    with pytest.raises(FetchError, match="too many times"):
        await fetch("https://shop.test/")
    assert len(requests) == safe_fetch.MAX_REDIRECTS + 1


async def test_large_pages_are_stopped(dns: SetDns, serve: Serve) -> None:
    dns(shop=[SHOP_IP])
    sent = 0

    async def endless() -> AsyncIterator[bytes]:
        nonlocal sent
        while True:
            sent += 1
            yield b"a" * 1024 * 1024

    serve(lambda request: httpx2.Response(200, content=endless()))
    with pytest.raises(FetchError, match="too large"):
        await fetch("https://shop.test/")
    assert sent == 6


async def test_compressed_pages(dns: SetDns, serve: Serve) -> None:
    dns(shop=[SHOP_IP])

    def compressed(data: bytes, encoding: str) -> None:
        headers = {"Content-Encoding": encoding}
        serve(lambda request: httpx2.Response(200, headers=headers, content=data))

    compressed(gzip.compress(b"Chai"), "gzip")
    assert (await fetch("https://shop.test/")).body == b"Chai"

    compressed(gzip.compress(b"a" * (safe_fetch.MAX_SIZE + 1)), "gzip")
    with pytest.raises(FetchError, match="too large"):
        await fetch("https://shop.test/")

    compressed(gzip.compress(gzip.compress(b"Chai")), "gzip, gzip")
    with pytest.raises(FetchError, match="could not read"):
        await fetch("https://shop.test/")


async def test_slow_pages_are_stopped(
    dns: SetDns, serve: Serve, monkeypatch: pytest.MonkeyPatch
) -> None:
    dns(shop=[SHOP_IP])
    monkeypatch.setattr(safe_fetch, "MAX_SECONDS", 0.2)

    async def drip() -> AsyncIterator[bytes]:
        while True:
            yield b"a"
            await asyncio.sleep(0.05)

    serve(lambda request: httpx2.Response(200, content=drip()))
    with pytest.raises(FetchError, match="too long"):
        await fetch("https://shop.test/")


async def test_unknown_site(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise socket.gaierror

    monkeypatch.setattr(socket, "getaddrinfo", fail)
    with pytest.raises(FetchError, match="could not open"):
        await fetch("https://shop.test/")

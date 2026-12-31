"""Runs the API and worker with a fake AI provider and website, for the browser tests.

Search is real, so Ollama must be running.
"""

import asyncio
import json
import os
from collections.abc import AsyncIterator
from typing import Any

import psycopg
import uvicorn
from alembic import command
from alembic.config import Config
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import SecretStr

# These tests use their own database, so that a worker you have running does not take their jobs.
# Set this before importing the app, which reads it on import.
SERVER = "127.0.0.1:54322"
DATABASE = "arkheaven_browser_test"
os.environ["DATABASE_URL"] = f"postgresql+psycopg://arkheaven_app:local-only@{SERVER}/{DATABASE}"
os.environ["MIGRATION_DATABASE_URL"] = f"postgresql+psycopg://postgres:postgres@{SERVER}/{DATABASE}"

from arkheaven.core.safe_fetch import FetchError, Page  # noqa: E402
from arkheaven.core.settings import settings  # noqa: E402
from arkheaven.jobs import app as jobs  # noqa: E402
from arkheaven.knowledge import crawler  # noqa: E402
from arkheaven.main import app  # noqa: E402
from arkheaven.models import client  # noqa: E402

PORT = 8910
BAD_KEY = "bad-key-for-browser-tests"

# What a hostile web page could trick a model into writing.
ATTACK = """**Bold** <img src=x onerror=window.hacked=1> <script>window.hacked=1</script>
![photo](https://evil.test/photo.png) [press](javascript:window.hacked=1)
[menu](https://cafe.test/menu)"""

provider = FastAPI()


@provider.post("/chat/completions")
async def chat(request: Request) -> Response:
    if request.headers["Authorization"] == f"Bearer {BAD_KEY}":
        return JSONResponse({"error": {"message": "Invalid key"}}, status_code=401)
    body: dict[str, Any] = await request.json()
    if "parking" in body["messages"][-1]["content"]:
        return StreamingResponse(write("Sorry, I do not know about parking. [0]"))
    if "attack" in body["messages"][-1]["content"]:
        return StreamingResponse(write(ATTACK))
    return StreamingResponse(write("Yes, we deliver within 5 km. [1]"))


async def write(text: str) -> AsyncIterator[str]:
    for word in text.split(" "):
        yield event({"choices": [{"delta": {"content": f"{word} "}}]})
        await asyncio.sleep(0.2)
    yield event({"choices": [{"delta": {}, "finish_reason": "stop"}]})
    yield event({"choices": [], "usage": {"prompt_tokens": 1, "completion_tokens": 1}})
    yield "data: [DONE]\n\n"


def event(data: dict[str, Any]) -> str:
    return f"data: {json.dumps(data)}\n\n"


WEBSITE = {
    "https://shop.test": "<title>Asha Cafe</title><p>Open from 9 am to 10 pm, closed on Monday.</p>"
    "<a href='/menu'>Menu</a><a href='/offers'>Offers</a><a href='/book'>Book</a>",
    "https://shop.test/menu": "<title>Menu</title><h2>Tea</h2><p>Masala chai Rs 35</p>",
    "https://shop.test/offers": "<title>Offers</title><p>Free vada pav on Friday</p>",
    "https://shop.test/book": "<title>Book</title><script src='app.js'></script>",
}


async def fetch(address: str) -> Page:
    if not address.startswith("https://shop.test"):
        raise FetchError("We could not open this page. Check the address.")
    status = 200 if address in WEBSITE else 404
    return Page(address, status, "text/html", WEBSITE.get(address, "").encode())


def create_database() -> None:
    url = f"postgresql://postgres:postgres@{SERVER}/postgres"
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(f"drop database if exists {DATABASE} with (force)")
        conn.execute(f"create database {DATABASE}")
    command.upgrade(Config("alembic.ini"), "head")


async def main() -> None:
    crawler.fetch = fetch  # type: ignore[attr-defined]
    client.BASE_URLS.update(dict.fromkeys(client.BASE_URLS, f"http://127.0.0.1:{PORT}/fake"))
    settings.trial_api_key = SecretStr("trial-key-for-browser-tests")
    app.mount("/fake", provider)
    async with jobs.open_async():
        worker = asyncio.create_task(jobs.run_worker_async(install_signal_handlers=False))
        await uvicorn.Server(uvicorn.Config(app, port=PORT)).serve()
        worker.cancel()


create_database()
asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)

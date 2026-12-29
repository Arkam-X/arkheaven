"""Runs the API and worker with a fake AI provider, for the browser tests.

Search is real, so Ollama must be running.
"""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import SecretStr

from arkheaven.core.settings import settings
from arkheaven.jobs import app as jobs
from arkheaven.main import app
from arkheaven.models import client

PORT = 8010
BAD_KEY = "bad-key-for-browser-tests"

provider = FastAPI()


@provider.post("/chat/completions")
async def chat(request: Request) -> Response:
    if request.headers["Authorization"] == f"Bearer {BAD_KEY}":
        return JSONResponse({"error": {"message": "Invalid key"}}, status_code=401)
    body: dict[str, Any] = await request.json()
    if "parking" in body["messages"][-1]["content"]:
        return StreamingResponse(write("Sorry, I do not know about parking. [0]"))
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


async def main() -> None:
    client.BASE_URLS.update(dict.fromkeys(client.BASE_URLS, f"http://127.0.0.1:{PORT}/fake"))
    settings.trial_api_key = SecretStr("trial-key-for-browser-tests")
    app.mount("/fake", provider)
    async with jobs.open_async():
        worker = asyncio.create_task(jobs.run_worker_async(install_signal_handlers=False))
        await uvicorn.Server(uvicorn.Config(app, port=PORT)).serve()
        worker.cancel()


asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)

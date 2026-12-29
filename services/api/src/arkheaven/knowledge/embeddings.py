"""Turns text into vectors for search, using any OpenAI-style embeddings API."""

import logging

import httpx2

from arkheaven.core.errors import AppError
from arkheaven.core.settings import settings

log = logging.getLogger(__name__)

DIMENSIONS = 768
BATCH_SIZE = 8  # small, so that a batch finishes in time even on a computer without a GPU

# Some models expect a short instruction before questions and before passages.
PREFIXES = {
    "embeddinggemma": ("task: search result | query: ", "title: none | text: "),
}


class EmbeddingError(AppError):
    status = 503
    code = "search_unavailable"

    def __init__(self) -> None:
        super().__init__("Search is not available right now. Please try again.")


async def embed_query(text: str) -> list[float]:
    prefix, _ = PREFIXES.get(settings.embeddings_model, ("", ""))
    return (await _embed([prefix + text]))[0]


async def embed_passages(texts: list[str]) -> list[list[float]]:
    _, prefix = PREFIXES.get(settings.embeddings_model, ("", ""))
    vectors = []
    for start in range(0, len(texts), BATCH_SIZE):
        vectors += await _embed([prefix + text for text in texts[start : start + BATCH_SIZE]])
    return vectors


async def _embed(texts: list[str]) -> list[list[float]]:
    body = {"model": settings.embeddings_model, "input": texts, "dimensions": DIMENSIONS}
    key = settings.embeddings_api_key.get_secret_value()
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        async with httpx2.AsyncClient(timeout=60) as client:
            response = await client.post(
                f"{settings.embeddings_url}/embeddings", json=body, headers=headers
            )
        response.raise_for_status()
        items = sorted(response.json()["data"], key=lambda item: item["index"])
        vectors = [item["embedding"] for item in items]
    except httpx2.HTTPStatusError as exc:
        log.error("embeddings API returned %s", exc.response.status_code)
        raise EmbeddingError from exc
    except (httpx2.HTTPError, ValueError, KeyError, TypeError) as exc:
        log.error("embeddings API call failed: %s", type(exc).__name__)
        raise EmbeddingError from exc

    if len(vectors) != len(texts) or any(len(vector) != DIMENSIONS for vector in vectors):
        log.error("embeddings API must return one %s-number vector per text", DIMENSIONS)
        raise EmbeddingError
    return vectors

"""Measure the app's own search on the test questions. Needs the local database and Ollama.

Usage, from services/api: uv run python ../../evals/run.py
"""

import asyncio
import json
import sys
from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID, uuid4

from arkheaven.bots.models import Bot
from arkheaven.core.db import TenantSession, engine, tenant_session
from arkheaven.identity.models import Tenant
from arkheaven.knowledge.chunking import split_text
from arkheaven.knowledge.embeddings import embed_passages, embed_query
from arkheaven.knowledge.models import Chunk, Document
from arkheaven.knowledge.search import find_chunks
from arkheaven.runtime.agent import search_in_context

HERE = Path(__file__).parent

PAGE = "https://example.com/about"  # where the sample text is said to come from

# Lowest acceptable share of questions with a correct chunk in the results.
TARGETS = {
    "hinglish": 0.75,
    "all sections": 0.85,
    "code": 0.90,
    "follow-up": 0.90,
    "new subject": 0.90,
}


def load_questions(name: str) -> list[dict]:
    lines = (HERE / name).read_text(encoding="utf-8").splitlines()
    return [question for line in lines if (question := json.loads(line))["expected"]]


def is_correct(chunk: Chunk, question: dict) -> bool:
    if question["kind"] in ("code", "name"):
        return question["expected"] in chunk.text
    return chunk.heading.endswith(f" > {question['expected']}")


@asynccontextmanager
async def temporary_bot(title: str, content: str) -> AsyncIterator[tuple[TenantSession, UUID]]:
    """A bot that knows this text. Leaves nothing in the database."""
    pieces = split_text(title, content)
    passages = await embed_passages([f"{piece.heading}\n{piece.text}" for piece in pieces])

    tenant_id = uuid4()
    async with tenant_session(tenant_id) as session:
        session.add(Tenant(id=tenant_id, name="Eval"))
        await session.flush()
        bot = Bot(tenant_id=tenant_id, public_id=str(tenant_id), draft_config={})
        session.add(bot)
        await session.flush()
        owner = {"tenant_id": tenant_id, "bot_id": bot.id}
        document = Document(**owner, source_type="page", title=title, content=content, url=PAGE)
        session.add(document)
        await session.flush()
        session.add_all(
            Chunk(**owner, document_id=document.id, **piece._asdict(), embedding=vector)
            for piece, vector in zip(pieces, passages, strict=True)
        )
        await session.flush()
        yield session, bot.id
        await session.rollback()


async def ask(title: str, content: str, questions: list[dict]) -> list[list[bool]]:
    """Say which results were correct for each question."""
    results = []
    async with temporary_bot(title, content) as (session, bot_id):

        async def search(text: str) -> list[Chunk]:
            return await find_chunks(session, bot_id, text, await embed_query(text))

        for question in questions:
            history = []
            if "previous" in question:
                history = [{"role": "user", "content": question["previous"]}]
            chunks = await search_in_context(search, history, question["question"])
            results.append([is_correct(chunk, question) for chunk in chunks])
    return results


async def main() -> bool:
    sections = load_questions("questions.jsonl")
    follow_ups = load_questions("follow_up_questions.jsonl")
    scores: dict[str, list[list[bool]]] = defaultdict(list)
    for path in sorted((HERE / "corpus").glob("*.md")):
        title, content = path.read_text(encoding="utf-8").split("\n", 1)
        questions = [q for q in sections if q["business"] == path.stem]
        results = await ask(title.removeprefix("# "), content, questions)
        for question, result in zip(questions, results, strict=True):
            scores[question["kind"]].append(result)
            scores["all sections"].append(result)

        questions = [q for q in follow_ups if q["business"] == path.stem]
        results = await ask(title.removeprefix("# "), content, questions)
        for question, result in zip(questions, results, strict=True):
            scores[question["kind"]].append(result)

    questions = load_questions("price_list_questions.jsonl")
    price_list = (HERE / "price_list.txt").read_text(encoding="utf-8")
    results = await ask("Price list", price_list, questions)
    for question, result in zip(questions, results, strict=True):
        scores[question["kind"]].append(result)
    await engine.dispose()

    passed = True
    for kind, results in scores.items():
        found = sum(any(result) for result in results)
        first = sum(result[0] for result in results)
        target = TARGETS.get(kind, 0)
        ok = found / len(results) >= target
        passed = passed and ok
        note = f"target {target:.0%} {'met' if ok else 'MISSED'}" if target else ""
        print(f"{kind:13} found {found:2}/{len(results)}  first {first:2}/{len(results)}  {note}")
    return passed


if __name__ == "__main__":
    sys.exit(not asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop))

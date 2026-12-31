from uuid import UUID, uuid4

import httpx2
import pytest
from conftest import Serve

from arkheaven.bots.models import Bot
from arkheaven.core.db import engine, tenant_session
from arkheaven.identity.service import get_or_create_workspace
from arkheaven.knowledge.embeddings import DIMENSIONS
from arkheaven.knowledge.models import Chunk, Document
from arkheaven.knowledge.search import RESULTS, search

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("database")]


def vector(closeness: float) -> list[float]:
    """A vector that matches every question better the higher its closeness, from 0 to 1."""
    return [closeness, 1 - closeness] + [0.0] * (DIMENSIONS - 2)


@pytest.fixture(autouse=True)
def question_vector(serve: Serve) -> None:
    data = [{"index": 0, "embedding": vector(1)}]
    serve(lambda request: httpx2.Response(200, json={"data": data}))


async def add_bot(tenant_id: UUID, texts: dict[str, float]) -> UUID:
    """Add a bot that knows these texts, each with how close it is to the question."""
    async with tenant_session(tenant_id) as session:
        bot = Bot(tenant_id=tenant_id, public_id=uuid4().hex, draft_config={})
        session.add(bot)
        await session.flush()
        owner = {"tenant_id": tenant_id, "bot_id": bot.id}
        document = Document(**owner, source_type="text", title="Shop", content="x")
        session.add(document)
        await session.flush()
        session.add_all(
            Chunk(
                **owner,
                document_id=document.id,
                heading="Shop",
                text=text,
                embedding=vector(closeness),
            )
            for text, closeness in texts.items()
        )
        return bot.id


async def find(tenant_id: UUID, bot_id: UUID, question: str) -> list[str]:
    chunks = await search(tenant_id, bot_id, question)
    await engine.dispose()
    return [chunk.text for chunk in chunks]


async def test_closest_meaning_comes_first() -> None:
    tenant_id = await get_or_create_workspace(uuid4())
    texts = {f"text {n}": n / 10 for n in range(1, 9)}
    bot_id = await add_bot(tenant_id, texts)

    found = await find(tenant_id, bot_id, "parking hai kya")
    assert found == ["text 8", "text 7", "text 6", "text 5", "text 4"]
    assert len(found) == RESULTS


@pytest.mark.parametrize("question", ["KL-4821 price", "kl 4821 ka rate?", "(4821) कितने का है"])
async def test_code_is_found_even_when_its_meaning_is_far(question: str) -> None:
    tenant_id = await get_or_create_workspace(uuid4())
    others = {f"Hinge KL-{n} Rs 45": 0.9 for n in range(1000, 1030)}
    bot_id = await add_bot(tenant_id, {**others, "Latch KL-4821 Rs 90": 0.1})
    assert "Latch KL-4821 Rs 90" in await find(tenant_id, bot_id, question)


@pytest.mark.parametrize("question", ["", "?!", "' | & ! 5:* \\", "७ बजे", "a_1 <-> 2"])
async def test_odd_questions_do_not_fail(question: str) -> None:
    tenant_id = await get_or_create_workspace(uuid4())
    bot_id = await add_bot(tenant_id, {"Open till 9": 0.5})
    assert await find(tenant_id, bot_id, question) == ["Open till 9"]


async def test_only_this_bots_knowledge_is_searched() -> None:
    cafe, salon = [await get_or_create_workspace(uuid4()) for _ in range(2)]
    cafe_bot = await add_bot(cafe, {"Cafe code 77": 0.9})
    second_cafe_bot = await add_bot(cafe, {"Second code 77": 0.9})
    await add_bot(salon, {"Salon code 77": 0.9})

    assert await find(cafe, cafe_bot, "code 77") == ["Cafe code 77"]
    assert await find(cafe, second_cafe_bot, "code 77") == ["Second code 77"]
    assert await find(salon, cafe_bot, "code 77") == []


async def test_chunks_know_the_address_of_their_page() -> None:
    tenant_id = await get_or_create_workspace(uuid4())
    bot_id = await add_bot(tenant_id, {"typed": 0.5})
    async with tenant_session(tenant_id) as session:
        owner = {"tenant_id": tenant_id, "bot_id": bot_id}
        url = "https://shop.test/jobs"
        page = Document(**owner, source_type="page", url=url, title="Jobs", content="x")
        session.add(page)
        await session.flush()
        session.add(
            Chunk(**owner, document_id=page.id, heading="Jobs", text="page", embedding=vector(1))
        )
    chunks = await search(tenant_id, bot_id, "jobs")
    await engine.dispose()
    assert [(chunk.text, chunk.url) for chunk in chunks] == [("page", url), ("typed", None)]

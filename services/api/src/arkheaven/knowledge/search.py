"""Finds the pieces of a bot's knowledge that best match a question."""

import re
from collections import defaultdict
from uuid import UUID

from sqlalchemy import func, select

from arkheaven.core.db import TenantSession, tenant_session
from arkheaven.knowledge.embeddings import embed_query
from arkheaven.knowledge.models import Chunk

RESULTS = 5
CANDIDATES = 20


async def search(tenant_id: UUID, bot_id: UUID, question: str) -> list[Chunk]:
    vector = await embed_query(question)
    async with tenant_session(tenant_id) as session:
        return await find_chunks(session, bot_id, question, vector)


async def find_chunks(
    session: TenantSession, bot_id: UUID, question: str, vector: list[float]
) -> list[Chunk]:
    chunks = select(Chunk).where(Chunk.bot_id == bot_id).limit(CANDIDATES)
    by_meaning = await session.scalars(chunks.order_by(Chunk.embedding.cosine_distance(vector)))
    rankings = [by_meaning.all()]

    # Vectors are poor at codes, sizes and part numbers, so match those exactly. Matching
    # ordinary words too made results worse: see docs/adr/0002-search.md.
    if codes := re.findall(r"\w*\d\w*", question):
        query = func.to_tsquery("simple", " | ".join(codes))
        by_code = await session.scalars(
            chunks.where(Chunk.search.op("@@")(query)).order_by(
                func.ts_rank(Chunk.search, query).desc(), Chunk.id
            )
        )
        rankings.append(by_code.all())

    # Reciprocal rank fusion: a chunk scores more the higher it is in each list.
    scores: dict[Chunk, float] = defaultdict(float)
    for ranking in rankings:
        for position, chunk in enumerate(ranking, start=1):
            scores[chunk] += 1 / (60 + position)
    return sorted(scores, key=lambda chunk: scores[chunk], reverse=True)[:RESULTS]

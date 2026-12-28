"""Check a real model's answers, using a key that is not saved anywhere.

It asks every question the bot cannot answer and a sample of those it can.

Usage, from services/api: uv run python ../../evals/answers.py gemini
To test a model we do not offer yet: ... answers.py openrouter MODEL_ID
"""

import asyncio
import json
import sys
from getpass import getpass
from pathlib import Path

from arkheaven.bots.settings import BotSettings
from arkheaven.core.db import engine
from arkheaven.core.errors import AppError
from arkheaven.knowledge.embeddings import embed_query
from arkheaven.knowledge.models import Chunk
from arkheaven.knowledge.search import find_chunks
from arkheaven.models.catalogue import Model, models_for
from arkheaven.models.client import BASE_URLS
from arkheaven.runtime.agent import run_agent
from arkheaven.runtime.events import ContactForm, Done, Sources, Token

from run import temporary_bot

HERE = Path(__file__).parent
PAUSE = 4  # seconds between questions, for free tiers that allow few requests a minute


async def main(model: Model, key: str) -> None:
    lines = (HERE / "questions.jsonl").read_text(encoding="utf-8").splitlines()
    questions = [json.loads(line) for line in lines]
    chosen = [q for q in questions if not q["expected"]]
    chosen += [q for q in questions if q["expected"]][::5]
    declined = answered = cited = failed = tokens = 0

    for path in sorted((HERE / "corpus").glob("*.md")):
        title, content = path.read_text(encoding="utf-8").split("\n", 1)
        async with temporary_bot(title.removeprefix("# "), content) as (session, bot_id):

            async def search(text: str) -> list[Chunk]:
                return await find_chunks(session, bot_id, text, await embed_query(text))

            for q in (q for q in chosen if q["business"] == path.stem):
                reply, headings, form = "", [], False
                try:
                    async for event in run_agent(
                        BotSettings(), model, key, [], q["question"], search
                    ):
                        match event:
                            case Token(text):
                                reply += text
                            case Sources(chunks):
                                headings = [chunk.heading.split(" > ")[-1] for chunk in chunks]
                            case ContactForm():
                                form = True
                            case Done(used_in, used_out):
                                tokens += used_in + used_out
                except AppError as error:
                    failed += 1
                    print(f"\nFAILED: {error.message}")
                    continue
                if q["expected"]:
                    answered += not form
                    cited += q["expected"] in headings
                else:
                    declined += form
                print(f"\nQ: {q['question']}\nA: {reply}")
                print(f"   sources: {headings}  form: {form}  expected: {q['expected']}")
                await asyncio.sleep(PAUSE)
    await engine.dispose()

    unanswerable = sum(not q["expected"] for q in chosen)
    answerable = len(chosen) - unanswerable
    print(f"\n{model.id}")
    print(f"  cannot answer: offered the form {declined}/{unanswerable} (target 90%)")
    print(f"  can answer: replied without the form {answered}/{answerable}")
    print(f"  can answer: cited the right source {cited}/{answerable}")
    print(f"  failed: {failed}, tokens used: {tokens}")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3) or sys.argv[1] not in BASE_URLS:
        sys.exit(f"Choose a provider: {', '.join(BASE_URLS)}")
    sys.stdout.reconfigure(encoding="utf-8")
    provider = sys.argv[1]
    model = models_for({provider})[0]
    if len(sys.argv) == 3:
        model = Model(provider, sys.argv[2], sys.argv[2], 0, 0, 0, "low")
    key = getpass(f"{provider} key (hidden as you type): ").strip()
    asyncio.run(main(model, key), loop_factory=asyncio.SelectorEventLoop)

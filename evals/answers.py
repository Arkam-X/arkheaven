"""Check a real model's answers, using a key that is not saved anywhere.

It asks every question the bot cannot answer, a sample of those it can and of follow-up
questions, and some from visitors who want to do something. It saves the output in evals/.cache/answers.txt.

Usage, from services/api: uv run python ../../evals/answers.py gemini
To test a model we do not offer yet: ... answers.py openrouter MODEL_ID
"""

import asyncio
import json
import re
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

from run import PAGE, load_questions, temporary_bot

HERE = Path(__file__).parent
OUTPUT = HERE / ".cache" / "answers.txt"
PAUSE = 4  # seconds between questions, for free tiers that allow few requests a minute


def is_hindi(text: str) -> bool:
    return bool(re.search(r"[\u0900-\u097F]", text))


def show(line: str) -> None:
    print(line)
    with OUTPUT.open("a", encoding="utf-8") as file:
        file.write(line + "\n")


async def main(model: Model, key: str) -> None:
    lines = (HERE / "questions.jsonl").read_text(encoding="utf-8").splitlines()
    questions = [json.loads(line) for line in lines]
    chosen = [q for q in questions if not q["expected"]]
    chosen += [q for q in questions if q["expected"]][::5]
    follow_ups = [
        q for q in load_questions("follow_up_questions.jsonl") if q["kind"] == "follow-up"
    ]
    chosen += follow_ups[::2]
    lines = (HERE / "contact_questions.jsonl").read_text(encoding="utf-8").splitlines()
    wants_contact = [json.loads(line) for line in lines]
    chosen += wants_contact
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text("", encoding="utf-8")
    offered = declined = answered = cited = failed = tokens = right_script = bad_links = with_link = 0

    for path in sorted((HERE / "corpus").glob("*.md")):
        title, content = path.read_text(encoding="utf-8").split("\n", 1)
        async with temporary_bot(title.removeprefix("# "), content) as (session, bot_id):

            async def search(text: str) -> list[Chunk]:
                return await find_chunks(session, bot_id, text, await embed_query(text))

            for q in (q for q in chosen if q["business"] == path.stem):
                reply, headings, form = "", [], False
                history = []
                if "previous" in q:
                    # Small models tend to repeat an earlier "Sorry", even when they now know.
                    history = [
                        {"role": "user", "content": q["question"]},
                        {"role": "assistant", "content": "Sorry, I don't have details about that."},
                        {"role": "user", "content": q["previous"]},
                        {"role": "assistant", "content": "Yes."},
                    ]
                try:
                    async for event in run_agent(
                        BotSettings(), model, key, history, q["question"], search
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
                    show(f"\nQ: {q['question']}\nFAILED: {error.message}")
                    await asyncio.sleep(PAUSE)
                    continue
                right_script += is_hindi(reply) == is_hindi(q["question"])
                links = re.findall(r"(?:https?://|www\.)[^\s)\]>]+", reply)
                with_link += bool(links)
                bad_links += any(link.rstrip(".,") != PAGE for link in links)
                if q in wants_contact:
                    offered += form
                elif q["expected"]:
                    answered += not form
                    cited += q["expected"] in headings
                else:
                    declined += form
                before = f"{q['previous']} -> " if "previous" in q else ""
                show(f"\nQ: {before}{q['question']}\nA: {reply}")
                show(f"   sources: {headings}  form: {form}  expected: {q['expected']}")
                await asyncio.sleep(PAUSE)
    await engine.dispose()

    others = [q for q in chosen if q not in wants_contact]
    unanswerable = sum(not q["expected"] for q in others)
    answerable = len(others) - unanswerable
    show(f"\n{model.id}")
    show(f"  cannot answer: offered the form {declined}/{unanswerable} (target 90%)")
    show(f"  wants to do something: offered the form {offered}/{len(wants_contact)} (target 90%)")
    show(f"  can answer: replied without the form {answered}/{answerable}")
    show(f"  can answer: cited the right source {cited}/{answerable}")
    show(f"  replied in the script of the question {right_script}/{len(chosen)}")
    show(f"  added a link {with_link}/{len(chosen)} (few need one)")
    show(f"  made up a link {bad_links}/{len(chosen)} (target 0)")
    show(f"  failed: {failed}, tokens used: {tokens}")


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

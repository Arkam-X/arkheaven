import asyncio
import json
from collections.abc import AsyncGenerator
from typing import Any
from uuid import uuid4

import pytest

from arkheaven.bots.settings import BotSettings
from arkheaven.knowledge.models import Chunk
from arkheaven.models.catalogue import CATALOGUE
from arkheaven.models.client import Finished, ModelError, TextDelta, ToolCall
from arkheaven.runtime import agent
from arkheaven.runtime.agent import MAX_MODEL_CALLS, CitationFilter, run_agent
from arkheaven.runtime.events import ContactForm, Done, Event, Sources, Token
from arkheaven.runtime.prompt import build_prompt, describe_chunks

pytestmark = pytest.mark.anyio

CHAI = Chunk(id=uuid4(), heading="Menu > Chai", text="Masala chai Rs 35")
PARKING = Chunk(id=uuid4(), heading="Parking", text="Free for two-wheelers")


class FakeModel:
    """Plays back scripted replies, and records what the model was sent."""

    def __init__(self, *replies: list[str | ToolCall]) -> None:
        self.replies = list(replies)
        self.messages: list[list[dict[str, Any]]] = []
        self.could_use_tools: list[bool] = []
        self.closed = 0

    async def generate(
        self, model: Any, key: str, messages: Any, tools: Any, limit: int, can_use_tools: bool
    ) -> AsyncGenerator[TextDelta | Finished]:
        self.messages.append(list(messages))
        self.could_use_tools.append(can_use_tools)
        # The last scripted reply repeats for as long as it is asked.
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        try:
            for part in reply:
                if isinstance(part, str):
                    yield TextDelta(part)
            calls = [part for part in reply if isinstance(part, ToolCall)]
            yield Finished(calls, input_tokens=100, output_tokens=10)
        finally:
            self.closed += 1


def search_call(query: str = "parking") -> ToolCall:
    return ToolCall("call-1", "search_knowledge", json.dumps({"query": query}))


async def run(
    monkeypatch: pytest.MonkeyPatch, model: FakeModel, **options: Any
) -> tuple[str, list[Event], list[str]]:
    """Return the reply, the events after it, and what was searched for."""
    monkeypatch.setattr(agent, "generate", model.generate)
    searches: list[str] = []

    async def search(query: str) -> list[Chunk]:
        searches.append(query)
        return [CHAI] if query == "chai price?" else [CHAI, PARKING]

    settings = options.get("settings", BotSettings())
    history = options.get("history", [])
    events = [
        event
        async for event in run_agent(settings, CATALOGUE[0], "key", history, "chai price?", search)
    ]
    reply = "".join(event.text for event in events if isinstance(event, Token))
    return reply, [event for event in events if not isinstance(event, Token)], searches


async def test_answer_with_its_source(monkeypatch: pytest.MonkeyPatch) -> None:
    model = FakeModel(["Masala chai ₹35 ", "ki hai [", "1]."])
    reply, rest, searches = await run(monkeypatch, model)

    assert reply == "Masala chai ₹35 ki hai."
    assert rest == [Sources([CHAI]), Done(100, 10)]
    assert searches == ["chai price?"]
    system, question = model.messages[0]
    assert "[1] Menu > Chai\nMasala chai Rs 35" in system["content"]
    assert question == {"role": "user", "content": "chai price?"}


async def test_model_can_search_again(monkeypatch: pytest.MonkeyPatch) -> None:
    model = FakeModel([search_call()], ["Parking is free [2]"])
    reply, rest, searches = await run(monkeypatch, model)

    assert reply == "Parking is free"
    assert rest == [Sources([PARKING]), Done(200, 20)]
    assert searches == ["chai price?", "parking"]
    call, result = model.messages[1][-2:]
    assert call["tool_calls"][0]["id"] == result["tool_call_id"] == "call-1"
    # The chunk found by both searches keeps its number.
    assert "[1] Menu > Chai" in result["content"]
    assert "[2] Parking" in result["content"]


async def test_follow_up_is_also_searched_with_the_question_before_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    history = [
        {"role": "user", "content": "are you open?"},
        {"role": "assistant", "content": "Yes"},
        {"role": "user", "content": "is there parking?"},
        {"role": "assistant", "content": "Yes, it is free"},
    ]
    model = FakeModel(["Free [2]"])
    _, rest, searches = await run(monkeypatch, model, history=history)

    assert searches == ["chai price?", "is there parking?\nchai price?"]
    assert rest == [Sources([PARKING]), Done(100, 10)]
    # Found by both searches, but shown once.
    assert model.messages[0][0]["content"].count("Menu > Chai") == 1


async def test_model_is_shown_the_address_of_a_page() -> None:
    page = Chunk(id=uuid4(), heading="Careers", text="Join us", url="https://cafe.test/careers")
    assert describe_chunks({1: page, 2: CHAI}) == (
        "[1] Careers\nPage: https://cafe.test/careers\nJoin us\n\n"
        "[2] Menu > Chai\nMasala chai Rs 35"
    )


async def test_unsupported_question_leads_to_the_contact_form(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = FakeModel(["Sorry, I do not know. ", "[", "0]"])
    reply, rest, _ = await run(monkeypatch, model)

    assert reply == "Sorry, I do not know."
    assert rest == [ContactForm(), Done(100, 10)]


async def test_model_that_keeps_calling_tools_is_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    model = FakeModel(["Let me look.", search_call()])
    reply, rest, searches = await run(monkeypatch, model)

    assert len(model.messages) == MAX_MODEL_CALLS == 4
    assert model.could_use_tools == [True, True, True, False]
    assert len(searches) == MAX_MODEL_CALLS
    assert reply == "\n\n".join(["Let me look."] * 4)
    assert rest == [Done(400, 40)]


async def test_no_reply_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ModelError):
        await run(monkeypatch, FakeModel([search_call()]))


@pytest.mark.parametrize(
    "call",
    [
        ToolCall("x", "delete_everything", '{"query": "parking"}'),
        ToolCall("x", "search_knowledge", "not json"),
        ToolCall("x", "search_knowledge", '{"query": 5}'),
        ToolCall("x", "search_knowledge", "[]"),
        ToolCall("x", "search_knowledge", '{"query": " "}'),
    ],
)
async def test_bad_tool_calls_do_nothing(monkeypatch: pytest.MonkeyPatch, call: ToolCall) -> None:
    reply, _, searches = await run(monkeypatch, FakeModel([call], ["Hello"]))
    assert reply == "Hello"
    assert len(searches) == 1


async def test_time_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    class SlowModel(FakeModel):
        async def generate(self, *args: Any) -> AsyncGenerator[TextDelta | Finished]:
            try:
                yield TextDelta("We are")
                await asyncio.sleep(30)
            finally:
                self.closed += 1

    monkeypatch.setattr(agent, "MAX_SECONDS", 0.05)
    model = SlowModel([])
    with pytest.raises(ModelError):
        await run(monkeypatch, model)
    assert model.closed == 1


async def test_model_call_is_closed_when_the_visitor_leaves(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = FakeModel(["We ", "are ", "open"])
    monkeypatch.setattr(agent, "generate", model.generate)

    async def search(query: str) -> list[Chunk]:
        return []

    events = run_agent(BotSettings(), CATALOGUE[0], "key", [], "hi", search)
    assert await anext(events) == Token("We")
    await events.aclose()
    assert model.closed == 1


async def test_prompt_follows_the_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    model = FakeModel(["Hello"])
    settings = BotSettings(
        name="Chai {Bot}", tone="short", languages=["hindi"], instructions="Mention {offers}."
    )
    history = [{"role": "user", "content": f"message {n}"} for n in range(15)]
    await run(monkeypatch, model, settings=settings, history=history)

    system, *earlier, _ = model.messages[0]
    for text in ("Chai {Bot}", "as brief as possible", "Hindi", "Mention {offers}."):
        assert text in system["content"]
    assert [message["content"] for message in earlier] == [f"message {n}" for n in range(5, 15)]


@pytest.mark.parametrize(
    ("question", "languages", "asks_for_hindi"),
    [
        ("नाश्ते में क्या है?", ["english", "hindi"], True),
        ("नाश्ते में क्या है?", ["english"], False),
        ("nashte me kya hai?", ["english", "hindi"], False),
    ],
)
async def test_hindi_is_answered_in_devanagari(
    question: str, languages: list[Any], asks_for_hindi: bool
) -> None:
    prompt = build_prompt(BotSettings(languages=languages), "Nothing was found.", question)
    assert ("Devanagari" in prompt.splitlines()[-1]) == asks_for_hindi


@pytest.mark.parametrize(
    ("parts", "text", "numbers"),
    [
        (["Rs 35 [1][3], free [2, 1]."], "Rs 35, free.", [1, 3, 2]),
        (list("Rs 35 [12]. Ok"), "Rs 35. Ok", [12]),
        (["Call [", "now]"], "Call [now]", []),
        (["Open [1"], "Open [1", []),
        (["a ", " b\n", "\nc "], "a  b\n\nc", []),
    ],
)
async def test_citations_are_removed(parts: list[str], text: str, numbers: list[int]) -> None:
    citations = CitationFilter()
    assert "".join(map(citations.feed, parts)) + citations.flush() == text
    assert citations.numbers == numbers

"""The loop that answers one visitor message."""

import asyncio
import json
import re
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import aclosing
from typing import Any

from arkheaven.bots.settings import BotSettings
from arkheaven.knowledge.models import Chunk
from arkheaven.knowledge.search import combine
from arkheaven.models.catalogue import Model
from arkheaven.models.client import Finished, ModelError, ToolCall, generate
from arkheaven.runtime.events import ContactForm, Done, Event, Sources, Token
from arkheaven.runtime.prompt import build_prompt, describe_chunks
from arkheaven.runtime.tools import SEARCH, TOOLS

MAX_MODEL_CALLS = 4
MAX_SECONDS = 60
MAX_OUTPUT_TOKENS = 1000
HISTORY_LENGTH = 10

# The model cites this number to show the contact form. Asking it to call a tool instead was
# unreliable: Gemini did so for only 2 of 12 such questions.
CONTACT = 0

# Already limited to one bot by the caller, so the model cannot search anyone else's knowledge.
Search = Callable[[str], Awaitable[list[Chunk]]]


async def run_agent(
    settings: BotSettings,
    model: Model,
    key: str,
    history: list[dict[str, str]],
    question: str,
    search: Search,
) -> AsyncGenerator[Event]:
    """Yield the reply as it is written, ending with Done. Raises AppError if it fails."""
    deadline = asyncio.get_running_loop().time() + MAX_SECONDS
    async with aclosing(_run(settings, model, key, history, question, search)) as events:
        while True:
            try:
                async with asyncio.timeout_at(deadline):
                    event = await anext(events, None)
            except TimeoutError:
                raise ModelError("unavailable") from None
            if event is None:
                return
            yield event


async def _run(
    settings: BotSettings,
    model: Model,
    key: str,
    history: list[dict[str, str]],
    question: str,
    search: Search,
) -> AsyncGenerator[Event]:
    sources = SourceList()
    # Searching first saves a model call for most questions.
    information = sources.add(await search_in_context(search, history, question))
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": build_prompt(settings, information, question)},
        *history[-HISTORY_LENGTH:],
        {"role": "user", "content": question},
    ]
    citations = CitationFilter()
    done = Done(0, 0)
    replied = False

    for call_number in range(1, MAX_MODEL_CALLS + 1):
        text = ""
        finished = Finished()
        # The last call has to be a reply.
        can_use_tools = call_number < MAX_MODEL_CALLS
        reply = generate(model, key, messages, TOOLS, MAX_OUTPUT_TOKENS, can_use_tools)
        async with aclosing(reply):
            async for part in reply:
                if isinstance(part, Finished):
                    finished = part
                    continue
                if not text and replied:
                    yield Token("\n\n")
                text += part.text
                if visible := citations.feed(part.text):
                    yield Token(visible)
        if rest := citations.flush():
            yield Token(rest)
        replied = replied or bool(text.strip())
        done.input_tokens += finished.input_tokens
        done.output_tokens += finished.output_tokens

        calls = finished.tool_calls if can_use_tools else []
        if not calls:
            break
        messages.append(
            {
                "role": "assistant",
                "content": text or None,
                "tool_calls": [call.as_message() for call in calls],
            }
        )
        for call in calls:
            result = await _run_tool(call, search, sources)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": result})

    if not replied:
        raise ModelError("unavailable")
    if cited := sources.get(citations.numbers):
        yield Sources(cited)
    if CONTACT in citations.numbers:
        yield ContactForm()
    yield done


async def search_in_context(
    search: Search, history: list[dict[str, str]], question: str
) -> list[Chunk]:
    """Search for the question, and also together with the one before it.

    A follow-up such as "how much?" finds nothing useful alone. Searching only for the two
    together would miss when the visitor changes the subject. See docs/adr/0002-search.md.
    """
    found = await search(question)
    previous = [message["content"] for message in history if message["role"] == "user"]
    if not previous:
        return found
    return combine([found, await search(f"{previous[-1]}\n{question}")])


async def _run_tool(call: ToolCall, search: Search, sources: "SourceList") -> str:
    if call.name != SEARCH:
        return "There is no such tool."
    try:
        query = json.loads(call.arguments)["query"]
    except (ValueError, KeyError, TypeError):
        query = None
    if not isinstance(query, str) or not query.strip():
        return "Send a query to search for."
    return sources.add(await search(query))


class SourceList:
    """Numbers the chunks shown to the model, so that it can cite them."""

    def __init__(self) -> None:
        self.chunks: list[Chunk] = []

    def add(self, chunks: list[Chunk]) -> str:
        """Remember these chunks and describe them to the model."""
        numbered = {}
        for chunk in chunks:
            known = [n for n, other in enumerate(self.chunks, 1) if other.id == chunk.id]
            if not known:
                self.chunks.append(chunk)
            numbered[known[0] if known else len(self.chunks)] = chunk
        return describe_chunks(numbered)

    def get(self, numbers: list[int]) -> list[Chunk]:
        return [self.chunks[n - 1] for n in numbers if 0 < n <= len(self.chunks)]


class CitationFilter:
    """Removes citations such as [2] from streamed text and remembers their numbers."""

    def __init__(self) -> None:
        self.numbers: list[int] = []
        self.held = ""

    def feed(self, text: str) -> str:
        text = re.sub(r"\s?\[(\d+(?:,\s*\d+)*)\]", self._remember, self.held + text)
        # Hold back an unfinished citation until the rest of it arrives.
        unfinished = re.search(r"\s?\[[\d,\s]*$|\s$", text)
        cut = unfinished.start() if unfinished else len(text)
        self.held = text[cut:]
        return text[:cut]

    def flush(self) -> str:
        rest, self.held = self.held.rstrip(), ""
        return rest

    def _remember(self, match: re.Match[str]) -> str:
        for number in re.findall(r"\d+", match[1]):
            if int(number) not in self.numbers:
                self.numbers.append(int(number))
        return ""

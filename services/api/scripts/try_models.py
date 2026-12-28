"""Check a provider's models with real calls, using a key that is not saved anywhere.

Usage: uv run python scripts/try_models.py gemini
       uv run python scripts/try_models.py openrouter google/gemma-4-31b-it:free

Without model IDs it tries every model we offer for that provider.
"""

import asyncio
import sys
from getpass import getpass
from typing import Any

from arkheaven.models.catalogue import Model, models_for
from arkheaven.models.client import BASE_URLS, Finished, ModelError, TextDelta, generate

TOOL = {
    "type": "function",
    "function": {
        "name": "search_knowledge",
        "description": "Search the cafe's menu and information.",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
}


async def ask(
    model: Model, key: str, messages: list[dict[str, Any]], limit: int = 1000
) -> tuple[str, Finished]:
    text = ""
    finished = Finished()
    async for event in generate(model, key, messages, [TOOL], limit):
        if isinstance(event, TextDelta):
            text += event.text
        else:
            finished = event
    return text, finished


async def try_model(model: Model, key: str) -> None:
    print(f"\n{model.name} ({model.id})")
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": "You work for a cafe. Always search before answering."},
        {"role": "user", "content": "masala chai kitne ki hai?"},
    ]
    text, finished = await ask(model, key, messages)
    print("  tool calls:", [(call.name, call.arguments) for call in finished.tool_calls] or "NONE")
    print("  tokens:", finished.input_tokens, "in,", finished.output_tokens, "out")
    if not finished.tool_calls:
        print("  replied without searching:", text)
        return

    calls = []
    for call in finished.tool_calls:
        function = {"name": call.name, "arguments": call.arguments}
        item: dict[str, Any] = {"id": call.id, "type": "function", "function": function}
        if call.extra_content:
            item["extra_content"] = call.extra_content
        calls.append(item)
    messages.append({"role": "assistant", "content": text or None, "tool_calls": calls})
    for call in finished.tool_calls:
        result = "Masala chai costs Rs 35."
        messages.append({"role": "tool", "tool_call_id": call.id, "content": result})
    text, finished = await ask(model, key, messages)
    print("  answer:", text or "NONE", "(cut off)" if finished.truncated else "")
    print("  tokens:", finished.input_tokens, "in,", finished.output_tokens, "out")


async def try_limit(model: Model, key: str) -> None:
    messages = [{"role": "user", "content": "Write 300 words about tea. Do not search."}]
    _, finished = await ask(model, key, messages, limit=30)
    respected = finished.truncated and finished.output_tokens <= 40
    print("  reply limit:", "respected" if respected else "NOT RESPECTED", end=" ")
    print(f"({finished.output_tokens} tokens for a limit of 30)")


async def main(provider: str, model_ids: list[str]) -> None:
    key = getpass(f"{provider} key (hidden as you type): ").strip()
    models = [Model(provider, id, id, 0, 0, 0, "low") for id in model_ids]
    for model in models or models_for({provider}):
        try:
            await try_model(model, key)
            await try_limit(model, key)
        except ModelError as error:
            print("  FAILED:", error.message)


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in BASE_URLS:
        sys.exit(f"Choose a provider: {', '.join(BASE_URLS)}")
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    asyncio.run(main(sys.argv[1], sys.argv[2:]))

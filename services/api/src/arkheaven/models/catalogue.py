"""The models owners can choose. Add one only after testing it with real calls.

Prices are US dollars per million tokens, checked on 2026-12-28.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Model:
    provider: str
    id: str
    name: str
    context_window: int
    input_price: float
    output_price: float
    reasoning_effort: str


# The first model listed for each provider is also used to test new keys, so keep it cheap.
CATALOGUE = [
    # OpenAI allows tools in this API only when reasoning is off.
    Model("openai", "gpt-6-luna", "GPT-6 Luna", 1_050_000, 0.10, 0.50, "none"),
    Model(
        "gemini",
        "gemini-3.5-flash-lite",
        "Gemini 3.5 Flash-Lite",
        1_048_576,
        0.30,
        2.50,
        "minimal",
    ),
    Model("gemini", "gemini-3.8-flash", "Gemini 3.8 Flash", 1_048_576, 1.50, 7.50, "low"),
    Model(
        "openrouter",
        "google/gemini-3.5-flash-lite",
        "Gemini 3.5 Flash-Lite",
        1_048_576,
        0.30,
        2.50,
        "minimal",
    ),
    Model(
        "openrouter",
        "anthropic/claude-haiku-5.5",
        "Claude Haiku 5.5",
        1_000_000,
        0.10,
        0.50,
        "low",
    ),
]


def models_for(providers: set[str]) -> list[Model]:
    return [model for model in CATALOGUE if model.provider in providers]

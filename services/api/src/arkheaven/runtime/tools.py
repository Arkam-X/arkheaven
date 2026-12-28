"""The only thing a model can do besides reply. It changes nothing outside the chat."""

from typing import Any

SEARCH = "search_knowledge"

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": SEARCH,
            "description": "Search the business's information for something not shown to you yet.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "What to look for, in a few words"}
                },
                "required": ["query"],
            },
        },
    },
]

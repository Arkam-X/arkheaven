"""The only things a model can do besides reply. Neither changes anything outside the chat."""

from typing import Any

SEARCH = "search_knowledge"
CONTACT = "offer_contact_form"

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
    {
        "type": "function",
        "function": {
            "name": CONTACT,
            "description": (
                "Show the visitor a form to leave their contact details. Use it when the "
                "information does not answer their question, or they ask to talk to a person."
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
]

"""What a bot produces while it replies, in the order the visitor sees it."""

from dataclasses import dataclass

from arkheaven.knowledge.models import Chunk


@dataclass
class Token:
    text: str


@dataclass
class Sources:
    chunks: list[Chunk]


@dataclass
class ContactForm:
    """Show the contact form."""


@dataclass
class Done:
    input_tokens: int
    output_tokens: int


Event = Token | Sources | ContactForm | Done

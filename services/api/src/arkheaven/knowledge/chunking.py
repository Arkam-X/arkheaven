import re
import textwrap
from typing import NamedTuple

# Small enough for the embedding model even in Hindi, which uses more tokens per letter.
MAX_LENGTH = 1500


class Piece(NamedTuple):
    heading: str
    text: str


def split_text(title: str, content: str) -> list[Piece]:
    """Split at Markdown headings, then split any section that is still too long."""
    sections: list[tuple[str, list[str]]] = [(title, [])]
    for line in content.splitlines():
        if match := re.match(r"#{1,6}\s+(.+)", line):
            sections.append((f"{title} > {match[1].strip()}", []))
        else:
            sections[-1][1].append(line)

    pieces = [Piece(heading, part) for heading, lines in sections for part in _pack(lines)]
    # Text made only of headings still says something, so keep it.
    return pieces or [Piece(title, content.strip())]


def _pack(lines: list[str]) -> list[str]:
    """Join lines into parts of at most MAX_LENGTH characters."""
    parts = [""]
    for line in lines:
        # Only a line that is too long by itself is cut, between words where possible.
        for piece in textwrap.wrap(line, MAX_LENGTH) or [""]:
            if len(parts[-1]) + len(piece) + 1 > MAX_LENGTH:
                parts.append("")
            parts[-1] += piece + "\n"
    return [part.strip() for part in parts if part.strip()]

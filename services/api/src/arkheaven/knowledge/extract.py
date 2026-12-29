"""Reads the text and links of a web page."""

import re
from dataclasses import dataclass

import lxml.etree  # type: ignore[import-untyped]
import lxml.html  # type: ignore[import-untyped]

HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
# Every other tag starts a new line.
INLINE = set("a abbr b code em font i label mark s small span strong sub sup td th time u".split())
SKIPPED = set("head iframe nav noscript script select style svg textarea".split())


@dataclass
class PageText:
    title: str
    lines: list[str]
    links: list[str]
    has_scripts: bool


def read_page(html: bytes) -> PageText:
    parser = lxml.html.HTMLParser(encoding=_encoding(html), remove_comments=True, remove_pis=True)
    try:
        root = lxml.html.document_fromstring(html, parser=parser)
    except lxml.etree.ParserError:  # an empty page
        return PageText("", [], [], False)
    return PageText(
        title=" ".join((root.findtext(".//title") or "").split()),
        lines=_read_lines(root),
        links=[str(link) for link in root.xpath("//a/@href")],
        has_scripts=root.find(".//script") is not None,
    )


def _encoding(html: bytes) -> str | None:
    try:
        html.decode()
        return "utf-8"
    except UnicodeDecodeError:
        return None  # The parser then uses what the page says.


def _read_lines(root: lxml.html.HtmlElement) -> list[str]:
    parts: list[str] = []

    def add(text: str | None) -> None:
        parts.append(re.sub(r"\s+", " ", text or ""))

    walker = lxml.etree.iterwalk(root, events=("start", "end"))
    for event, element in walker:
        if event == "end":
            if element.tag in ("td", "th"):
                parts.append(" | ")
            elif element.tag == "span":
                parts.append(" ")  # Often a separate label, such as a price next to a dish.
            elif element.tag not in INLINE:
                parts.append("\n")
            add(element.tail)
            continue

        if element.tag not in INLINE:
            parts.append("\n")
        # Browsers show a template only if it has this attribute.
        hidden = element.tag == "template" and "shadowrootmode" not in element.attrib
        if element.tag in SKIPPED or hidden:
            walker.skip_subtree()
        elif element.tag in HEADINGS:
            add("# " + " ".join(element.itertext()))  # Text is later split at headings.
            walker.skip_subtree()
        else:
            add(element.text)

    lines = (" ".join(line.split()).strip(" |") for line in "".join(parts).split("\n"))
    return [line for line in lines if line.strip("# ")]

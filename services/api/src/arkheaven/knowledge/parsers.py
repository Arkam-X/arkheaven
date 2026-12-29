"""Reads the text of an uploaded file. Runs as its own process, because files can be harmful.

Usage: python -m arkheaven.knowledge.parsers menu.pdf < menu.pdf
"""

import sys
from collections.abc import Iterator
from io import BytesIO
from pathlib import PurePath

import docx
from docx.table import Table
from pypdfium2 import PdfDocument, PdfiumError  # type: ignore[import-untyped]
from pypdfium2.raw import FPDF_ERR_PASSWORD  # type: ignore[import-untyped]

MAX_MEMORY = 512 * 1024 * 1024
MAX_TEXT = 500_000  # characters, about 200 full pages
UNREADABLE = 3  # the exit code when the output is a message for the owner

# A scan often has a little text on each page, such as "Scanned with CamScanner".
MIN_LETTERS_PER_PAGE = 25


class UnreadableFile(Exception):
    """The message tells the owner what to do."""


def read_text(name: str, data: bytes) -> str:
    match PurePath(name).suffix.lower():
        case ".pdf":
            text = read_pdf(data)
        case ".docx":
            text = read_docx(data)
        case _:
            text = read_plain(data)

    text = text.replace("\0", "").strip()  # Postgres cannot store zero characters.
    if not text:
        raise UnreadableFile("This file has no text we can read. Type the details in instead.")
    if len(text) > MAX_TEXT:
        raise UnreadableFile("This file has too much text. Split it into smaller files.")
    return text


def read_pdf(data: bytes) -> str:
    try:
        pages = [page.get_textpage().get_text_range() for page in PdfDocument(data)]
    except PdfiumError as exc:
        if exc.err_code == FPDF_ERR_PASSWORD:
            raise UnreadableFile("This PDF needs a password. Upload a copy without one.") from None
        raise

    # PDFium writes a hyphen at the end of a line as U+FFFE.
    text = "\n\n".join(pages).replace("\ufffe", "-")
    if len("".join(text.split())) < MIN_LETTERS_PER_PAGE * len(pages):
        raise UnreadableFile("This PDF looks like a scan or photo. Type the details in instead.")
    return text


def read_docx(data: bytes) -> str:
    return "\n".join(_docx_lines(data))


def _docx_lines(data: bytes) -> Iterator[str]:
    for block in docx.Document(BytesIO(data)).iter_inner_content():
        if isinstance(block, Table):
            for row in block.rows:
                yield " | ".join(" ".join(cell.text.split()) for cell in row.cells)
        elif block.style and block.style.name and block.style.name.startswith("Heading"):
            yield f"# {block.text}"  # Text is later split at headings.
        else:
            yield block.text


def read_plain(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252")  # older Windows files


def main() -> None:
    if sys.platform != "win32":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (MAX_MEMORY, MAX_MEMORY))
    try:
        output, exit_code = read_text(sys.argv[1], sys.stdin.buffer.read()), 0
    except UnreadableFile as exc:
        output, exit_code = str(exc), UNREADABLE
    # PDFs can contain broken characters that UTF-8 does not allow.
    sys.stdout.buffer.write(output.encode("utf-8", "ignore"))
    sys.exit(exit_code)


if __name__ == "__main__":
    main()

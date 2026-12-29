from io import BytesIO
from pathlib import Path

import docx
import pytest

from arkheaven.knowledge.parsers import MAX_TEXT, UnreadableFile, read_text

FILES = Path(__file__).parent.parent / "files"


def pdf(*pages: str) -> bytes:
    """A small PDF with one line of text on each page."""
    kids = " ".join(f"{10 * n} 0 R" for n in range(1, len(pages) + 1))
    parts = [
        "%PDF-1.4",
        "1 0 obj <</Type /Catalog /Pages 2 0 R>> endobj",
        f"2 0 obj <</Type /Pages /Count {len(pages)} /Kids [{kids}]>> endobj",
        "3 0 obj <</Type /Font /Subtype /Type1 /BaseFont /Helvetica>> endobj",
    ]
    for n, text in enumerate(pages, start=1):
        drawing = f"BT /F1 12 Tf 50 700 Td ({text}) Tj ET"
        parts += [
            f"{10 * n} 0 obj <</Type /Page /Parent 2 0 R /MediaBox [0 0 600 800]"
            f" /Resources <</Font <</F1 3 0 R>>>> /Contents {10 * n + 1} 0 R>> endobj",
            f"{10 * n + 1} 0 obj <</Length {len(drawing)}>> stream\n{drawing}\nendstream endobj",
        ]
    return "\n".join([*parts, "trailer <</Root 1 0 R>>", "%%EOF"]).encode()


def test_hindi_pdf() -> None:
    lines = read_text("menu.PDF", (FILES / "hindi.pdf").read_bytes()).splitlines()
    assert "हम सोमवार को बंद रहते हैं। डिलीवरी ५ किलोमीटर तक मुफ़्त है।" in lines
    assert "वेज बिरयानी ₹150 ₹260" in lines
    assert "Open 9 am to 10 pm, Tuesday to Sunday. Free parking behind the shop." in lines


def test_every_pdf_page_is_read() -> None:
    text = read_text(
        "a.pdf", pdf("We deliver within five kilometres of the shop", "Closed on Monday")
    )
    assert text.split() == "We deliver within five kilometres of the shop Closed on Monday".split()


def test_locked_pdf() -> None:
    with pytest.raises(UnreadableFile, match="password"):
        read_text("a.pdf", (FILES / "locked.pdf").read_bytes())


@pytest.mark.parametrize("page", ["", "Scanned with CamScanner"])
def test_scanned_pdf(page: str) -> None:
    with pytest.raises(UnreadableFile, match="scan or photo"):
        read_text("a.pdf", pdf(page, page))


def test_word_file_keeps_headings_and_table_rows_in_order() -> None:
    document = docx.Document()
    document.add_heading("Prices", level=1)
    table = document.add_table(rows=2, cols=2)
    for cell, text in zip(table._cells, ["चाय", "₹35", "Vada pav", "₹30"], strict=True):
        cell.text = text
    document.add_paragraph("Taxes included.")
    file = BytesIO()
    document.save(file)

    text = read_text("menu.docx", file.getvalue())
    assert text == "# Prices\nचाय | ₹35\nVada pav | ₹30\nTaxes included."


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16"])
def test_text_file_encodings(encoding: str) -> None:
    assert read_text("a.txt", "# मेनू\nचाय ₹35".encode(encoding)) == "# मेनू\nचाय ₹35"


def test_older_windows_text_file() -> None:
    assert read_text("a.txt", "Café – open".encode("cp1252")) == "Café – open"


def test_text_file_limits() -> None:
    with pytest.raises(UnreadableFile, match="no text"):
        read_text("a.md", b" \n ")
    assert read_text("a.txt", b"a" * MAX_TEXT)
    with pytest.raises(UnreadableFile, match="too much text"):
        read_text("a.txt", b"a" * (MAX_TEXT + 1))

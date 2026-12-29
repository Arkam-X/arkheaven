import pytest

from arkheaven.knowledge.extract import read_page


def lines(body: str) -> list[str]:
    return read_page(f"<html><body>{body}</body></html>".encode()).lines


def test_small_business_page() -> None:
    page = read_page(
        """<!doctype html><title> Asha
        Cafe </title><body>
        <nav><a href="/menu">Menu</a></nav>
        <h1>Asha <b>Cafe</b></h1>
        <div><h3>मसाला चाय</h3><span>₹35</span><span>Hot</span></div>
        <p>Mas<b>ala</b> chai<!-- note --> is our speciality.<br>Try it.</p>
        <script>var secret = 1</script><style>p {}</style><noscript>Turn on JavaScript</noscript>
        <footer>Open 9 am - 10 pm<p>12 MG Road, Pune</p></footer>""".encode()
    )
    assert page.title == "Asha Cafe"
    assert page.links == ["/menu"]
    assert page.has_scripts
    assert page.lines == [
        "# Asha Cafe",
        "# मसाला चाय",
        "₹35 Hot",
        "Masala chai is our speciality.",
        "Try it.",
        "Open 9 am - 10 pm",
        "12 MG Road, Pune",
    ]


def test_table_rows_stay_together() -> None:
    table = "<table><tr><th>Item<th>Half<th>Full<tr><td>Paneer tikka<td>₹180<td>₹320</table>"
    assert lines(table) == ["Item | Half | Full", "Paneer tikka | ₹180 | ₹320"]


def test_only_templates_that_browsers_show() -> None:
    assert lines("<template>{{ name }}</template>Hi") == ["Hi"]
    assert lines('<div><template shadowrootmode="open"><p>Chai</p></template></div>') == ["Chai"]


@pytest.mark.parametrize("html", [b"", b"  ", b"<html></html>", bytes(range(256)), b"<p>" * 9000])
def test_strange_pages(html: bytes) -> None:
    read_page(html)


def test_encodings() -> None:
    assert read_page("<p>Café चाय".encode()).lines == ["Café चाय"]
    old = '<meta charset="windows-1252"><p>Café – open'.encode("cp1252")
    assert read_page(old).lines == ["Café – open"]


def test_characters_the_database_cannot_store() -> None:
    [line] = lines("a&#0;b&#xD800;c\0d")
    assert "\0" not in line
    line.encode()

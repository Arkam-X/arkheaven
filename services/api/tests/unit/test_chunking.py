from arkheaven.knowledge.chunking import MAX_LENGTH, Piece, split_text


def test_text_is_split_at_headings() -> None:
    content = "We are a cafe.\r\n\r\n## Chai\r\nMasala chai Rs 35\r\n### Parking ###\nFree"
    assert split_text("Menu", content) == [
        Piece("Menu", "We are a cafe."),
        Piece("Menu > Chai", "Masala chai Rs 35"),
        Piece("Menu > Parking ###", "Free"),
    ]


def test_question_and_answer_is_one_piece() -> None:
    assert split_text("Delivery hai?", "Haan, 3 km tak.") == [
        Piece("Delivery hai?", "Haan, 3 km tak.")
    ]


def test_hashtags_are_not_headings() -> None:
    assert len(split_text("Social", "Follow us\n#ChaiJunction")) == 1


def test_only_headings() -> None:
    assert split_text("Menu", "# Open all day") == [Piece("Menu", "# Open all day")]


def test_long_text_is_split_without_losing_words() -> None:
    lines = [f"Item {n} costs Rs {n}" for n in range(300)] + ["चाय " * 1000]
    pieces = split_text("Menu", "\n".join(lines))

    assert len(pieces) > 5
    assert all(0 < len(piece.text) <= MAX_LENGTH for piece in pieces)
    assert " ".join(p.text for p in pieces).split() == " ".join(lines).split()

"""Numbers that were heard but not used must be shown to the tailor."""

import pytest

from app.voice.leftovers import unused_numbers
from tests.test_voice_draft import draft, item, size

HEARD = "Customer Vijay, my brother's chest is 44, short chest 14, blind 29, neck is 15.5."


def test_everything_left_out():
    assert unused_numbers(HEARD, [], "") == ["my brother's chest is 44", "short chest 14", "blind 29", "neck is 15.5"]


@pytest.mark.parametrize(("transcript", "used", "phone", "left"), [
    (HEARD, ["chest 14", "BLIND  29", "neck is 15.5", "chest is 44"], "", []),
    ("chest 40, chest 40", ["chest 40"], "", ["chest 40"]),  # used once, heard twice
    ("chest 40, chest 40", ["chest 40", "chest 40"], "", []),
    ("both chest 40", ["chest 40", "chest 40"], "", []),
    ("chest 140", ["chest 14"], "", ["chest 140"]),
    ("phone 98000 05678, chest 40", ["chest 40"], "9800005678", []),
    ("छाती ४०, कमर ३४।", ["छाती ४०"], "", ["कमर 34"]),
    ("suresh shirt chest 40 length 29 sleeve 24 neck 15 pant waist 34", ["chest 40", "length 29", "neck 15", "waist 34"],
     "", ["length 29 sleeve 24 neck 15 pant"]),
    ("no numbers here", [], "", []),
])
def test_what_is_left(transcript, used, phone, left):
    assert unused_numbers(transcript, used, phone) == left


def test_in_the_draft():
    made = draft(item("shirt", "Shirt", [size("chest", 40, "chest 40")]), words="Ramesh, 2 shirts, waist 34")
    assert made.unplaced == ["2 shirts", "waist 34"]
    made = draft(item("shirt", "Shirt", [size("chest", 40, "chest 40")], quantity=2),
                 words="Ramesh, 2 shirts", unplaced=[])
    assert made.unplaced == []

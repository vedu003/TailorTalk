"""The measuring tools themselves. A mistake here would make voice look better than it is."""

import json

import pytest

from app.voice.fake import fabric
from eval.compare import mistakes, score_sizes
from eval.run_text import CASES
from tests.test_voice_draft import draft, item, size

SAID = [{"garment": "shirt", "sizes": {"chest": 40, "length": 29}}]


def score(*sizes, said=SAID, garment="shirt"):
    return score_sizes(said, draft(item(garment, garment, list(sizes))), "in")


def test_right_and_empty():
    result = score(size("chest", 40, "chest 40"))
    assert (result.correct, result.empty, result.flagged, result.unflagged) == (1, ["shirt length 29"], [], [])


def test_wrong_numbers_and_units():
    result = score(size("chest", 14, "chest 14"), size("length", 28, "length 28"))
    assert result.flagged == ["shirt chest: said 40 in, got 14 in"]  # 14 is far outside the usual range
    assert result.unflagged == ["shirt length: said 29 in, got 28 in"]
    assert result.spoken == 2
    assert score(size("chest", 40, "chest 40 cm", "cm")).flagged == ["shirt chest: said 40 in, got 40 cm"]


def test_invented_sizes_and_the_wrong_garment_count_as_wrong():
    assert score(size("neck", 15, "neck 15")).unflagged == ["shirt neck: said nothing, got 15 in"]
    result = score(size("length", 40, "length 40"), garment="pant")
    assert result.unflagged == ["pant length: said nothing, got 40 in"] and len(result.empty) == 2


def test_two_garments_with_the_same_name():
    said = [{"garment": "shirt", "sizes": {"chest": 40}}, {"garment": "shirt", "sizes": {"chest": 42}}]
    made = draft(item("shirt", "s", [size("chest", 40, "chest 40")]), item("shirt", "s", [size("chest", 42, "chest 42")]))
    assert score_sizes(said, made, "in").correct == 2


@pytest.mark.parametrize(("change", "found"), [
    ({}, []),
    ({"customer": "Suresh"}, ["customer: expected Suresh, got Ramesh"]),
    ({"delivery": "2027-01-01"}, ["delivery: expected 2027-01-01, got None"]),
    ({"items": []}, ["shirt chest: said nothing, got 40 in", "garments: expected 0, got 1"]),
    ({"flags": {"shirt chest": ["corrected"]}}, ["warnings: expected {'shirt chest': ['corrected']}, got {}"]),
    ({"shown_beside": ["44"]}, []),
    ({"shown_beside": ["4"]}, ["not shown to the tailor: 4"]),
    ({"items": [{"garment": "shirt", "sizes": {"chest": 40}, "fabric": {"length": "2.5", "colour": "red"}}]},
     ["shirt fabric colour: expected red, got blue"]),
])
def test_text_mistakes(change, found):
    made = draft(item("shirt", "Shirt", [size("chest", 40, "chest 40")], fabric("cotton", "blue", "blue", "2.5")),
                 words="Ramesh, blue, his brother is 44")
    case = {"items": [{"garment": "shirt", "sizes": {"chest": 40}}], **change}
    assert mistakes(case, made, "in") == found


def test_every_example_of_the_requirements_is_there():
    cases = json.loads(CASES.read_text(encoding="utf-8"))["cases"]
    names = [case["id"] for case in cases]
    assert len(names) == len(set(names))
    assert {str(number) for number in range(1, 15)} <= set(names)

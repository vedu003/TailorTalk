"""From understood words to a marked draft: every flag of section 8 of the requirements."""

from datetime import date
from decimal import Decimal

import pytest

from app.helpers.checks import check_heard, letters_and_digits, number_was_heard
from app.voice.base import VoiceContext, VoiceResult
from app.voice.draft import make_draft
from app.voice.extracted import ExtractedFabric, ExtractedItem, ExtractedOrder
from app.voice.fake import FakePipeline, fabric, item, size

MONDAY = date(2026, 12, 28)


def draft(*items, words="", unit="in", **changes):
    """words: what was heard besides the words that belong to each size."""
    heard = [one.source_text for each in items for one in each.measurements]
    order = {"customer_name": "Ramesh", "name_latin": None, "customer_phone": None,
             "delivery_date": None, "delivery_words": None, "items": items, "unplaced": [], **changes}
    transcript = ". ".join([words or "Ramesh", *heard])
    return make_draft(VoiceResult(transcript, "en", ExtractedOrder(**order)), unit, MONDAY)


def only_size(*sizes, garment="shirt", **more):
    [one] = draft(item(garment, "Shirt", list(sizes)), **more).items[0].measurements
    return one


def codes(one):
    return [flag.code for flag in one.flags]


def test_the_example_order():
    result = FakePipeline().process(b"", "", VoiceContext("auto", MONDAY))
    made = make_draft(result, "in", MONDAY)
    assert (made.status, made.customer.name, made.unplaced) == ("ok", "Ramesh", [])
    assert (made.delivery_date.value, made.delivery_date.flags) == (date(2027, 1, 1), [])
    shirt, pant = made.items
    assert [(m.key, m.value) for m in shirt.measurements] == [("chest", 40), ("length", 29), ("sleeve", 24)]
    assert [(m.key, m.value) for m in pant.measurements] == [("waist", 34), ("length", 40)]
    assert (shirt.fabric.length, shirt.fabric.source, pant.fabric.source) == (Decimal("2.5"), "shop", "customer")
    assert shirt.missing == ["shoulder", "neck"]
    assert not any(m.flags or m.unit_was_spoken for each in made.items for m in each.measurements)


def test_the_doubtful_example_has_every_flag():
    fake = FakePipeline()
    fake.process(b"", "", VoiceContext("auto", MONDAY))
    made = make_draft(fake.process(b"", "", VoiceContext("auto", MONDAY)), "in", MONDAY)
    found = {(each.garment, m.key): codes(m) for each in made.items for m in each.measurements if m.flags}
    assert found == {
        ("shirt", "chest"): ["unit_mismatch"], ("shirt", "length"): ["corrected"],
        ("shirt", "sleeve"): ["converted_from_feet"], ("shirt", "shoulder"): ["number_mismatch"],
        ("pant", "length"): ["source_not_found"], ("pant", "bottom"): ["out_of_range"],
    }
    assert [flag.code for flag in made.delivery_date.flags] == ["check_date"]
    assert made.items[1].missing == ["hip"]
    assert made.unplaced == ["Make the collar like last time"]


# Units


def test_the_usual_unit_is_added_only_when_none_was_spoken():
    usual = only_size(size("chest", 102, "chest 102"), unit="cm")
    assert (usual.unit, usual.unit_was_spoken, usual.flags) == ("cm", False, [])
    spoken = only_size(size("chest", 102, "chest 102 cm", "cm"))
    assert (spoken.value, spoken.unit, spoken.unit_was_spoken, spoken.flags) == (102, "cm", True, [])


def test_a_value_is_never_changed_by_a_doubt():
    one = only_size(size("chest", 102, "chest 102"))
    assert (one.value, one.unit, one.flags[0].suggested_unit) == (102, "in", "cm")


def test_feet():
    one = only_size(size("sleeve", 2, "sleeve 2 feet", "ft"))
    assert (one.value, one.unit, one.unit_was_spoken, codes(one)) == (24, "in", True, ["converted_from_feet"])
    three = size("length", 3, "length 3 feet 2 inches", "ft").model_copy(update={"extra_inches": Decimal(2)})
    assert only_size(three, garment="pant").value == 38


def test_a_child_has_its_own_ranges():
    child = item("shirt", "Shirt", [size("chest", 24, "chest 24")])
    assert codes(draft(child).items[0].measurements[0]) == ["out_of_range"]
    child.size_group = "child"
    assert codes(draft(child).items[0].measurements[0]) == []


def test_eighths_are_kept_with_two_decimals():
    assert only_size(size("neck", "15.375", "neck 15 3/8")).value == Decimal("15.38")


# Corrections


def test_the_same_size_twice_keeps_the_last_and_shows_the_first():
    one = only_size(size("chest", 40, "chest 40"), size("chest", 42, "chest 42"))
    assert (one.value, one.other_values, codes(one)) == (42, [40], ["corrected"])


def test_two_sizes_outside_the_list_are_both_kept():
    kurta = item("kurta", "Kurta", [size("custom", 9, "side cut 9", label="side cut"),
                                    size("ghera", 44, "ghera 44", label="घेरा")])
    [made] = draft(kurta).items
    assert (made.garment, made.garment_name, made.missing) == ("other", "Kurta", [])
    assert [(m.key, m.label, m.value) for m in made.measurements] == [
        ("custom", "side cut", 9), ("custom", "घेरा", 44)]


# The words behind a value


@pytest.mark.parametrize("heard, transcript", [
    ("Chest 40", "ramesh, shirt: chest, 40."),
    ("छाती ४०", "रमेश कमीज़ छाती 40"),
    ("neck 15½", "Neck 15½ inch"),
])
def test_words_are_found_in_the_transcript(heard, transcript):
    assert letters_and_digits(heard) in letters_and_digits(transcript)


@pytest.mark.parametrize("heard", ["", " . ", "chest 44", "कमर 40"])
def test_words_that_were_not_said(heard):
    flags = check_heard(heard, "Shirt chest 40. कुमार 40", Decimal(44), [])
    assert "source_not_found" in [flag.code for flag in flags]


@pytest.mark.parametrize("value, heard, expected", [
    ("40", "chest 40", True), ("40", "chest forty", True), ("40", "छाती ४०", True),
    ("44", "chest 40", False), ("4", "chest 40", False),
    ("15.5", "neck 15 and a half", True), ("15.5", "साढ़े 15", True), ("15.5", "neck 15.5", True),
    ("15.75", "पौने 16", True), ("15.75", "15.75", True), ("15.75", "पौने 17", False),
    ("15.5", "neck 16", False), ("15", "neck 16", False),
])
def test_number_in_the_words(value, heard, expected):
    assert number_was_heard(Decimal(value), heard) is expected


def test_an_earlier_number_counts_as_heard():
    assert [f.code for f in check_heard("chest 40, no, forty two", "chest 40, no, forty two",
                                        Decimal(42), [Decimal(40)])] == ["corrected"]


def test_feet_are_compared_before_they_become_inches():
    assert "number_mismatch" not in codes(only_size(size("sleeve", 2, "sleeve 2 feet", "ft")))


# Delivery dates


@pytest.mark.parametrize("day, words, doubtful", [
    (None, None, False), (date(2027, 1, 1), "Friday", False), (None, "after Diwali", True),
    (date(2026, 12, 27), "yesterday", True), (date(2028, 1, 1), "in a year", True),
])
def test_delivery(day, words, doubtful):
    made = draft(delivery_date=day, delivery_words=words).delivery_date
    assert made.value == day and bool(made.flags) is doubtful


# Nothing is dropped silently


def test_what_does_not_fit_is_shown_as_unplaced():
    shirt = item("shirt", "Shirt", [size("chest", 0, "chest zero"), size("length", 99999, "length 99999")],
                 ExtractedFabric(type="cotton", colour=None, length=-2, length_unit=None, price=None,
                                 source=None, source_text="cotton minus two"),
                 quantity=500, note="n" * 2001)
    made = draft(shirt, unplaced=["sleeve something", " "], customer_name="R" * 101)
    [one] = made.items
    assert (one.measurements, one.quantity, one.design_note, made.customer.name) == ([], 1, "", "")
    assert one.fabric.type == "cotton" and one.fabric.length is None
    assert set(made.unplaced) == {"chest zero", "length 99999", "cotton minus two", "Shirt × 500",
                                  "n" * 2001, "R" * 101, "sleeve something"}


def test_only_chat_invents_nothing():
    made = draft(words="Have some tea", customer_name=None)
    assert (made.status, made.items, made.customer.name) == ("ok", [], "")


def test_without_fields_the_words_are_kept():
    made = make_draft(VoiceResult(" chest 40 "), "in", MONDAY)
    assert (made.status, made.transcript) == ("transcript_only", "chest 40")
    assert make_draft(VoiceResult("  "), "in", MONDAY).status == "no_speech"


def test_fabric_without_numbers():
    [one] = draft(item("shirt", "Shirt", [], fabric("linen", None, "linen"))).items
    assert (one.fabric.type, one.fabric.colour, one.fabric.length_unit, one.fabric.heard) == (
        "linen", "", "m", "linen")


def test_a_size_without_a_number_stays_empty():
    told_later = size("sleeve", None, "sleeve")
    made = draft(item("shirt", "Shirt", [size("chest", 40, "chest 40"), told_later]))
    assert [m.key for m in made.items[0].measurements] == ["chest"]
    assert "sleeve" in made.items[0].missing and made.unplaced == ["sleeve"]

    kept = only_size(size("chest", 40, "chest 40"), size("chest", None, "chest"))
    assert (kept.value, kept.other_values) == (40, [])


def test_an_empty_number_does_not_spoil_the_order():
    """Gemini really answers like this."""
    good = item("shirt", "Shirt", [size("chest", 40, "chest 40")]).model_dump_json()
    assert ExtractedItem.model_validate_json(good.replace('"value":"40"', '"value":""')).measurements[0].value is None


def test_a_garbled_name_must_be_confirmed():
    assert codes(only_size(size("sleeve", 24, "slim 24", clear=False))) == ["name_unclear"]

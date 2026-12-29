"""Tests for the garment lists and the size and date checks."""

import json
import shutil
import subprocess
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.helpers.checks import check_delivery, check_size, feet_to_inches, missing_sizes
from app.helpers.garments import GarmentsError, garments, read_garments
from app.routers import orders
from tests.test_auth import PROFILE, code, sign_up

TODAY = date(2026, 12, 28)


def check(garment, key, value, unit="in", group="adult"):
    flags = check_size(garments().get(garment), key, group, Decimal(value), unit)
    assert len(flags) <= 1
    return (flags[0].code, flags[0].suggested_unit) if flags else None


OUT = ("out_of_range", None)


@pytest.mark.parametrize("value, unit, group, expected", [
    # Shirt chest is 28 to 60 inches for adults, and 16 to 36 for children. Both edges are fine.
    ("28", "in", "adult", None), ("60", "in", "adult", None), ("40.5", "in", "adult", None),
    ("27.99", "in", "adult", OUT), ("60.01", "in", "adult", OUT),
    ("16", "in", "child", None), ("36", "in", "child", None),
    ("15.99", "in", "child", OUT), ("36.01", "in", "child", OUT),
    ("71.12", "cm", "adult", None), ("152.4", "cm", "adult", None), ("102", "cm", "adult", None),
    ("71.11", "cm", "adult", OUT), ("152.41", "cm", "adult", OUT),
    ("40.64", "cm", "child", None), ("91.44", "cm", "child", None),
    # The same number would be right in the other unit.
    ("102", "in", "adult", ("unit_mismatch", "cm")), ("71.12", "in", "adult", ("unit_mismatch", "cm")),
    ("40", "cm", "adult", ("unit_mismatch", "in")), ("30", "cm", "child", ("unit_mismatch", "in")),
    ("300", "in", "adult", OUT), ("5", "cm", "adult", OUT),
])
def test_chest_range(value, unit, group, expected):
    assert check("shirt", "chest", value, unit, group) == expected


def test_the_same_name_has_its_own_range_in_each_garment():
    assert check("shirt", "length", "45") == OUT
    assert check("pant", "length", "45") is None


def test_no_range_for_custom_sizes_and_other_garments():
    assert check("shirt", "custom", "900") is None
    assert check("other", "chest", "900") is None


def test_usual_range_is_shown_in_the_unit_of_the_value():
    flag = check_size(garments()["shirt"], "chest", "adult", Decimal("300"), "cm")[0]
    assert flag.usual == (Decimal("71.12"), Decimal("152.40"))


def test_missing_sizes():
    assert missing_sizes(garments()["shirt"], ["chest", "cuff"]) == [
        "length", "shoulder", "sleeve", "neck"]
    assert missing_sizes(None, []) == []


@pytest.mark.parametrize("delivery, wrong", [
    (None, False), (TODAY, False), (date(2027, 1, 1), False), (date(2027, 12, 28), False),
    (date(2026, 12, 27), True), (date(2027, 12, 29), True),
])
def test_delivery_date(delivery, wrong):
    assert [f.code for f in check_delivery(delivery, TODAY)] == (["check_date"] if wrong else [])


def test_feet():
    assert feet_to_inches(Decimal(2)) == 24
    assert feet_to_inches(Decimal(3), Decimal(2)) == 38
    assert feet_to_inches(Decimal("2.5"), Decimal("0.25")) == Decimal("30.25")


# garments.json


def test_garment_list_matches_the_requirements():
    assert list(garments()) == ["shirt", "pant"]
    assert garments()["pant"].required == ["waist", "length", "hip", "bottom"]


GOOD = {"kurta": {"required": ["chest"],
                  "measurements": {"chest": {"adult": [28, 60.5], "child": [16, 36]}}}}


def write(tmp_path, text):
    path = tmp_path / "garments.json"
    path.write_text(text, encoding="utf-8")
    return path


def test_a_new_garment_needs_no_code(tmp_path):
    kurta = read_garments(write(tmp_path, json.dumps(GOOD)))["kurta"]
    assert kurta.measurements["chest"].adult == (Decimal("28"), Decimal("60.5"))


@pytest.mark.parametrize("old, new, message", [
    ('["chest"]', '["chset"]', "chset"),
    ("[16, 36]", "[36, 16]", "child: the first number must be smaller"),
    ("[16, 36]", "[16]", "kurta > measurements > chest > child"),
    ('"kurta"', '"other"', "'other' cannot be used"),
    ('"chest"', '"custom"', "'custom' cannot be used"),
    ('"adult": [28, 60.5]', '"adult": [28, 60.5], "adult": [2, 6]', "written twice: adult"),
    ("}}}}", "}}}", "delimiter"),
])
def test_mistakes_in_the_list_are_explained(tmp_path, old, new, message):
    text = json.dumps(GOOD)
    assert old in text
    with pytest.raises(GarmentsError) as error:
        read_garments(write(tmp_path, text.replace(old, new)))
    assert message in str(error.value)


# The API


@pytest.fixture
def tailor(browser, monkeypatch):
    monkeypatch.setattr(orders, "today_in", lambda timezone: TODAY)
    sign_up(browser)
    browser.put("/api/profile", json=PROFILE)
    return browser


def order(**changes):
    return {
        "customer": {"name": "Ramesh"},
        "delivery_date": {"value": "2027-01-01"},
        "items": [
            {"garment": "shirt", "quantity": 1, "measurements": [
                {"key": "chest", "value": "102", "unit": "in"},
                {"key": "neck", "value": "15.5", "unit": "in"}]},
            {"garment": "other", "garment_name": "Kurta", "measurements": [
                {"key": "length", "value": "42", "unit": "in"},
                {"key": "custom", "label": "Ghera", "value": "90", "unit": "in"}]},
        ],
        **changes,
    }


def test_garments_need_login(browser):
    assert browser.get("/api/garments").status_code == 401
    assert browser.post("/api/orders/check", json=order()).status_code == 401


def test_garment_list_for_the_form(tailor):
    shirt = tailor.get("/api/garments").json()["shirt"]
    assert shirt["required"][0] == "chest"
    assert shirt["measurements"]["chest"]["adult"] == ["28", "60"]


def test_check_reports_and_changes_nothing(tailor):
    result = tailor.post("/api/orders/check", json=order()).json()
    assert result == {
        "missing": [],
        "delivery_date": {"flags": []},
        "items": [
            {"missing": ["length", "shoulder", "sleeve"], "measurements": [
                {"flags": [{"code": "unit_mismatch", "suggested_unit": "cm", "usual": ["28", "60"]}]},
                {"flags": []}]},
            {"missing": [], "measurements": [{"flags": []}, {"flags": []}]},
        ],
    }


def test_check_an_empty_form(tailor):
    result = tailor.post("/api/orders/check", json={}).json()
    assert result["missing"] == ["customer_name", "garment"]


def test_check_an_old_delivery_date(tailor):
    result = tailor.post("/api/orders/check", json=order(delivery_date={"value": "2026-12-27"}))
    assert result.json()["delivery_date"]["flags"][0]["code"] == "check_date"


@pytest.mark.parametrize("item", [
    {"garment": "kurta"},
    {"garment": "other"},
    {"garment": "shirt", "measurements": [{"key": "thigh", "value": "20", "unit": "in"}]},
    {"garment": "shirt", "measurements": [{"key": "custom", "value": "20", "unit": "in"}]},
    {"garment": "shirt", "measurements": [{"key": "chest", "value": "40", "unit": "in"}] * 2},
    {"garment": "shirt", "measurements": [{"key": "chest", "value": "40"}]},
    {"garment": "shirt", "measurements": [{"key": "chest", "value": "40", "unit": "ft"}]},
    {"garment": "shirt", "measurements": [{"key": "chest", "value": "0", "unit": "in"}]},
    {"garment": "shirt", "measurements": [{"key": "chest", "value": "15.375", "unit": "in"}]},
    {"garment": "shirt", "measurements": [{"key": "chest", "value": "NaN", "unit": "in"}]},
])
def test_unusable_garments_are_refused(tailor, item):
    response = tailor.post("/api/orders/check", json=order(items=[item]))
    assert (response.status_code, code(response)) == (422, "invalid_fields")


# The page's number reader is JavaScript, so Node runs its tests.


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_number_reader():
    files = [str(path) for path in Path("tests/js").glob("*.test.mjs")]
    assert files
    result = subprocess.run(["node", "--test", *files], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout[-3000:]

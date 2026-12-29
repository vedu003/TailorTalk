"""Saving orders, without a database. tests/db/test_records.py tests the same with one."""

import uuid
from datetime import date, timedelta

import pytest

from app.helpers.names import clean_phone, phone_digits_in, to_latin
from tests.test_auth import PROFILE, code, sign_up


def size(key, value, unit="in", **more):
    return {"key": key, "value": value, "unit": unit, **more}


def example_order(**changes):
    """The example order from section 1 of the requirements, delivered in four days."""
    return {
        "client_request_id": str(uuid.uuid4()),
        "customer": {"name": "Ramesh", "phone": "98000-01234"},
        "order_date": date.today().isoformat(),
        "delivery_date": {"value": (date.today() + timedelta(days=4)).isoformat()},
        "items": [
            {"garment": "shirt", "garment_name": "Shirt",
             "fabric": {"type": "cotton", "colour": "blue", "length": "2.5", "source": "shop"},
             "measurements": [size("chest", "40"), size("length", "29"), size("sleeve", "24")]},
            {"garment": "pant",
             "fabric": {"type": "terry wool", "colour": "grey", "source": "customer"},
             "measurements": [size("waist", "34"), size("length", "40.25")]},
        ],
        **changes,
    }


@pytest.fixture
def tailor(browser):
    sign_up(browser)
    browser.put("/api/profile", json=PROFILE)
    return browser


def test_what_is_sent_to_the_database(tailor, supabase):
    response = tailor.post("/api/orders", json=example_order())
    assert response.status_code == 200 and response.json()["id"]
    [sent] = supabase.saves
    assert sent["p_order_id"] is None
    payload = sent["p_payload"]
    assert payload["customer"] == {"name": "Ramesh", "name_latin": "ramesh", "phone": "9800001234"}
    assert payload["delivery_date"] == example_order()["delivery_date"]["value"]
    assert payload["items"][1]["measurements"][1]["value"] == "40.25"
    assert payload["items"][1]["fabric"]["price"] is None


def test_doubtful_values_need_a_tap(tailor, supabase):
    order = example_order(delivery_date={"value": "2020-01-01"})
    order["items"][0]["measurements"][0] = size("chest", "102")
    order["items"][1]["measurements"][0] = size("waist", "400")
    response = tailor.post("/api/orders", json=order)
    assert (response.status_code, code(response)) == (422, "needs_checking")
    assert response.json()["error"]["fields"] == {
        "delivery_date": "check_date",
        "items.0.measurements.0": "unit_mismatch",
        "items.1.measurements.0": "out_of_range",
    }
    assert supabase.saves == []

    order["delivery_date"]["confirmed"] = True
    order["items"][0]["measurements"][0]["confirmed"] = True
    order["items"][1]["measurements"][0]["confirmed"] = True
    assert tailor.post("/api/orders", json=order).status_code == 200
    saved = supabase.saves[0]["p_payload"]["items"][0]["measurements"][0]
    assert (saved["value"], saved["unit"]) == ("102", "in")  # confirmed, and not changed


def without(order, *path):
    *parents, last = path
    part = order
    for step in parents:
        part = part[step]
    del part[last]
    return order


@pytest.mark.parametrize("order", [
    without(example_order(), "client_request_id"),
    without(example_order(), "customer"),
    without(example_order(), "order_date"),
    without(example_order(), "delivery_date"),
    without(example_order(), "items", 0, "measurements"),
    without(example_order(), "items", 0, "fabric"),
    example_order(items=[]),
    example_order(customer={"name": "  "}),
    example_order(customer={"name": "Ramesh", "phone": "12ab"}),
    example_order(customer_id=str(uuid.uuid4())),  # both an old and a new customer
    example_order(tailor_id=str(uuid.uuid4())),
])
def test_incomplete_orders_are_refused(tailor, supabase, order):
    response = tailor.post("/api/orders", json=order)
    assert (response.status_code, code(response)) == (422, "invalid_fields")
    assert supabase.saves == []


@pytest.mark.parametrize("error, expected", [
    ((404, "PT404", "order_not_found"), (404, "order_not_found")),
    ((400, "23514", "Failing row contains (Ramesh)"), (500, "server_error")),
    ((401, "PGRST303", None), (401, "not_logged_in")),
])
def test_database_errors_are_made_safe(tailor, supabase, error, expected):
    supabase.save_error = error
    response = tailor.post("/api/orders", json=example_order())
    assert (response.status_code, code(response)) == expected
    assert "Ramesh" not in response.text and "secret" not in response.text


def test_settings_are_needed_first(browser):
    sign_up(browser)
    assert code(browser.post("/api/orders", json=example_order())) == "profile_missing"


@pytest.mark.parametrize("typed, saved", [
    ("98000 01234", "9800001234"), ("+91 (98000) 01-234", "+919800001234"),
    ("९८००००१२३४", "9800001234"),
])
def test_phone_numbers(typed, saved):
    assert clean_phone(typed) == saved


@pytest.mark.parametrize("typed", ["", "12345", "98000x1234", "98+0001234", "1" * 16])
def test_wrong_phone_numbers(typed):
    with pytest.raises(ValueError):
        clean_phone(typed)


def test_search_text():
    assert to_latin("  Zoë  KHAN ") == "zoe khan"
    assert phone_digits_in("+91 98000 01234") == phone_digits_in("098000 01234") == "9800001234"
    assert phone_digits_in("Ramesh") == ""

"""The order screens in Google Chrome, on a real database. Only the login is pretend."""

import re
import uuid
from datetime import date, timedelta

import pytest
from playwright.sync_api import expect

from app.core.config import Settings
from app.main import create_app
from app.voice.base import VoiceContext
from tests.conftest import check_layout
from tests.test_orders import example_order, size

pytestmark = [pytest.mark.db, pytest.mark.browser]
HEADERS = {"X-Requested-With": "TailorTalk"}


@pytest.fixture
def app(live_supabase):
    settings = Settings(_env_file=None, supabase_url="http://supabase.test",
                        supabase_publishable_key="test-key", voice_pipeline="fake")
    return create_app(settings, live_supabase.transport())


@pytest.fixture
def shop(page):
    """The page of a new tailor who has saved the settings."""
    new_tailor(page)
    return page


def new_tailor(page, language="en"):
    login = {"email": f"{uuid.uuid4().hex}@example.com", "password": "made-up-pass"}
    assert page.request.post("/api/auth/signup", data=login, headers=HEADERS).ok
    settings = {"name": "Ravi", "shop_name": "Ravi Tailors", "ui_language": language}
    assert page.request.put("/api/profile", data=settings, headers=HEADERS).ok
    return login


def save(page, **changes):
    answer = page.request.post("/api/orders", data=example_order(**changes), headers=HEADERS)
    assert answer.ok, answer.text()
    return answer.json()["id"]


def orders(page):
    return page.request.get("/api/orders").json()


def title(page, text):
    expect(page.get_by_role("heading", level=1)).to_have_text(text)


def card(page, garment):
    return page.locator("section.item").filter(has=page.get_by_role("heading", name=garment, level=2))


def tap(place, name):
    place.get_by_role("button", name=name).click()


def test_type_the_example_order_find_it_and_edit_it(shop):
    """What Phase 1 must be able to do."""
    page = shop
    page.goto("/")
    page.get_by_role("link", name="Type an order").click()
    title(page, "New order")
    check_layout(page)
    tap(page, "Save order")
    expect(page.get_by_text("Type the customer's name.")).to_be_visible()
    expect(page.get_by_text("Add at least one garment.")).to_be_visible()
    expect(page.get_by_label("Customer's name")).to_be_focused()

    friday = date.today() + timedelta(days=4)
    page.get_by_label("Customer's name").fill("Ramesh")
    page.get_by_label("Phone").fill("98000 01234")
    expect(page.get_by_text("saved as a new customer")).to_be_visible()
    page.get_by_label("Delivery date").fill(friday.isoformat())
    tap(page, "Shirt")
    shirt = card(page, "Shirt")
    shirt.get_by_label("Chest").fill("40")
    shirt.get_by_label("Length", exact=True).fill("29")
    shirt.get_by_label("Sleeve", exact=True).fill("15 3/8")
    expect(shirt.get_by_text("= 15.38 (15⅜)")).to_be_visible()
    expect(shirt.get_by_text("Missing: Neck")).to_be_visible()
    shirt.get_by_text("Fabric", exact=True).click()
    shirt.get_by_label("Fabric type").fill("cotton")
    shirt.get_by_label("Colour").fill("blue")
    shirt.get_by_label("Fabric length").fill("2½")
    shirt.get_by_label("Whose fabric?").select_option("shop")
    tap(page, "Pant")
    pant = card(page, "Pant")
    pant.get_by_label("Waist").fill("34")
    pant.get_by_label("Length", exact=True).fill("40")
    check_layout(page)
    tap(page, "Save order")

    title(page, "Ramesh")
    expect(page.get_by_text("Order saved.")).to_be_visible()
    expect(page.get_by_text("15.38 in (15⅜)")).to_be_visible()
    expect(page.get_by_text("2.5 metres")).to_be_visible()
    check_layout(page)
    full = page.evaluate("[...document.querySelectorAll('main, main > div')].map((e) => e.clientWidth)")
    assert full[0] - full[1] < 40  # the order uses the whole width
    [saved] = orders(page)
    assert (saved["customer"]["phone"], saved["delivery_date"]) == ("9800001234", friday.isoformat())

    page.go_back()  # not back into the finished form
    title(page, "Ravi Tailors")
    for text in ("ramesh", "1234"):
        page.get_by_role("searchbox").fill(text)
        expect(page.locator("[role=search]").get_by_role("link")).to_contain_text("9800001234")
    page.locator("[role=search]").get_by_role("link").click()
    title(page, "Ramesh")
    check_layout(page)
    page.locator("a.order").click()
    page.get_by_role("link", name="Edit order").click()
    title(page, "Edit order")
    card(page, "Shirt").get_by_label("Chest").fill("42")
    tap(card(page, "Pant"), "Remove")
    expect(page.get_by_text("Removed: Pant")).to_be_visible()
    tap(page, "Undo")
    expect(card(page, "Pant").get_by_label("Waist")).to_have_value("34")
    tap(page, "Save order")
    expect(page.get_by_text("Order saved.")).to_be_visible()
    order = page.request.get(f"/api/orders/{saved['id']}").json()
    assert [[(m["key"], m["value"]) for m in item["measurements"]] for item in order["items"]] == [
        [("chest", "42"), ("length", "29"), ("sleeve", "15.38")], [("waist", "34"), ("length", "40")]]
    assert len(orders(page)) == 1

    # A second tailor sees nothing of it.
    page.context.clear_cookies()
    new_tailor(page)
    page.goto(f"/#/order/{saved['id']}")
    page.reload()
    expect(page.get_by_text("This record was not found.")).to_be_visible()


def test_doubtful_values_wait_for_a_tap(shop):
    page = shop
    page.goto("/#/new")
    page.reload()
    page.get_by_label("Customer's name").fill("Asha")
    page.get_by_label("Delivery date").fill("2020-01-01")
    tap(page, "Shirt")
    chest = page.locator("[data-field=g1-size-0]")
    chest.get_by_label("Chest").fill("102")
    expect(chest.get_by_text("Usually 28 to 60 in.")).to_be_visible()
    expect(page.get_by_text("in the past or more than a year")).to_be_visible()
    check_layout(page)
    tap(page, "Still to check: 2")
    expect(page.locator("[data-field=delivery_date]").get_by_role("button", name="It's correct")).to_be_focused()
    assert orders(page) == []
    page.keyboard.press("Enter")
    tap(chest, "Change to 102 cm")
    expect(chest.get_by_label("Chest")).to_have_value("102")
    expect(chest.get_by_role("button", name="Unit: Centimetres")).to_be_visible()
    expect(chest.locator(".ask")).to_have_count(0)

    tap(chest, "Unit: Centimetres")  # only the unit changes, and the question comes back
    expect(chest.get_by_label("Chest")).to_have_value("102")
    tap(chest, "It's correct")
    expect(chest.get_by_text("You confirmed this")).to_be_visible()
    chest.get_by_label("Chest").fill("103")
    expect(chest.get_by_role("button", name="It's correct")).to_be_visible()
    chest.get_by_label("Chest").fill("151/2")
    expect(chest.get_by_text("This number is not clear")).to_be_visible()
    tap(page, "Still to check: 1")
    expect(chest.get_by_label("Chest")).to_be_focused()
    chest.get_by_label("Chest").fill("103")
    tap(chest, "It's correct")
    tap(page, "Save order")
    title(page, "Asha")
    [order] = orders(page)
    saved = page.request.get(f"/api/orders/{order['id']}").json()["items"][0]["measurements"]
    assert [(m["key"], m["value"], m["unit"]) for m in saved] == [("chest", "103", "in")]


def test_save_right_after_typing_still_checks(shop):
    page = shop
    page.goto("/#/new")
    page.reload()
    page.get_by_label("Customer's name").fill("Asha")
    tap(page, "Shirt")
    page.get_by_label("Chest").fill("400")
    tap(page, "Save order")
    expect(page.get_by_role("button", name="It's correct")).to_be_focused()
    assert orders(page) == []


def test_the_tailor_says_which_ramesh(shop):
    page = shop
    first = save(page)
    page.goto("/#/new")
    page.reload()
    page.get_by_label("Customer's name").fill("Ramesh")
    tap(page, "Shirt")
    tap(page, "Save order")  # at once, before the search has answered
    expect(page.get_by_text("Is it one of these customers?")).to_be_visible()
    assert len(orders(page)) == 1
    check_layout(page)
    tap(page, "No, a new customer")
    expect(page.get_by_text("This will be a new customer.")).to_be_visible()
    page.get_by_label("Phone").fill("9800001234")
    expect(page.get_by_text("Same phone number")).to_be_visible()  # a warning, but allowed
    tap(page, "Yes, this one: Ramesh")
    tap(page, "Copy sizes from last order")
    expect(page.get_by_text("Is it still right?")).to_have_count(5)
    expect(page.locator("section.item")).to_have_count(2)  # the empty shirt has made room
    check_layout(page)
    page.get_by_label("Chest").fill("41")
    expect(page.get_by_text("Is it still right?")).to_have_count(4)
    for _ in range(4):
        page.get_by_role("button", name="It's correct").first.click()
    tap(page, "Save order")
    expect(page.get_by_text("Order saved.")).to_be_visible()
    both = orders(page)
    assert len({order["customer"]["id"] for order in both}) == 1
    [new] = [order["id"] for order in both if order["id"] != first]
    shirt = page.request.get(f"/api/orders/{new}").json()["items"][0]
    assert shirt["measurements"][0]["value"] == "41" and shirt["fabric"] is None


def log_in(page, login):
    title(page, "Log in")
    page.get_by_label("Email").fill(login["email"])
    page.locator("#field-password").fill(login["password"])
    tap(page, "Log in")
    title(page, "Ravi Tailors")
    page.get_by_role("link", name="Type an order").click()


def test_an_unfinished_order_is_not_lost(page):
    login = new_tailor(page)
    page.goto("/#/new")
    page.reload()
    page.get_by_label("Customer's name").fill("रमेश")
    expect(page.get_by_label("Name in English letters")).to_be_visible()
    page.get_by_label("Name in English letters").fill("Ramesh")
    tap(page, "Other garment")
    page.get_by_label("Name of the garment").fill("Kurta")
    page.get_by_label("Add another size").select_option("custom")
    page.get_by_label("Name of the size").fill("Side cut")
    page.get_by_label("Number", exact=True).fill("9")
    page.reload()
    expect(page.get_by_text("Your unfinished order is still here.")).to_be_visible()
    expect(page.get_by_label("Number", exact=True)).to_have_value("9")
    page.get_by_role("link", name="Home").click()
    page.get_by_role("link", name="Type an order").click()

    expect(page.get_by_label("Number", exact=True)).to_have_value("9")

    page.context.clear_cookies()  # the login is lost while typing
    page.get_by_label("Number", exact=True).fill("10")
    log_in(page, login)
    expect(page.get_by_label("Number", exact=True)).to_have_value("10")

    page.context.clear_cookies()
    page.get_by_label("Number", exact=True).fill("11")
    title(page, "Log in")
    log_in(page, new_tailor(page))  # somebody else logs in here: they must not see it
    expect(page.get_by_label("Customer's name")).to_have_value("")
    assert "रमेश" not in page.evaluate("JSON.stringify(sessionStorage)")


def test_saving_other_garments_and_starting_again(shop):
    page = shop
    page.goto("/#/new")
    page.reload()
    page.get_by_label("Customer's name").fill("Wrong")
    page.reload()
    tap(page, "Start again")
    check_layout(page)
    tap(page.get_by_role("dialog"), "Start again")
    expect(page.get_by_label("Customer's name")).to_have_value("")
    page.get_by_label("Customer's name").fill("रमेश")
    page.get_by_label("Name in English letters").fill("Ramesh")
    tap(page, "Shirt")
    page.get_by_label("Chest").fill("40")
    page.get_by_label("Garment", exact=True).select_option("other")
    page.get_by_label("Name of the garment").fill("Kurta")
    tap(page, "It's correct")
    page.get_by_label("Add another size").select_option("custom")
    page.get_by_label("Name of the size").fill("Side cut")
    page.get_by_label("Number", exact=True).fill("9")
    tap(page, "One more")
    page.get_by_text("Design note").click()
    page.get_by_label("Collar, pockets").fill("<i>two</i> pockets")
    tap(page, "Save order")
    expect(page.get_by_role("heading", name="Kurta × 2")).to_be_visible()
    expect(page.get_by_text("<i>two</i> pockets")).to_be_visible()
    expect(page.get_by_text("Side cut")).to_be_visible()
    assert page.evaluate("sessionStorage.length") == 0
    assert page.request.get("/api/customers?q=ramesh").json()[0]["name"] == "रमेश"


def test_no_answer_while_saving(shop):
    """The order was saved, but the answer got lost. It must not be saved twice or changed unseen."""
    page = shop
    page.goto("/#/new")
    page.reload()
    page.get_by_label("Customer's name").fill("Ramesh")
    tap(page, "Shirt")
    page.get_by_label("Chest").fill("40")

    def lose_the_answer(route):
        route.fetch()
        route.abort()

    page.route("**/api/orders", lose_the_answer)
    tap(page, "Save order")
    expect(page.get_by_role("alert")).to_contain_text("cannot tell if the order was saved")
    expect(page.get_by_label("Chest")).to_be_disabled()
    check_layout(page)
    page.reload()
    expect(page.get_by_label("Chest")).to_be_disabled()
    page.unroute("**/api/orders")
    tap(page, "Send again")
    expect(page.get_by_text("Order saved.")).to_be_visible()
    assert len(orders(page)) == 1


def test_status_and_deleting(shop):
    page = shop
    order_id = save(page)
    save(page, customer=None, customer_id=orders(page)[0]["customer"]["id"])
    page.goto(f"/#/order/{order_id}")
    page.reload()
    page.get_by_label("Ready").check()
    expect(page.get_by_text("Status saved.")).to_be_visible()
    assert page.request.get(f"/api/orders/{order_id}").json()["status"] == "ready"
    tap(page, "Delete order")
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text("Shirt, Pant")
    tap(dialog, "Cancel")
    assert len(orders(page)) == 2
    tap(page, "Delete order")
    tap(dialog, "Delete order")
    title(page, "Ramesh")
    expect(page.locator("a.order")).to_have_count(1)

    tap(page, "Edit name or phone")
    check_layout(page)
    page.get_by_label("Customer's name").fill("")
    page.get_by_label("Phone").fill("12")
    tap(page, "Save customer")
    expect(page.get_by_text("Type the customer's name.")).to_be_visible()
    expect(page.get_by_text("Type 6 to 15 digits")).to_be_visible()
    page.get_by_label("Customer's name").fill("Mahesh")
    page.get_by_label("Phone").fill("")
    tap(page, "Save customer")
    title(page, "Mahesh")
    [changed] = page.request.get("/api/customers?q=mahesh").json()
    assert (changed["name_latin"], changed["phone"]) == ("mahesh", None)
    tap(page, "Delete customer")
    expect(dialog).to_contain_text("all orders (1)")
    tap(dialog, "Delete customer")
    expect(page.get_by_text("Customer deleted.")).to_be_visible()
    assert orders(page) == [] and page.request.get("/api/customers").json() == []


def test_order_screens_in_hindi(page):
    new_tailor(page, "hi")
    late = {"value": "2020-01-01", "confirmed": True}
    order_id = save(page, delivery_date=late)
    customer = orders(page)[0]["customer"]["id"]
    for screen in (f"order/{order_id}", f"edit/{order_id}", f"customer/{customer}", f"new/{customer}"):
        page.goto(f"/#/{screen}")
        page.reload()
        expect(page.locator("main .card").first).to_be_visible()
        check_layout(page)
        text = page.locator("main").inner_text()
        assert not re.search("[a-z]+[.][a-z_]+", text), text
    tap(page, "पिछले ऑर्डर")
    expect(page.get_by_text("क्या यह अब भी सही है?")).to_have_count(5)


def test_editing_a_late_order_asks_nothing_new(shop):
    page = shop
    order = example_order(delivery_date={"value": "2020-01-01", "confirmed": True})
    order["items"][0]["measurements"][0] = size("chest", "102", confirmed=True)
    order_id = page.request.post("/api/orders", data=order, headers=HEADERS).json()["id"]
    page.goto(f"/#/edit/{order_id}")
    page.reload()
    page.get_by_text("Design note").first.click()
    page.get_by_label("Collar, pockets").first.fill("two pockets")
    tap(page, "Save order")
    expect(page.get_by_text("Order saved.")).to_be_visible()
    expect(page.get_by_text("two pockets")).to_be_visible()


def test_a_spoken_order_with_every_doubt(shop, app):
    page = shop
    app.state.voice.process(b"", "", VoiceContext("auto", date.today()))  # the next one is doubtful
    page.context.grant_permissions(["microphone"])
    page.goto("/#/speak")
    page.reload()
    page.get_by_role("button", name="Start", exact=True).click()
    expect(page.locator(".time")).to_have_text("0:01")
    page.get_by_role("button", name="Stop", exact=True).click()
    title(page, "Check the order")
    expect(page.get_by_text("Make the collar like last time").first).to_be_visible()
    for doubt in ("Usually 28 to 60 in.", "You also said 29.", "You said feet.", "not the number in the words",
                  "I am not sure you said this.", "Usually 5 to 30 in.", "The delivery date was not clear."):
        expect(page.get_by_text(doubt)).to_be_visible()
    expect(page.get_by_text('Heard: "sleeve 2 feet"')).to_be_visible()
    expect(page.get_by_text("Missing: Hip")).to_be_visible()
    check_layout(page)
    assert orders(page) == []

    tap(page, "Still to check: 7")
    expect(page.get_by_role("button", name="Leave it empty")).to_be_focused()
    page.get_by_label("Delivery date").fill((date.today() + timedelta(days=9)).isoformat())
    tap(page, "Change to 102 cm")
    page.get_by_label("Shoulder").fill("18")  # the number in the words
    pant = card(page, "Pant")
    pant.get_by_label("Length", exact=True).fill("40")
    pant.get_by_label("Bottom").fill("")
    for left in (2, 1):
        expect(page.get_by_role("button", name=f"Still to check: {left}")).to_be_visible()
        page.reload()  # neither doubts nor taps are lost
        page.get_by_role("button", name="It's correct").first.click()
    tap(page, "Save order")
    expect(page.get_by_text("Order saved.")).to_be_visible()
    order = page.request.get(f"/api/orders/{orders(page)[0]['id']}").json()
    assert (order["customer"]["name"], order["customer"]["phone"]) == ("Suresh", "9800005678")
    assert [[(m["key"], m["value"], m["unit"]) for m in item["measurements"]] for item in order["items"]] == [
        [("chest", "102", "cm"), ("length", "30", "in"), ("sleeve", "24", "in"), ("shoulder", "18", "in"),
         ("neck", "15.5", "in")],
        [("waist", "34", "in"), ("length", "40", "in")],
        [("length", "42", "in"), ("custom", "9", "in")]]
    assert (order["items"][0]["quantity"], order["items"][0]["design_note"]) == (2, "two pockets")
    assert page.evaluate("sessionStorage.length") == 0

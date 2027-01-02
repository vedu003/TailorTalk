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
from tests.test_photos import picture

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
    shirt.locator("summary", has_text="Fabric").click()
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


def test_find_an_old_order(shop):
    page = shop
    today = date.today()
    last_year = today.replace(year=today.year - 1, day=1)
    save(page, customer={"name": "Asha"})
    for _ in range(31):
        save(page, customer={"name": "Vijay"}, order_date=last_year.isoformat())
    old = save(page, customer={"name": "रमेश", "phone": "98000 77777"}, order_date=f"{today.year - 2}-03-09")
    page.goto("/#/orders")
    page.reload()
    rows = page.locator("a.order")
    months = page.locator(".month h2")
    expect(rows).to_have_count(30)
    expect(months).to_have_text([today.strftime("%B %Y"), last_year.strftime("%B %Y")])
    check_layout(page)
    tap(page, "Show more")
    expect(rows).to_have_count(33)
    expect(months).to_have_count(3)  # the second month goes on under its own heading
    expect(months.last).to_have_text(f"March {today.year - 2}")

    box = page.get_by_role("searchbox")
    box.press_sequentially("77777")
    expect(rows).to_have_count(1)
    expect(months).to_have_text([f"March {today.year - 2}"])
    check_layout(page)
    rows.click()
    title(page, "रमेश")
    page.go_back()
    title(page, "Orders")
    expect(box).to_have_value("77777")  # the same list as before
    expect(rows).to_have_count(1)
    page.get_by_role("radio", name="Ready").check()
    expect(page.get_by_text("No orders found.")).to_be_visible()
    assert page.request.patch(f"/api/orders/{old}/status", data={"status": "ready"}, headers=HEADERS).ok
    box.fill("")
    expect(rows).to_have_count(1)
    page.get_by_role("radio", name="All").check()
    expect(rows).to_have_count(30)
    box.fill("77777")
    expect(rows).to_have_count(1)

    page.context.clear_cookies()  # the next tailor on this phone must not see what was searched
    page.get_by_role("link", name="Home").click()
    title(page, "Log in")
    log_in(page, new_tailor(page))
    page.goto("/#/orders")
    title(page, "Orders")
    expect(box).to_have_value("")


# Photos


@pytest.fixture
def storage(page, live_supabase):
    """The pretend photo storage, also reachable from the page."""
    live_supabase.files.clear()

    def give(route):
        path = route.request.url.split("/order-photos/")[1].split("?")[0]
        if path in live_supabase.files:
            route.fulfill(body=live_supabase.files[path], content_type="image/jpeg")
        else:
            route.fulfill(status=400)

    page.route("http://supabase.test/**", give)
    yield live_supabase
    live_supabase.storage_down = False


def garment(page, name):
    return page.locator("section.card").filter(has=page.get_by_role("heading", name=name, level=2))


def choose(place, *files):
    place.get_by_label("Choose photos").set_input_files(
        [{"name": f"{i}.jpg", "mimeType": "image/jpeg", "buffer": file} for i, file in enumerate(files)])


def has_width(image, width):
    expect(image).to_have_js_property("naturalWidth", width)


def test_add_look_at_and_delete_a_photo(shop, storage):
    page = shop
    order_id = save(page)
    page.goto(f"/#/order/{order_id}")
    shirt, pant = garment(page, "Shirt"), garment(page, "Pant")
    shirt.get_by_label("What will the photo show?").select_option("Fabric")
    choose(shirt, picture((3000, 1500)), picture())
    photos = shirt.get_by_role("button", name="Open photo: Fabric")
    expect(photos).to_have_count(2)
    has_width(photos.first.locator("img"), 1600)  # made smaller on the phone
    expect(pant.get_by_role("button", name="Open photo")).to_have_count(0)
    check_layout(page)

    page.reload()
    expect(photos).to_have_count(2)
    photos.first.click()
    has_width(page.locator("dialog img"), 1600)
    check_layout(page)
    tap(page.get_by_role("dialog"), "Delete photo")
    tap(page.get_by_role("dialog"), "Delete photo")  # "cannot be undone"
    expect(photos).to_have_count(1)
    page.reload()
    expect(photos).to_have_count(1)
    assert len(storage.files) == 1


def test_a_failed_photo_is_sent_again(shop, storage):
    page = shop
    order_id = save(page)
    page.goto(f"/#/order/{order_id}")
    storage.storage_down = True
    shirt = garment(page, "Shirt")
    choose(shirt, picture(), picture())
    expect(shirt.get_by_text("Photo not uploaded.")).to_have_count(2)
    check_layout(page)
    storage.storage_down = False
    page.get_by_role("link", name="Home").click()  # it even survives a look at another screen
    title(page, "Ravi Tailors")
    page.goto(f"/#/order/{order_id}")
    shirt.get_by_role("button", name="Try again").first.click()
    expect(shirt.get_by_role("button", name="Open photo: Design")).to_have_count(1)
    tap(shirt, "Leave it out")
    expect(shirt.get_by_text("Photo not uploaded.")).to_have_count(0)
    assert len(storage.files) == 1


def test_wrong_files_and_too_many(shop, storage):
    page = shop
    page.goto(f"/#/order/{save(page)}")
    shirt = garment(page, "Shirt")
    choose(shirt, b"not a photo")
    expect(shirt.get_by_text("This file cannot be used as a photo.")).to_be_visible()
    choose(shirt, *[picture()] * 7)
    expect(shirt.get_by_text("at most 6 photos")).to_be_visible()
    expect(shirt.get_by_role("button", name="Open photo")).to_have_count(6)
    expect(shirt.get_by_role("button", name="Choose photos")).to_be_hidden()
    expect(garment(page, "Pant").get_by_role("button", name="Choose photos")).to_be_visible()


def test_an_old_link_is_renewed(shop, storage):
    page = shop
    page.goto(f"/#/order/{save(page)}")
    choose(garment(page, "Shirt"), picture())
    expect(garment(page, "Shirt").get_by_role("button", name="Open photo")).to_have_count(1)
    old = [1]  # how many links no longer work

    def sometimes_old(route):
        if old[0] == 0:
            return route.fallback()
        old[0] -= 1
        return route.fulfill(status=400)

    page.route("http://supabase.test/**", sometimes_old)
    page.reload()
    has_width(garment(page, "Shirt").locator(".photo img"), 300)
    assert old == [0]
    page.reload()
    has_width(garment(page, "Shirt").locator(".photo img"), 300)
    old[0] = 1
    page.get_by_role("button", name="Open photo").click()
    has_width(page.locator("dialog img"), 300)


def test_photos_in_hindi(page, storage):
    new_tailor(page, "hi")
    page.goto(f"/#/order/{save(page)}")
    page.get_by_label("फ़ोटो चुनें").first.set_input_files(
        [{"name": "a.jpg", "mimeType": "image/jpeg", "buffer": picture()}])
    expect(page.get_by_role("button", name="फ़ोटो खोलें: डिज़ाइन")).to_have_count(1)
    assert not re.search("photo[.][a-z_]+", page.locator("main").inner_text())
    check_layout(page)


# Photos on the order form


def photo_kinds(page):
    """The saved order: each garment with the kinds of its photos."""
    order = page.request.get(f"/api/orders/{page.url.split('/')[-1]}").json()
    return [(item["garment"], [photo["type"] for photo in item["photos"]]) for item in order["items"]]


def open_photos(place):
    place.locator("summary", has_text="Photos").click()


def ready(place, count):
    expect(place.locator(".chosen-photo")).to_have_count(count)


def start_order(page, *garments):
    page.on("dialog", lambda dialog: dialog.accept())  # "leave this page?", when it is refreshed
    page.goto("/#/new")
    page.reload()
    page.get_by_label("Customer's name").fill("Ramesh")
    for name in garments:
        tap(page, name)
        open_photos(card(page, name).last)


def test_photos_chosen_before_saving_reach_their_garments(shop, storage):
    page = shop
    start_order(page, "Shirt", "Pant", "Other garment", "Shirt")
    first, second = card(page, "Shirt").first, card(page, "Shirt").last
    pant, other = card(page, "Pant"), card(page, "Other garment")
    choose(first, picture((3000, 1500)))
    first.get_by_label("Garment", exact=True).focus()
    first.get_by_label("Add another size").select_option("cuff")  # draws the card again
    ready(first, 1)
    has_width(first.locator(".chosen-photo img"), 1600)
    pant.get_by_label("What will the photo show?").select_option("Fabric")
    choose(pant, picture(), picture(), picture())
    ready(pant, 3)
    pant.get_by_role("button", name="Leave it out").first.click()
    choose(other, picture())
    ready(other, 1)
    other.get_by_role("button", name="Remove", exact=True).click()
    second.get_by_label("What will the photo show?").select_option("Example to follow")
    choose(second, picture())
    ready(second, 1)
    check_layout(page)
    page.get_by_role("link", name="Home").click()  # a look at another screen loses nothing
    title(page, "Ravi Tailors")
    page.get_by_role("link", name="Type an order").click()
    ready(pant, 2)
    ready(first, 1)
    assert storage.files == {}  # nothing is sent before the order is saved

    tap(page, "Save order")
    expect(page.get_by_text("Order saved.")).to_be_visible()
    expect(page.get_by_role("button", name="Open photo")).to_have_count(4)
    assert photo_kinds(page) == [("shirt", ["design"]), ("pant", ["fabric", "fabric"]), ("shirt", ["reference"])]
    assert len(storage.files) == 4
    check_layout(page)
    page.goto("/#/new")
    tap(page, "Shirt")
    ready(page, 0)  # the next order starts without photos


def test_photos_while_editing(shop, storage):
    page = shop
    order_id = save(page)
    page.goto(f"/#/order/{order_id}")
    choose(garment(page, "Shirt"), *[picture()] * 4)
    expect(page.get_by_role("button", name="Open photo")).to_have_count(4)
    page.get_by_role("link", name="Edit").click()
    title(page, "Edit order")
    shirt = card(page, "Shirt")
    open_photos(shirt)
    expect(shirt.get_by_text("Already saved: 4.")).to_be_visible()
    choose(shirt, *[picture()] * 3)
    expect(shirt.get_by_text("at most 6 photos")).to_be_visible()
    ready(shirt, 2)
    expect(shirt.get_by_role("button", name="Choose photos")).to_be_hidden()
    tap(page, "Other garment")
    page.get_by_label("Name of the garment").last.fill("Kurta")
    kurta = card(page, "Kurta")
    open_photos(kurta)
    choose(kurta, picture())
    ready(kurta, 1)
    card(page, "Pant").get_by_role("button", name="Remove", exact=True).click()
    tap(page, "Save order")
    expect(page.get_by_text("Order saved.")).to_be_visible()
    expect(page.get_by_role("button", name="Open photo")).to_have_count(7)
    assert photo_kinds(page) == [("shirt", ["design"] * 6), ("other", ["design"])]


def test_the_order_is_saved_even_if_a_photo_is_not(shop, storage):
    page = shop
    start_order(page, "Shirt")
    choose(card(page, "Shirt"), picture())
    storage.storage_down = True
    tap(page, "Save order")  # at once: it waits until the photo is ready
    expect(page.get_by_text("Order saved.")).to_be_visible()
    expect(page.get_by_text("Photo not uploaded.")).to_be_visible()
    assert len(orders(page)) == 1
    storage.storage_down = False
    tap(page, "Try again")
    expect(page.get_by_role("button", name="Open photo")).to_have_count(1)
    assert photo_kinds(page) == [("shirt", ["design"])]


def test_photos_wait_for_an_order_whose_answer_was_lost(shop, storage):
    page = shop
    start_order(page, "Shirt")
    choose(card(page, "Shirt"), picture())
    ready(page, 1)

    def lose_the_answer(route):
        route.fetch()
        route.abort()

    page.route("**/api/orders", lose_the_answer)
    tap(page, "Save order")
    expect(page.get_by_role("alert")).to_contain_text("cannot tell if the order was saved")
    expect(page.get_by_role("button", name="Leave it out")).to_be_disabled()
    assert storage.files == {}
    page.unroute("**/api/orders")
    tap(page, "Send again")
    expect(page.get_by_role("button", name="Open photo")).to_have_count(1)
    assert len(orders(page)) == 1


def test_photos_are_never_put_on_a_guessed_garment(shop, storage):
    """The order was changed on another phone before its photos could be sent."""
    page = shop
    start_order(page, "Shirt")
    choose(card(page, "Shirt"), picture())
    ready(page, 1)

    def other_garment(route):
        answer = route.fetch()
        order = answer.json()
        order["items"][0]["garment"] = "pant"
        route.fulfill(response=answer, json=order)

    page.route(re.compile("/api/orders/[0-9a-f-]{36}$"), other_garment)
    tap(page, "Save order")
    expect(page.get_by_text("The photos were not added")).to_be_visible()
    check_layout(page)
    assert storage.files == {}


def test_lost_wrong_and_cleared_photos_on_the_form(shop, storage):
    page = shop
    start_order(page, "Shirt")
    shirt = card(page, "Shirt")
    choose(shirt, b"not a photo")
    expect(shirt.get_by_text("This file cannot be used as a photo.")).to_be_visible()
    choose(shirt, picture(), picture())
    ready(shirt, 2)
    page.reload()
    expect(shirt.get_by_text("Photos no longer here: 2.")).to_be_visible()
    check_layout(page)
    choose(shirt, picture())
    ready(shirt, 1)
    expect(shirt.get_by_text("Photos no longer here")).to_have_count(0)
    page.get_by_role("link", name="Home").click()
    page.get_by_role("link", name="Type an order").click()
    ready(shirt, 1)
    tap(page, "Start again")
    tap(page.get_by_role("dialog"), "Start again")
    expect(page.get_by_label("Customer's name")).to_have_value("")
    tap(page, "Shirt")
    ready(page, 0)


def test_a_wrong_file_stops_the_save(shop, storage):
    page = shop
    start_order(page, "Shirt")
    # Choosing and saving in one go, before the page has looked at the file.
    page.evaluate("""() => {
      const files = new DataTransfer();
      files.items.add(new File(["x"], "a.jpg", { type: "image/jpeg" }));
      const input = [...document.querySelectorAll("input[type=file]")].at(-1);
      input.files = files.files;
      input.dispatchEvent(new Event("change"));
      document.querySelector(".save-bar button.main").click();
    }""")
    expect(page.get_by_text("This file cannot be used as a photo.")).to_be_visible()
    expect(page.get_by_role("button", name="Save order")).to_be_enabled()
    assert orders(page) == []
    tap(page, "Save order")
    expect(page.get_by_text("Order saved.")).to_be_visible()


def test_a_photo_on_a_spoken_order_in_hindi(page, storage):
    new_tailor(page, "hi")
    page.context.grant_permissions(["microphone"])
    page.goto("/#/speak")
    page.reload()
    page.get_by_role("button", name="शुरू करें", exact=True).click()
    expect(page.locator(".time")).to_have_text("0:01")
    page.get_by_role("button", name="बंद करें", exact=True).click()
    form = page.locator("section.item").first
    form.get_by_text("फ़ोटो", exact=True).click()
    form.get_by_label("फ़ोटो चुनें").set_input_files([{"name": "a.jpg", "mimeType": "image/jpeg", "buffer": picture()}])
    ready(form, 1)
    assert not re.search("photo[.][a-z_]+", page.locator("main").inner_text())
    check_layout(page)
    page.locator(".save-bar button.main").click()
    expect(page.get_by_role("button", name="फ़ोटो खोलें: डिज़ाइन")).to_have_count(1)
    assert photo_kinds(page)[0][1] == ["design"]

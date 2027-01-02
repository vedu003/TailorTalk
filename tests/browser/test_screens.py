"""The real screens in Google Chrome, at phone and laptop sizes, with a pretend Supabase."""

import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from playwright.sync_api import expect

from tests.conftest import check_layout
from tests.test_auth import LOGIN, PROFILE

pytestmark = pytest.mark.browser

SHOP = {**PROFILE, "ui_language": "en"}


def title(page, text):
    expect(page.get_by_role("heading", level=1)).to_have_text(text)


def account(page, profile=SHOP):
    """Makes an account without using the screens. The page is then logged in."""
    headers = {"X-Requested-With": "TailorTalk"}
    assert page.request.post("/api/auth/signup", data=LOGIN, headers=headers).ok
    if profile:
        assert page.request.put("/api/profile", data=profile, headers=headers).ok


def order(name, days, garments=(("shirt", "", 1),)):
    today = datetime.now(ZoneInfo(PROFILE["timezone"])).date()
    due = None if days is None else (today + timedelta(days=days)).isoformat()
    return {"id": f"11111111-1111-4111-8111-{len(name):012}", "order_date": today.isoformat(),
            "delivery_date": due, "status": "pending",
            "customer": {"id": "22222222-2222-4222-8222-222222222222", "name": name,
                         "name_latin": name.lower(), "phone": None},
            "garments": [dict(zip(("garment", "garment_name", "quantity"), g)) for g in garments]}


def test_sign_up_set_up_and_come_back(page, supabase):
    page.goto("/")
    title(page, "Log in")
    check_layout(page)
    page.get_by_role("link", name="Create account").click()
    title(page, "Create account")
    page.get_by_label("Email").fill("ravi@")
    page.get_by_label("New password").fill("short")
    page.get_by_role("button", name="Create account").click()
    expect(page.get_by_text("Type a full email address")).to_be_visible()
    expect(page.get_by_text("8 to 72 characters")).to_be_visible()
    expect(page.get_by_label("Email")).to_be_focused()
    assert supabase.users == {}

    page.get_by_label("Email").fill(LOGIN["email"])
    page.get_by_label("New password").fill(LOGIN["password"])
    page.get_by_role("button", name="Create account").click()
    title(page, "Set up your shop")
    check_layout(page)
    expect(page.get_by_label("Inches")).to_be_checked()
    page.get_by_role("button", name="Save settings").click()
    expect(page.get_by_text("Please type your name.")).to_be_visible()
    page.get_by_label("Your name").fill("Ravi")
    page.get_by_label("Shop name").fill("Ravi Tailors")
    page.get_by_label("Centimetres").check()
    page.get_by_label("Language you speak").select_option("gu")
    page.get_by_role("button", name="Save settings").click()
    title(page, "Ravi Tailors")
    [saved] = supabase.tailors.values()
    assert {k: v for k, v in saved.items() if k != "id"} == {
        "name": "Ravi", "shop_name": "Ravi Tailors", "default_unit": "cm", "ui_language": "en",
        "speech_language": "gu", "timezone": "Asia/Kolkata"}

    page.reload()
    title(page, "Ravi Tailors")
    page.get_by_role("link", name="Settings").click()
    expect(page.get_by_label("Centimetres")).to_be_checked()
    expect(page.get_by_label("Language you speak")).to_have_value("gu")
    page.get_by_role("button", name="Log out").click()
    title(page, "Log in")
    page.go_back()
    title(page, "Log in")

    page.get_by_label("Email").fill(LOGIN["email"])
    page.locator("#field-password").fill("wrong-pass")
    page.get_by_role("button", name="Log in").click()
    expect(page.get_by_role("alert")).to_have_text("The email or password is wrong.")
    page.locator("#field-password").fill(LOGIN["password"])
    page.get_by_role("button", name="Show password").click()
    expect(page.locator("#field-password")).to_have_attribute("type", "text")
    page.get_by_role("button", name="Log in").click()
    title(page, "Ravi Tailors")


def test_the_eye_and_the_drawings(page):
    def moving():
        return page.evaluate("""() => document.getAnimations()
            .filter((a) => a.playState === "running" && a.effect.target?.closest(".art"))
            .map((a) => a.animationName)""")

    account(page)
    page.goto("/")
    title(page, SHOP["shop_name"])
    expect(page.locator("svg.home-art")).to_be_visible()
    assert moving()
    page.context.clear_cookies()

    page.goto("/#/login")
    page.reload()
    title(page, "Log in")
    expect(page.locator("svg.login-art")).to_be_visible()
    assert {"sew", "turn", "seam"} <= set(moving())
    password = page.locator("#field-password")
    password.fill("made-up-pass")
    expect(password).to_have_attribute("type", "password")
    page.get_by_role("button", name="Show password").click()
    expect(password).to_have_attribute("type", "text")
    page.get_by_role("button", name="Hide password").click()
    expect(password).to_have_attribute("type", "password")
    expect(password).to_have_value("made-up-pass")

    page.get_by_role("link", name="Create account").click()
    title(page, "Create account")
    expect(page.locator("svg.signup-art")).to_be_visible()
    assert {"talk", "measure", "tick-a", "tick-b", "tick-c"} <= set(moving())
    check_layout(page)
    page.emulate_media(reduced_motion="reduce")  # the phone's own setting for people whom movement bothers
    assert moving() == []


def test_the_name_opens_home(page):
    name = page.get_by_role("link", name="TailorTalk")
    page.goto("/#/signup")
    title(page, "Create account")
    name.click()
    title(page, "Log in")
    page.get_by_label("Email").fill("ravi@example.com")
    name.click()
    expect(page.get_by_label("Email")).to_have_value("ravi@example.com")  # typing is kept

    account(page)
    page.reload()
    title(page, SHOP["shop_name"])
    for screen in ("orders", "settings", "new"):
        page.goto(f"/#/{screen}")
        expect(page.locator("main")).to_have_class(screen)
        name.click()
        title(page, SHOP["shop_name"])
        expect(page.locator("main")).to_have_class("home")


def test_hindi(page):
    page.goto("/")
    page.get_by_label("Email").fill("ravi@example.com")
    page.get_by_label("Screen language").select_option("hi")
    title(page, "लॉग इन करें")
    expect(page.locator("html")).to_have_attribute("lang", "hi")
    expect(page.locator("#field-email")).to_have_value("ravi@example.com")  # typing is kept
    page.reload()
    title(page, "लॉग इन करें")  # remembered
    check_layout(page)
    account(page, {**SHOP, "ui_language": "hi"})
    for screen in ("home", "settings"):
        page.goto(f"/#/{screen}")
        page.reload()
        expect(page.locator("main")).to_have_class(screen)
        check_layout(page)
        assert not re.search("[a-z]+[.][a-z_]+", page.locator("main").inner_text())  # a bare key
    page.locator("#field-ui_language").select_option("en")
    page.get_by_role("button", name="सेटिंग सेव करें").click()
    expect(page.get_by_text("Settings saved.")).to_be_visible()


def test_home_orders_and_search(page, supabase):
    long_name = "Venkatanarasimharajuvaripeta-Subramaniam " * 2
    supabase.orders = [
        order("Ramesh", -2, [("shirt", "", 2), ("other", "Kurta", 1)]), order("Suresh", 0),
        order("Asha", 1), order(long_name, 30), order("<b>Bold</b>", None),
        *(order(f"Extra {i}", 40) for i in range(10)),
    ]
    supabase.customers = [
        {"id": "22222222-2222-4222-8222-222222222222", "name": "रमेश", "name_latin": "ramesh",
         "phone": "9800001234", "orders": [{"order_date": "2025-05-03"}]}]
    account(page)
    page.goto("/")
    title(page, "Ravi Tailors")
    rows = page.locator("a.order")
    expect(rows).to_have_count(12)
    expect(rows.nth(0)).to_contain_text("Shirt × 2, Kurta")
    expect(rows.nth(0)).to_contain_text("Late")
    expect(rows.nth(1)).to_contain_text("Today")
    expect(rows.nth(2)).to_contain_text("Tomorrow")
    expect(rows.nth(4)).to_contain_text("<b>Bold</b>")  # shown as typed, not as bold
    expect(rows.nth(4)).to_contain_text("No delivery date")
    check_layout(page)
    page.get_by_role("button", name="Show all 15").click()
    expect(rows).to_have_count(15)

    search = page.get_by_role("searchbox")
    search.press_sequentially("ramesh")
    expect(page.get_by_text("9800001234")).to_be_visible()
    expect(page.get_by_text("Last order: Sat")).to_contain_text("2025")
    search.fill("1234")
    expect(page.get_by_text("रमेश")).to_be_visible()
    search.fill("nobody")
    expect(page.get_by_text("No customer found.")).to_be_visible()
    search.fill("")
    expect(page.get_by_text("No customer found.")).to_have_count(0)


def test_all_orders(page, supabase):
    supabase.orders = [order("Ramesh", -2, [("shirt", "", 2)]), order("Asha", None),
                       *(order(f"Extra {i}", 40) for i in range(65))]
    for i, one in enumerate(supabase.orders):
        one["id"] = f"11111111-1111-4111-8111-{i:012}"
    supabase.orders[0]["status"] = "delivered"
    account(page)
    page.goto("/")
    page.get_by_role("link", name="Orders").click()
    title(page, "Orders")
    rows = page.locator("a.order")
    expect(rows).to_have_count(30)
    expect(rows.first).to_contain_text("Shirt × 2")
    expect(rows.first).to_contain_text("Delivered")
    expect(rows.first).to_contain_text("Taken: ")
    check_layout(page)
    more = page.get_by_role("button", name="Show more")
    more.click()
    expect(rows).to_have_count(60)
    supabase.down = True
    more.click()
    expect(page.get_by_role("alert")).to_contain_text("service cannot be reached", timeout=20000)
    expect(rows).to_have_count(60)
    supabase.down = False
    page.get_by_role("button", name="Try again").click()
    expect(rows).to_have_count(67)
    expect(more).to_be_hidden()

    page.get_by_role("radio", name="Delivered").check()
    expect(rows).to_have_count(1)
    page.get_by_role("link", name="Home").click()
    page.get_by_role("link", name="Orders").click()
    expect(rows).to_have_count(1)  # the choice is kept
    page.get_by_role("radio", name="Cancelled").check()
    expect(page.get_by_text("No orders found.")).to_be_visible()


def test_no_connection(page, supabase):
    account(page)
    supabase.down = True
    page.goto("/")
    expect(page.get_by_text("Loading…")).to_be_visible()
    # The Supabase library tries again by itself for some seconds before it gives up.
    expect(page.get_by_role("alert")).to_contain_text("service cannot be reached", timeout=20000)
    supabase.down = False
    page.get_by_role("button", name="Try again").click()
    title(page, "Ravi Tailors")
    page.get_by_role("link", name="Settings").click()
    page.context.set_offline(True)
    page.get_by_label("Your name").fill("Ravi Kumar")
    page.get_by_role("button", name="Save settings").click()
    expect(page.get_by_role("alert")).to_contain_text("No connection")
    expect(page.get_by_label("Your name")).to_have_value("Ravi Kumar")  # typing is not lost
    page.context.set_offline(False)
    page.get_by_role("button", name="Save settings").click()
    expect(page.get_by_text("Settings saved.")).to_be_visible()


def test_login_is_renewed_once(page, supabase):
    account(page)
    page.goto("/")
    title(page, "Ravi Tailors")
    renewals = []
    page.on("request", lambda r: renewals.append(r.url) if r.url.endswith("/refresh") else None)
    page.context.clear_cookies(name="tt_access")
    page.evaluate("""async () => {
        const { api } = await import("/static/js/api.js");
        await Promise.all([1, 2, 3].map(() => api("GET", "/profile")));
    }""")
    assert len(renewals) == 1
    page.context.clear_cookies()
    page.get_by_role("link", name="Settings").click()
    page.get_by_role("button", name="Save settings").click()
    title(page, "Log in")
    expect(page.get_by_role("alert")).to_contain_text("Your login has ended")


def test_reset_password_from_the_email(page, supabase):
    account(page)
    page.context.clear_cookies()
    page.goto("/#/forgot")
    page.get_by_label("Email").fill(LOGIN["email"])
    page.get_by_role("button", name="Send link").click()
    title(page, "Check your email")
    assert supabase.reset_emails == [LOGIN["email"]]

    token = supabase.token(supabase.users[LOGIN["email"]]["id"])
    page.goto(f"/#access_token={token}&refresh_token=r&type=recovery")
    title(page, "Choose a new password")
    assert "access_token" not in page.url
    page.locator("#field-password").fill("another-pass")
    page.get_by_role("button", name="Save password").click()
    expect(page.get_by_text("Your password is changed")).to_be_visible()
    title(page, "Log in")
    assert supabase.users[LOGIN["email"]]["password"] == "another-pass"


def test_old_and_confirming_email_links(page, supabase):
    page.goto("/#error=access_denied&error_code=otp_expired")
    title(page, "Forgot password")
    expect(page.get_by_role("alert")).to_contain_text("no longer works")
    page.goto(f"/#access_token={supabase.token('x', seconds=-5)}&type=recovery")
    title(page, "Choose a new password")
    page.locator("#field-password").fill("another-pass")
    page.get_by_role("button", name="Save password").click()
    title(page, "Forgot password")
    expect(page.get_by_role("alert")).to_contain_text("no longer works")
    page.goto("/#access_token=x&type=signup")
    expect(page.get_by_text("Your email is confirmed")).to_be_visible()
    assert "access_token" not in page.url


def test_sign_up_that_needs_an_email(page, supabase):
    supabase.confirm_email = True
    page.goto("/#/signup")
    page.get_by_label("Email").fill(LOGIN["email"])
    page.get_by_label("New password").fill(LOGIN["password"])
    page.get_by_role("button", name="Create account").click()
    title(page, "Check your email")

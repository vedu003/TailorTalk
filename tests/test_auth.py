"""Login and settings tests, against the pretend Supabase."""

import logging
import uuid

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from app.core.auth import LoginLimiter
from app.core.config import Settings
from app.helpers.errors import AppError
from app.main import create_app

LOGIN = {"email": "ravi@example.com", "password": "made-up-pass"}
PROFILE = {"name": "Ravi", "shop_name": "Ravi Tailors", "default_unit": "cm",
           "ui_language": "hi", "speech_language": "auto", "timezone": "Asia/Kolkata"}


def code(response):
    return response.json()["error"]["code"]


def sign_up(browser, email=LOGIN["email"]):
    response = browser.post("/api/auth/signup", json={**LOGIN, "email": email})
    assert response.status_code == 200
    return response


# Sign up and log in


def test_sign_up_logs_in_with_safe_cookies(browser):
    response = sign_up(browser)
    assert response.json() == {"status": "logged_in"}
    cookies = response.headers.get_list("set-cookie")
    assert len(cookies) == 2
    for cookie in cookies:
        assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Secure" not in cookie
    assert "token" not in response.text


def test_cookies_are_secure_on_the_https_site(supabase):
    settings = Settings(_env_file=None, supabase_url="http://supabase.test",
                        supabase_publishable_key="k", voice_pipeline="fake", cookie_secure=True)
    site = TestClient(create_app(settings, supabase.transport()),
                      headers={"X-Requested-With": "TailorTalk"})
    assert all("Secure" in c for c in sign_up(site).headers.get_list("set-cookie"))
    assert site.get("/docs").status_code == 404


def test_sign_up_when_email_must_be_confirmed(browser, supabase):
    supabase.confirm_email = True
    assert sign_up(browser).json() == {"status": "confirm_email"}
    assert not browser.cookies


def test_sign_up_with_a_used_email(browser):
    sign_up(browser)
    response = browser.post("/api/auth/signup", json=LOGIN)
    assert (response.status_code, code(response)) == (409, "email_taken")


def test_bad_fields_are_named_but_not_repeated(browser):
    response = browser.post("/api/auth/signup", json={"email": "wrong-mail", "password": "short1"})
    assert (response.status_code, code(response)) == (422, "invalid_fields")
    assert set(response.json()["error"]["fields"]) == {"email", "password"}
    assert "wrong-mail" not in response.text and "short1" not in response.text


def test_login_ignores_capitals_in_email(browser, new_browser):
    sign_up(browser)
    phone = new_browser()
    assert phone.post("/api/auth/login", json={**LOGIN, "email": " Ravi@Example.com "}).status_code == 200
    assert code(phone.get("/api/profile")) == "profile_missing"


def test_wrong_passwords_are_slowed_down(browser):
    sign_up(browser)
    wrong = {**LOGIN, "password": "not-it"}
    for _ in range(5):
        response = browser.post("/api/auth/login", json=wrong)
        assert (response.status_code, code(response)) == (401, "wrong_login")
    response = browser.post("/api/auth/login", json=LOGIN)
    assert (response.status_code, code(response)) == (429, "too_many_logins")
    # Another tailor on the same shop wifi is not blocked.
    sign_up(browser, "other@example.com")
    assert browser.post("/api/auth/login", json={**LOGIN, "email": "other@example.com"}).is_success


def test_waiting_unlocks_login():
    now = [0.0]
    limiter = LoginLimiter(clock=lambda: now[0])
    for _ in range(5):
        limiter.failed("1.1.1.1", "a@b.c")
    with pytest.raises(AppError):
        limiter.check("1.1.1.1", "a@b.c")
    now[0] = LoginLimiter.WINDOW_SECONDS + 1
    limiter.check("1.1.1.1", "a@b.c")


# Staying logged in, and logging out


def test_refresh_gives_a_new_login(browser):
    sign_up(browser)
    browser.cookies.delete("tt_access")
    assert code(browser.get("/api/profile")) == "not_logged_in"
    assert browser.post("/api/auth/refresh").status_code == 200
    assert code(browser.get("/api/profile")) == "profile_missing"


def test_refused_refresh_clears_the_cookies(browser, supabase):
    sign_up(browser)
    supabase.refresh_tokens.clear()
    response = browser.post("/api/auth/refresh")
    assert (response.status_code, code(response)) == (401, "not_logged_in")
    assert not browser.cookies


def test_no_network_keeps_the_login(browser, supabase):
    sign_up(browser)
    supabase.down = True
    for response in (browser.post("/api/auth/refresh"), browser.get("/api/profile")):
        assert (response.status_code, code(response)) == (503, "service_unavailable")
    supabase.down = False
    assert browser.post("/api/auth/refresh").status_code == 200


def test_logout(browser, supabase):
    sign_up(browser)
    assert browser.post("/api/auth/logout").json() == {"status": "logged_out"}
    assert supabase.logouts == ["local"]
    assert not browser.cookies
    assert browser.get("/api/profile").status_code == 401


def test_logout_ends_the_login_even_after_the_short_token_ran_out(browser, supabase):
    sign_up(browser)
    browser.cookies.delete("tt_access")
    assert browser.post("/api/auth/logout").status_code == 200
    assert supabase.logouts == ["local"]


def test_logout_works_without_network(browser, supabase):
    sign_up(browser)
    supabase.down = True
    assert browser.post("/api/auth/logout").status_code == 200
    assert not browser.cookies


# Forgotten password


def test_forgot_password(browser, supabase):
    response = browser.post("/api/auth/forgot-password", json={"email": LOGIN["email"]})
    assert response.json() == {"status": "email_sent"}
    assert supabase.reset_emails == [LOGIN["email"]]


def test_reset_password(browser, supabase):
    sign_up(browser)
    link_token = supabase.token(supabase.users[LOGIN["email"]]["id"])
    response = browser.post("/api/auth/reset-password",
                            json={"access_token": link_token, "password": "brand-new-pass"})
    assert response.json() == {"status": "password_changed"}
    assert supabase.logouts == ["global"]
    assert browser.post("/api/auth/login", json=LOGIN).status_code == 401
    assert browser.post("/api/auth/login", json={**LOGIN, "password": "brand-new-pass"}).is_success


def test_old_reset_link(browser, supabase):
    old = supabase.token(str(uuid.uuid4()), seconds=-10)
    response = browser.post("/api/auth/reset-password",
                            json={"access_token": old, "password": "brand-new-pass"})
    assert (response.status_code, code(response)) == (400, "reset_link_expired")


# Tokens


def test_forged_and_broken_tokens_are_refused(browser, supabase):
    someone = str(uuid.uuid4())
    good = supabase.token(someone)
    bad = [
        "", "junk", "a.b.c", good[:-6] + "AAAAAA",
        supabase.token(someone, key=ec.generate_private_key(ec.SECP256R1())),
        supabase.token(someone, seconds=-10),
        supabase.token(someone, role="anon"),
        supabase.token("not-an-id"),
    ]
    for token in bad:
        response = browser.get("/api/profile", headers={"Authorization": f"Bearer {token}"})
        assert (response.status_code, code(response)) == (401, "not_logged_in"), token
    response = browser.get("/api/profile", headers={"Authorization": f"Bearer {good}"})
    assert code(response) == "profile_missing"


def test_public_keys_are_not_downloaded_every_time(browser, supabase):
    sign_up(browser)
    for _ in range(3):
        browser.get("/api/profile")
    assert supabase.key_downloads == 1


# Settings


def test_settings_are_saved(browser):
    sign_up(browser)
    saved = browser.put("/api/profile", json=PROFILE).json()
    assert saved == {**PROFILE, "id": saved["id"]}
    assert browser.get("/api/profile").json() == saved


def test_first_settings_use_the_defaults(browser):
    sign_up(browser)
    browser.put("/api/profile", json={"name": "  Ravi "})
    saved = browser.get("/api/profile").json()
    assert (saved["name"], saved["default_unit"], saved["timezone"]) == ("Ravi", "in", "Asia/Kolkata")


@pytest.mark.parametrize("wrong", [
    {"name": "   "}, {"default_unit": "ft"}, {"timezone": "../etc/passwd"},
    {"ui_language": "English"}, {"id": "someone-else"},
])
def test_wrong_settings_are_refused(browser, wrong):
    sign_up(browser)
    response = browser.put("/api/profile", json={**PROFILE, **wrong})
    assert (response.status_code, code(response)) == (422, "invalid_fields")


def test_two_tailors_see_only_their_own_settings(new_browser):
    first, second = new_browser(), new_browser()
    sign_up(first, "a@example.com")
    sign_up(second, "b@example.com")
    first.put("/api/profile", json={**PROFILE, "name": "A"})
    assert code(second.get("/api/profile")) == "profile_missing"
    second.put("/api/profile", json={**PROFILE, "name": "B"})
    assert first.get("/api/profile").json()["name"] == "A"
    assert second.get("/api/profile").json()["name"] == "B"


# Safety for the whole app


def test_every_changing_request_needs_the_app_header(app):
    other_site = TestClient(app)
    paths = app.openapi()["paths"]
    changing = [(m, p) for p, methods in paths.items() for m in methods if m != "get"]
    assert len(changing) >= 7
    for method, path in changing:
        response = other_site.request(method, path)
        assert (response.status_code, code(response)) == (403, "missing_header"), path


def test_security_headers(browser):
    headers = browser.get("/api/health").headers
    assert "default-src 'self'" in headers["Content-Security-Policy"]
    assert "unsafe" not in headers["Content-Security-Policy"]
    assert headers["Cache-Control"] == "no-store"
    assert headers["X-Content-Type-Options"] == "nosniff"


def test_unknown_address_uses_the_same_error_shape(browser):
    assert code(browser.get("/api/nothing")) == "not_found"


def test_crash_tells_nobody_the_details(app, browser, caplog):
    @app.get("/api/crash/{name}")
    def crash(name: str):
        raise RuntimeError("customer Ramesh")

    with caplog.at_level(logging.INFO, logger="tailortalk"):
        response = browser.get("/api/crash/Ramesh?q=Ramesh")
    assert (response.status_code, code(response)) == (500, "server_error")
    assert "crashed type=RuntimeError" in caplog.text
    assert "Ramesh" not in caplog.text and "Ramesh" not in response.text

import threading
import time

import pytest
import uvicorn
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.fake_supabase import FakeSupabase


@pytest.fixture
def supabase():
    return FakeSupabase()


@pytest.fixture
def app(supabase, monkeypatch):
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    settings = Settings(_env_file=None, supabase_url="http://supabase.test",
                        supabase_publishable_key="test-key", voice_pipeline="fake")
    return create_app(settings, supabase.transport())


@pytest.fixture
def new_browser(app):
    """Each call is a separate phone with its own cookies."""
    return lambda: TestClient(app, headers={"X-Requested-With": "TailorTalk"})


@pytest.fixture
def browser(new_browser):
    return new_browser()


# For the tests that open the real screens in Google Chrome

SIZES = {"phone": (360, 740), "laptop": (1366, 768)}


@pytest.fixture(scope="session")
def chrome():
    from playwright.sync_api import sync_playwright  # slow to load, and not needed elsewhere

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            channel="chrome", args=["--use-fake-device-for-media-stream"])  # beeps, not your real mic
        yield browser
        browser.close()


@pytest.fixture
def site(app):
    """The app at a real web address on this computer."""
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="error", access_log=False))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        assert time.monotonic() < deadline
        time.sleep(0.02)
    yield f"http://localhost:{server.servers[0].sockets[0].getsockname()[1]}"
    server.should_exit = True
    thread.join(10)


@pytest.fixture(params=SIZES)
def page(request, chrome, site):
    width, height = SIZES[request.param]
    context = chrome.new_context(
        base_url=site, viewport={"width": width, "height": height}, locale="en-IN",
        timezone_id="Asia/Kolkata", has_touch=request.param == "phone",
    )
    page = context.new_page()
    page.set_default_timeout(5000)
    problems = []
    page.on("pageerror", lambda error: problems.append(str(error)))
    # Refused requests are expected in these tests. Everything else in the console is a mistake.
    page.on("console", lambda m: problems.append(m.text)
            if m.type in ("error", "warning") and "Failed to load resource" not in m.text else None)
    yield page
    context.close()
    assert problems == []


def check_layout(page):
    """Nothing is cut off sideways, and everything to tap is large enough."""
    page.wait_for_load_state("networkidle")
    assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0
    small = page.evaluate("""() => [...document.querySelectorAll(
        "button, select, input, textarea, summary, nav a, a.logo, a.link, a.row, a.button")]
        .filter((e) => e.checkVisibility() && e.getBoundingClientRect().height < 48)
        .map((e) => e.outerHTML)""")
    assert small == []
    broken = page.evaluate("""() => [...document.querySelectorAll("#top span")]
        .filter((e) => e.getBoundingClientRect().height > 40).map((e) => e.textContent)""")
    assert broken == []  # the words in the top bar stay on one line

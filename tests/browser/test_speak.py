"""The mic screen in Google Chrome. The microphone is Chrome's pretend one, which beeps."""

import re
from datetime import date
from types import SimpleNamespace

import pytest
from playwright.sync_api import expect

from app.helpers.errors import AppError
from app.voice.base import VoiceContext, VoiceResult
from app.voice.extracted import ExtractedOrder
from app.voice.fake import EXAMPLE, example_order
from app.voice.gemini import FillError, WhisperGeminiPipeline
from tests.browser.test_screens import SHOP, account, title
from tests.conftest import check_layout

pytestmark = pytest.mark.browser


@pytest.fixture
def speak(page):
    page.context.grant_permissions(["microphone"])
    account(page)
    page.goto("/")
    page.get_by_role("link", name="Speak an order").click()
    title(page, "Speak an order")
    expect(tap_target(page, "Start")).to_be_visible()
    return page


def tap_target(page, name):
    return page.get_by_role("button", name=name, exact=True)


def tap(page, name):
    tap_target(page, name).click()


def speak_an_order(page):
    tap(page, "Start")
    wait_for_time(page, "0:01")
    tap(page, "Stop")
    title(page, "Check the order")


def wait_for_time(page, time):
    expect(page.locator(".time")).to_have_text(time, timeout=8000)


def test_speak_pause_and_stop(speak):
    page = speak
    check_layout(page)
    tap(page, "Start")
    expect(page.get_by_text("Recording", exact=True)).to_be_visible()
    check_layout(page)
    wait_for_time(page, "0:01")
    tap(page, "Pause")
    expect(page.get_by_text("Paused")).to_be_visible()
    time = page.locator(".time").inner_text()
    page.wait_for_timeout(1300)
    expect(page.locator(".time")).to_have_text(time)
    tap(page, "Go on")
    wait_for_time(page, "0:02")
    tap(page, "Stop")
    title(page, "Check the order")
    expect(page.get_by_text("Practice mode")).to_be_visible()
    expect(page.get_by_label("Customer's name")).to_have_value("Ramesh")
    expect(page.get_by_label("Chest")).to_have_value("40")
    page.get_by_text("Everything I heard").click()
    expect(page.locator("blockquote")).to_contain_text("chest 40")
    check_layout(page)


def test_an_unfinished_spoken_order_is_not_replaced_unasked(speak):
    page = speak
    page.goto("/#/check")  # nothing was spoken yet
    title(page, "Speak an order")
    speak_an_order(page)
    page.get_by_label("Chest").fill("41")
    page.get_by_role("link", name="Home").click()
    page.get_by_role("link", name="Speak an order").click()
    tap(page, "Start")
    page.get_by_role("dialog").get_by_role("button", name="Cancel").click()
    page.get_by_role("link", name="Go on with your unfinished spoken order").click()
    expect(page.get_by_label("Chest")).to_have_value("41")
    tap(page, "Start again")
    page.get_by_role("dialog").get_by_role("button", name="Start again").click()
    title(page, "Speak an order")
    speak_an_order(page)
    expect(page.get_by_label("Customer's name")).to_have_value("Suresh")


def test_words_without_a_filled_form(page, app):
    """What the tailor sees when the words were read, but the form could not be filled."""
    app.state.voice = type("WordsOnly", (), {
        "process": lambda *_: VoiceResult(transcript="<b>Ramesh</b>, shirt, chest 40")})()
    page.context.grant_permissions(["microphone"])
    account(page)
    page.goto("/#/speak")
    speak_an_order(page)
    expect(page.get_by_text("could not fill in the form")).to_be_visible()
    expect(page.locator("blockquote")).to_have_text("<b>Ramesh</b>, shirt, chest 40")
    expect(page.get_by_label("Customer's name")).to_have_value("")
    page.reload()
    expect(page.locator("blockquote")).to_be_visible()
    check_layout(page)


def test_filling_again_after_gemini_failed(page, app):
    answers = [FillError("gemini_failed"), FillError("gemini_busy"), example_order(VoiceContext("en", date.today()))]

    def extract(*_):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    app.state.voice = WhisperGeminiPipeline(
        SimpleNamespace(transcribe=lambda *_: (EXAMPLE, "en")), SimpleNamespace(extract=extract))
    page.context.grant_permissions(["microphone"])
    account(page)
    page.goto("/#/speak")
    speak_an_order(page)
    expect(page.get_by_text("The form filler did not answer.")).to_be_visible()
    expect(page.locator("blockquote")).to_contain_text("chest 40")
    check_layout(page)
    tap(page, "Try filling again")
    expect(page.get_by_role("alert")).to_contain_text("The form filler is busy")
    page.get_by_label("Customer's name").fill("Typed")
    tap(page, "Try filling again")
    page.get_by_role("dialog").get_by_role("button", name="Cancel").click()
    expect(page.get_by_label("Customer's name")).to_have_value("Typed")
    tap(page, "Try filling again")
    page.get_by_role("dialog").get_by_role("button", name="Try filling again").click()
    expect(page.get_by_label("Customer's name")).to_have_value("Ramesh")
    expect(page.get_by_label("Chest")).to_have_value("40")
    expect(tap_target(page, "Try filling again")).to_have_count(0)


def test_a_chat_without_an_order(page, app):
    nothing = ExtractedOrder(customer_name=None, name_latin=None, customer_phone=None, delivery_date=None,
                             delivery_words=None, items=[], unplaced=[])
    app.state.voice = type("Chat", (), {
        "process": lambda *_: VoiceResult(transcript="Have some tea", order=nothing)})()
    page.context.grant_permissions(["microphone"])
    account(page)
    page.goto("/#/speak")
    speak_an_order(page)
    expect(page.get_by_text("found no order in your words")).to_be_visible()
    expect(page.locator("blockquote")).to_have_text("Have some tea")


def test_the_language_that_was_found_is_shown(page, app):
    app.state.voice = type("Hindi", (), {
        "process": lambda *_: VoiceResult(transcript="छाती 40", detected_language="hi")})()
    page.context.grant_permissions(["microphone"])
    account(page)
    page.goto("/#/speak")
    speak_an_order(page)
    expect(page.get_by_text("Language heard: Hindi.")).to_be_visible()
    expect(page.get_by_text("Practice mode")).to_have_count(0)
    page.get_by_label("Customer's name").fill("Ramesh")
    expect(page.locator("blockquote")).to_have_text("छाती 40")
    check_layout(page)


def test_a_recording_waits_while_the_voice_reader_loads(speak, app):
    def loading(*_):
        raise AppError(503, "voice_loading", "")
    page, ready = speak, app.state.voice
    app.state.voice = type("Loading", (), {"process": loading})()
    tap(page, "Start")
    wait_for_time(page, "0:01")
    tap(page, "Stop")
    expect(page.get_by_role("alert")).to_contain_text("Voice is still getting ready")
    check_layout(page)
    app.state.voice = ready
    tap(page, "Use this recording")
    title(page, "Check the order")


def test_a_failed_upload_is_sent_again_without_speaking(speak):
    page = speak
    tap(page, "Start")
    wait_for_time(page, "0:01")
    page.context.set_offline(True)
    tap(page, "Stop")
    expect(page.get_by_role("alert")).to_contain_text("No connection")
    check_layout(page)
    page.context.set_offline(False)
    page.get_by_role("link", name="Home").click()  # it even survives a look at another screen
    page.get_by_role("link", name="Speak an order").click()
    expect(page.get_by_text("Your last recording is still here.")).to_be_visible()
    tap(page, "Use this recording")
    title(page, "Check the order")


def test_leaving_the_screen_turns_the_mic_off(speak):
    page = speak
    page.evaluate("""() => {
        const real = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
        navigator.mediaDevices.getUserMedia = async (wish) => (window.mic = await real(wish));
    }""")
    tap(page, "Start")
    wait_for_time(page, "0:01")
    assert page.evaluate("mic.getTracks()[0].readyState") == "live"
    page.get_by_role("link", name="Home").click()
    title(page, "Ravi Tailors")
    assert page.evaluate("mic.getTracks()[0].readyState") == "ended"
    page.get_by_role("link", name="Speak an order").click()
    expect(page.get_by_text("Your last recording is still here.")).to_be_visible()


def test_a_phone_call_keeps_the_part_already_recorded(speak):
    page = speak
    page.evaluate("""() => {
        const real = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
        navigator.mediaDevices.getUserMedia = async (wish) => (window.mic = await real(wish));
    }""")
    tap(page, "Start")
    wait_for_time(page, "0:01")
    page.evaluate("mic.getTracks()[0].dispatchEvent(new Event('mute'))")
    expect(page.get_by_text("The recording stopped by itself")).to_be_visible()
    tap(page, "Use this recording")
    title(page, "Check the order")


def test_time_limit_and_silence(page, app):
    app.state.settings.max_audio_seconds = 2
    app.state.voice = type("Silent", (), {"process": lambda *_: VoiceResult(transcript="")})()
    page.context.grant_permissions(["microphone"])
    account(page)
    page.goto("/#/speak")
    tap(page, "Start")
    expect(page.get_by_text("Less than 15 seconds left.")).to_be_visible()
    expect(page.get_by_text("The time is up.")).to_be_visible()
    tap(page, "Use this recording")
    expect(page.get_by_text("I couldn't hear anything")).to_be_visible()
    expect(tap_target(page, "Start")).to_be_visible()


def test_mic_problems(page):
    account(page)
    page.goto("/#/speak")
    page.evaluate("""() => { navigator.mediaDevices.getUserMedia = async () => {
        throw new DOMException("", window.micProblem ?? "NotAllowedError"); }; }""")
    tap(page, "Start")
    expect(page.get_by_role("alert")).to_contain_text("The microphone is not allowed")
    check_layout(page)
    page.evaluate("window.micProblem = 'NotFoundError'")
    tap(page, "Start")
    expect(page.get_by_role("alert")).to_contain_text("No microphone was found")
    page.get_by_role("link", name="Type instead").click()
    title(page, "New order")


def test_too_short(speak):
    page = speak
    tap(page, "Start")
    tap(page, "Stop")
    expect(page.get_by_role("alert")).to_contain_text("too short")


def test_speaking_in_hindi(page):
    page.context.grant_permissions(["microphone"])
    account(page, {**SHOP, "ui_language": "hi"})
    page.goto("/#/speak")
    for name in ("शुरू करें", "बंद करें"):
        tap(page, name)
        page.wait_for_timeout(1200)
        check_layout(page)
        assert not re.search("[a-z]+[.][a-z_]+", page.locator("main").inner_text())
    title(page, "ऑर्डर जाँचें")

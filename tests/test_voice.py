"""Sending a recording, with the pretend voice reader. No internet, keys or microphone needed."""

import io
import logging
import uuid
from datetime import date

import av
import pytest

from app.helpers.errors import AppError
from app.voice.audio import check_audio
from app.voice.base import VoiceResult
from app.voice.fake import EXAMPLE
from app.voice.limit import VoiceLimiter
from tests.test_auth import PROFILE, code, sign_up


def recording(seconds=2, kind="webm"):
    """A quiet recording, like the ones that phones make."""
    codec, rate, layout = {"webm": ("libopus", 48000, "mono"), "mp4": ("aac", 48000, "mono")}[kind]
    file = io.BytesIO()
    with av.open(file, "w", format=kind) as container:
        stream = container.add_stream(codec, rate=rate, layout=layout)
        size = stream.codec_context.frame_size or 960
        for i in range(int(seconds * rate / size)):
            frame = av.AudioFrame(format="s16", layout=layout, samples=size)
            frame.planes[0].update(bytes(frame.planes[0].buffer_size))
            frame.sample_rate, frame.pts = rate, i * size
            container.mux(stream.encode(frame))
        container.mux(stream.encode(None))
    return file.getvalue()


@pytest.fixture
def tailor(browser):
    sign_up(browser)
    browser.put("/api/profile", json=PROFILE)
    return browser


def send(browser, audio, name="audio"):
    return browser.post("/api/voice/draft", files={name: ("order", audio, "audio/webm")})


@pytest.mark.parametrize("kind", ["webm", "mp4"])
def test_a_recording_gets_the_practice_answer(tailor, supabase, kind):
    response = send(tailor, recording(kind=kind))
    assert response.status_code == 200, response.text
    draft = response.json()
    assert (draft["status"], draft["transcript"], draft["practice"]) == ("ok", EXAMPLE, True)
    assert [item["garment"] for item in draft["items"]] == ["shirt", "pant"]
    assert draft["items"][0]["measurements"][0]["unit"] == "cm"  # this tailor's usual unit
    assert supabase.saves == []


def test_what_the_voice_reader_is_given(app, tailor):
    seen = []

    class Reader:
        def process(self, audio, mime_type, context):
            seen.append((audio, mime_type, context.speech_language))
            return VoiceResult(transcript="  ")

    app.state.voice = Reader()
    audio = recording(kind="mp4")
    assert send(tailor, audio).json()["status"] == "no_speech"
    assert seen == [(audio, "audio/mp4", "auto")]  # the real type, not the one that was claimed


@pytest.mark.parametrize("kind", ["webm", "mp4"])
def test_the_real_length_is_measured(kind):
    mime_type, seconds = check_audio(recording(4, kind), 180)
    assert mime_type == f"audio/{kind}" and seconds == pytest.approx(4, abs=0.2)


def test_limits(app, tailor):
    assert tailor.get("/api/voice/limits").json() == {"max_seconds": 180}
    app.state.settings.max_audio_seconds = 2
    response = send(tailor, recording(8))
    assert (response.status_code, code(response)) == (422, "audio_too_long")
    assert send(tailor, recording(4)).is_success  # a phone that stopped a little late

    app.state.settings.max_audio_mb = 1
    for size in (1024 * 1024 + 1, 1024 * 1024 * 2):
        response = send(tailor, b"x" * size)
        assert (response.status_code, code(response)) == (413, "audio_too_large")

    app.state.settings.voice_daily_limit = 1  # the good one above was the first
    response = send(tailor, recording())
    assert (response.status_code, code(response)) == (429, "voice_limit")


def test_daily_limit_is_for_each_tailor_and_day():
    limiter, one, other = VoiceLimiter(), uuid.uuid4(), uuid.uuid4()
    monday, tuesday = date(2026, 12, 28), date(2026, 12, 29)
    limiter.use(one, monday, 1)
    with pytest.raises(AppError):
        limiter.use(one, monday, 1)
    limiter.use(other, monday, 1)
    limiter.use(one, tuesday, 1)


@pytest.mark.parametrize("audio", [
    b"", b"not a recording", b"\x1a\x45\xdf\xa3 broken", b"\x00\x00\x00\x18ftypmp42 broken",
    b"#EXTM3U\nfile:///etc/passwd", b"ffconcat version 1.0\nfile /etc/passwd",
])
def test_files_that_are_not_recordings(tailor, audio):
    response = send(tailor, audio)
    assert (response.status_code, code(response)) == (422, "bad_audio")


def test_a_recording_that_was_cut_off_still_works(tailor):
    audio = recording(6)
    assert send(tailor, audio[:len(audio) * 2 // 3]).is_success


def test_wrong_forms(tailor):
    assert code(send(tailor, recording(), name="other")) == "bad_audio"
    assert code(tailor.post("/api/voice/draft", json={"audio": "x"})) == "bad_audio"
    assert code(tailor.post("/api/voice/draft", content=iter([b"x"]))) == "bad_audio"  # size not known


def test_visitors_and_unbuilt_readers(app, browser, tailor, new_browser):
    assert code(send(new_browser(), recording())) == "not_logged_in"
    app.state.voice = None
    response = send(tailor, recording())
    assert (response.status_code, code(response)) == (503, "voice_not_ready")


def test_words_are_never_logged(tailor, caplog):
    caplog.set_level(logging.INFO, logger="tailortalk")
    send(tailor, recording())
    assert "voice pipeline=fake" in caplog.text
    assert "Ramesh" not in caplog.text and "chest" not in caplog.text

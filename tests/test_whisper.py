"""Voice to text. Most tests use a pretend model. Those marked "whisper" use the real one."""

import re
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.config import Settings
from app.helpers.errors import AppError
from app.routers.voice import make_pipeline
from app.voice import whisper_stt
from app.voice.audio import RATE, check_audio, decode
from app.voice.whisper_stt import HINTS, Transcriber, WordsOnlyPipeline
from tests.test_auth import code
from tests.test_voice import recording, send, tailor  # noqa: F401

SPEECH = Path(__file__).parent / "speech"  # spoken by a computer voice, with made-up names


class PretendModel:
    supported_languages = ["en", "hi"]

    def __init__(self, words=(" Ramesh, shirt,", " chest 40. ")):
        self.words = words
        self.asked = []
        self.now = self.most = 0

    def transcribe(self, sound, **options):
        self.asked.append((sound, options))

        def segments():  # like the real one, it works only while it is being read
            self.now += 1
            self.most = max(self.most, self.now)
            time.sleep(0.02)
            yield from (SimpleNamespace(text=text) for text in self.words)
            self.now -= 1
        return segments(), SimpleNamespace()

    def detect_language(self, sound, vad_filter):
        return "en", 0.9, []


def reader(load):
    return Transcriber("turbo", "cpu", "int8", load=lambda *_: load())


def wait_until(ready):
    deadline = time.monotonic() + 5
    while not ready():
        assert time.monotonic() < deadline
        time.sleep(0.005)


def loaded(model):
    transcriber = reader(lambda: model)
    transcriber.start()
    wait_until(lambda: transcriber._model)
    return transcriber


@pytest.mark.parametrize("kind", ["webm", "mp4"])
def test_sound_is_prepared_for_whisper(kind):
    sound = decode(recording(3, kind))
    assert sound.dtype == np.float32
    assert len(sound) / RATE == pytest.approx(3, abs=0.2)


def test_words_and_options():
    model = PretendModel()
    assert loaded(model).transcribe(recording(), "hi") == ("Ramesh, shirt, chest 40.", "hi")
    sound, options = model.asked[0]
    assert isinstance(sound, np.ndarray)  # never the file itself
    assert options == {"task": "transcribe", "language": "hi", "beam_size": 5, "vad_filter": True,
                       "hotwords": HINTS["hi"],
                       "condition_on_previous_text": False}


@pytest.mark.parametrize("language", ["auto", "xx"])
def test_the_language_is_found_when_none_was_chosen(language):
    model = PretendModel()
    assert loaded(model).transcribe(recording(), language)[1] == "en"
    assert model.asked[0][1]["language"] == "en" and model.asked[0][1]["hotwords"] == HINTS["en"]


def test_hints_hold_no_numbers():
    """Whisper could write them down although nobody said them."""
    assert not re.search(r"\d", "".join(HINTS.values()))


def test_one_recording_at_a_time(monkeypatch):
    model = PretendModel()
    transcriber = loaded(model)
    audio = recording()
    threads = [threading.Thread(target=transcriber.transcribe, args=(audio, "en")) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert (len(model.asked), model.most) == (4, 1)

    monkeypatch.setattr(whisper_stt, "LONGEST_WAIT", 0.01)
    with transcriber._reading, pytest.raises(AppError, match="voice_busy"):
        transcriber.transcribe(audio, "en")


def test_the_app_while_the_model_loads(app, tailor):  # noqa: F811
    may_load = threading.Event()
    transcriber = reader(lambda: may_load.wait(5) and PretendModel())
    app.state.voice = WordsOnlyPipeline(transcriber)
    app.state.settings.voice_daily_limit = 1
    app.state.voice.start()
    for _ in range(2):  # and it does not use up the daily limit
        assert code(send(tailor, recording())) == "voice_loading"
    may_load.set()
    wait_until(lambda: transcriber._model)
    draft = send(tailor, recording()).json()
    assert (draft["status"], draft["transcript"]) == ("transcript_only", "Ramesh, shirt, chest 40.")
    assert (draft["practice"], draft["items"], draft["detected_language"]) == (False, [], "en")


def test_a_failed_load_is_tried_again(caplog):
    answers = [OSError("no internet"), PretendModel()]

    def load():
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    transcriber = reader(load)
    transcriber.start()
    wait_until(lambda: transcriber._failed and not transcriber._loading.locked())
    assert "did not load (OSError)" in caplog.text
    with pytest.raises(AppError, match="voice_not_ready"):
        transcriber.transcribe(recording(), "en")
    wait_until(lambda: transcriber._model)
    assert transcriber.transcribe(recording(), "en")[0]


def test_nobody_spoke(app, tailor):  # noqa: F811
    app.state.voice = WordsOnlyPipeline(loaded(PretendModel(words=())))
    assert send(tailor, recording()).json()["status"] == "no_speech"


def settings(way):
    return Settings(_env_file=None, supabase_url="http://test", supabase_publishable_key="k",
                    voice_pipeline=way)


def test_only_the_whisper_way_uses_whisper():
    assert isinstance(make_pipeline(settings("whisper")), WordsOnlyPipeline)
    assert not isinstance(make_pipeline(settings("fake")), WordsOnlyPipeline)


# With the real model


@pytest.fixture(scope="module")
def whisper():
    pipeline = make_pipeline(settings("whisper"))
    pipeline._transcriber._loading.acquire()
    pipeline._transcriber._get_ready()  # waits, and downloads it the first time
    return pipeline._transcriber


@pytest.mark.whisper
@pytest.mark.parametrize("language", ["en", "auto"])
def test_a_spoken_english_order(whisper, language):
    audio = (SPEECH / "order_en.webm").read_bytes()
    check_audio(audio, 180)
    words, found = whisper.transcribe(audio, language)
    assert found == "en"
    assert re.findall(r"\d+", words) == ["40", "29", "24", "34", "40"], words


@pytest.mark.whisper
def test_words_in_noise(whisper):
    """Without the hint, this one gives "sleep 24" and "net 15"."""
    words, _ = whisper.transcribe((SPEECH / "noisy_en.webm").read_bytes(), "en")
    for size in ("chest 40", "length 29", "shoulder 18", "sleeve 24", "neck 15"):
        assert size in words.lower(), words


@pytest.mark.whisper
def test_the_hint_is_not_written_down(whisper):
    words, _ = whisper.transcribe((SPEECH / "chat_en.webm").read_bytes(), "en")
    assert "train" in words
    assert not re.search("shirt|pant|chest|sleeve|waist|tailor", words, re.I), words


@pytest.mark.whisper
def test_a_spoken_hindi_order(whisper):
    words, found = whisper.transcribe((SPEECH / "order_hi.webm").read_bytes(), "hi")
    assert found == "hi" and re.search("[\u0900-\u097f]", words), words


@pytest.mark.whisper
@pytest.mark.parametrize("language", ["en", "hi", "auto"])
def test_silence_gives_no_words(whisper, language):
    assert whisper.transcribe(recording(8), language)[0] == ""

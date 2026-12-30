"""Turns a recording into words with Whisper, on this computer. The recording is not sent anywhere.

The model is large. It is downloaded once, the first time, and is loaded beside the app, so that
login and typing work meanwhile.
"""

import logging
import threading

import av
import numpy as np

from app.helpers.errors import AppError
from app.voice.audio import sound_of
from app.voice.base import VoiceContext, VoiceResult

log = logging.getLogger("tailortalk")

RATE = 16_000  # the sound that Whisper was trained on
LONGEST_WAIT = 60  # seconds that a recording waits for the ones before it

# Tells Whisper what it will hear, so that "sleeve" does not become "sleep". Written as a sentence on
# purpose: in tries, a plain list of words turned the name Suresh into "Shirt". Never put a number or a
# name here, because Whisper could write it down although nobody said it.
HINTS = {
    "en": "The tailor reads out the shirt's chest, length, shoulder, sleeve, neck, collar and cuff, "
          "then the pant's waist, hip, length, thigh, knee, bottom and inseam.",
    "hi": "दर्ज़ी शर्ट की छाती, लंबाई, कंधा, बाजू और गला बोलता है, फिर पैंट की कमर, हिप, लंबाई, जाँघ, घुटना और मोहरी।",
}


def load_model(name: str, device: str, compute_type: str):
    from faster_whisper import WhisperModel  # slow to load, and not needed in practice mode

    return WhisperModel(name, device=device, compute_type=compute_type)


def decode(audio: bytes) -> np.ndarray:
    """The sound as numbers from -1 to 1. Whisper is never given the file itself: it would guess the
    kind of file, and some kinds can read other files."""
    resampler = av.AudioResampler(format="s16", layout="mono", rate=RATE)
    parts = []
    for frame in sound_of(audio):
        frame.pts = None  # a pause leaves a gap in the times, which does not matter here
        parts += resampler.resample(frame)
    parts += resampler.resample(None)
    return np.concatenate([part.to_ndarray()[0] for part in parts]).astype(np.float32) / 32768


class Transcriber:
    def __init__(self, name: str, device: str, compute_type: str, load=load_model):
        self._load = lambda: load(name, device, compute_type)
        self._name = name
        self._model = None
        self._failed = False
        self._loading = threading.Lock()
        self._reading = threading.Lock()  # one recording at a time, so that the app stays fast

    def start(self) -> None:
        """Begins to load the model, unless that is already going on. Does not wait for it."""
        if self._loading.acquire(blocking=False):
            threading.Thread(target=self._get_ready, daemon=True).start()

    def _get_ready(self) -> None:
        try:
            if self._model is None:
                log.info("whisper model=%s is loading. The first time, it is downloaded, which can take long.", self._name)
                self._model = self._load()
                log.info("whisper model=%s is ready", self._name)
            self._failed = False
        except Exception as error:
            self._failed = True
            log.error("whisper model=%s did not load (%s). Check the internet, and the WHISPER_ lines "
                      "in .env. The next recording tries again.", self._name, type(error).__name__)
        finally:
            self._loading.release()

    def _ready_model(self):
        if self._model is None:
            failed = self._failed
            self.start()
            if failed:
                raise AppError(503, "voice_not_ready", "The voice reader could not be loaded.")
            raise AppError(503, "voice_loading", "The voice reader is still loading. Try again soon.")
        return self._model

    def transcribe(self, audio: bytes, language: str) -> tuple[str, str | None]:
        """(words, language). The words are empty when nobody spoke."""
        model = self._ready_model()
        sound = decode(audio)
        if not self._reading.acquire(timeout=LONGEST_WAIT):
            raise AppError(503, "voice_busy", "Other recordings are being read. Try again soon.")
        try:
            if language not in model.supported_languages:  # "auto". The hint needs the language first
                language, *_ = model.detect_language(sound, vad_filter=True)
            segments, _ = model.transcribe(
                sound,
                task="transcribe",  # never translate
                language=language,
                hotwords=HINTS.get(language),
                beam_size=5,
                vad_filter=True,  # leaves out silence, where Whisper can invent words
                condition_on_previous_text=False,
            )
            words = " ".join(segment.text.strip() for segment in segments)  # the reading happens here
        finally:
            self._reading.release()
        return words.strip(), language


class WordsOnlyPipeline:
    """Gives the words, and leaves the form for the tailor to fill in."""

    def __init__(self, transcriber: Transcriber):
        self._transcriber = transcriber

    def start(self) -> None:
        self._transcriber.start()

    def process(self, audio: bytes, mime_type: str, context: VoiceContext) -> VoiceResult:
        words, language = self._transcriber.transcribe(audio, context.speech_language)
        return VoiceResult(transcript=words, detected_language=language)

    def fill(self, transcript: str, context: VoiceContext) -> VoiceResult:
        return VoiceResult(transcript=transcript)

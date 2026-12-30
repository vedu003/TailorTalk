"""Turns the words of an order into fields, with Google's Gemini. Only the words are sent, never the
recording, and Google is asked not to store them. If it fails, the words are still shown."""

import logging
import time
from datetime import date

from app.voice.base import VoiceContext, VoiceResult
from app.voice.extracted import ExtractedOrder
from app.voice.prompt import INSTRUCTIONS, background, marked
from app.voice.whisper_stt import Transcriber

log = logging.getLogger("tailortalk")

TIME_LIMIT = 30  # seconds for each try
TRIES = 2
PAUSE = 1  # second before trying again, because Google is often busy only for a moment
BUSY = 429  # too many requests


class FillError(Exception):
    """code: "gemini_busy" when trying again in a minute may help, else "gemini_failed"."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def make_client(api_key: str):
    from google import genai  # slow to load, and not needed in the other ways

    # Trying again is decided below, not by the package: it would try five times.
    return genai.Client(api_key=api_key, http_options={"retry_options": {"attempts": 1}})


class Extractor:
    def __init__(self, client, model: str):
        self._client = client
        self._model = model

    def extract(self, transcript: str, today: date) -> ExtractedOrder:
        for attempt in range(1, TRIES + 1):
            started = time.perf_counter()
            try:
                answer = self._client.interactions.create(
                    model=self._model,
                    system_instruction=INSTRUCTIONS,
                    input=[{"type": "text", "text": background(today)},
                           {"type": "text", "text": marked(transcript)}],
                    response_format={"type": "text", "mime_type": "application/json",
                                     "schema": ExtractedOrder.model_json_schema()},
                    store=False,  # otherwise Google keeps the words
                    timeout=TIME_LIMIT,
                )
                order = ExtractedOrder.model_validate_json(answer.output_text or "")
            except Exception as error:  # whatever it is, the tailor must still get the words
                status = getattr(error, "status_code", None)
                # The error's own text is not logged: it could hold the words.
                log.warning("gemini model=%s try=%d failed type=%s status=%s", self._model, attempt,
                            type(error).__name__, status)
                if status == BUSY:
                    raise FillError("gemini_busy") from None
                if status is not None and status < 500:
                    break  # such as a wrong key. The same request would fail again
                if attempt < TRIES:
                    time.sleep(PAUSE)
            else:
                log.info("gemini model=%s took=%.1fs", self._model, time.perf_counter() - started)
                return order
        raise FillError("gemini_failed")


class WhisperGeminiPipeline:
    """Whisper makes the words, on this computer. Gemini puts them in the form."""

    def __init__(self, transcriber: Transcriber, extractor: Extractor):
        self._transcriber = transcriber
        self._extractor = extractor

    def start(self) -> None:
        self._transcriber.start()

    def process(self, audio: bytes, mime_type: str, context: VoiceContext) -> VoiceResult:
        words, language = self._transcriber.transcribe(audio, context.speech_language)
        if not words:
            return VoiceResult(transcript="", detected_language=language)
        return self.fill(words, context, language)

    def fill(self, transcript: str, context: VoiceContext, language: str | None = None) -> VoiceResult:
        order, problem = None, None
        try:
            order = self._extractor.extract(transcript, context.today)
        except FillError as error:
            problem = error.code
        return VoiceResult(transcript=transcript, detected_language=language, order=order,
                           error_code=problem)

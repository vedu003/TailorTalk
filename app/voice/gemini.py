"""Turns an order into fields, with Google's Gemini. There are two ways, to compare: from the words
that Whisper heard, or from the recording itself. Google is asked not to store either."""

import base64
import logging
import time
from datetime import date
from typing import TypeVar

from pydantic import BaseModel

from app.helpers.errors import AppError
from app.voice.audio import as_flac, decode, has_speech
from app.voice.base import VoiceContext, VoiceResult
from app.voice.extracted import ExtractedOrder, HeardOrder
from app.voice.prompt import INSTRUCTIONS, LISTEN, background, marked, usual_language
from app.voice.whisper_stt import Transcriber

log = logging.getLogger("tailortalk")

TIME_LIMIT = 30  # seconds for each try
TRIES = 2
PAUSE = 1  # second before trying again, because Google is often busy only for a moment
BUSY = 429  # too many requests

Shape = TypeVar("Shape", bound=BaseModel)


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
        """From words."""
        return self._ask(INSTRUCTIONS, marked(transcript), ExtractedOrder, today)

    def listen(self, sound: bytes, language: str, today: date) -> HeardOrder:
        """From a recording, as FLAC. language is "auto" or a code."""
        recording = {"type": "audio", "mime_type": "audio/flac", "data": base64.b64encode(sound).decode()}
        return self._ask(LISTEN + INSTRUCTIONS, recording, HeardOrder, today, usual_language(language))

    def _ask(self, instructions: str, order: str | dict, shape: type[Shape], today: date, *more: str) -> Shape:
        parts = [{"type": "text", "text": text} for text in (background(today), *more) if text]
        parts.append(order if isinstance(order, dict) else {"type": "text", "text": order})
        for attempt in range(1, TRIES + 1):
            started = time.perf_counter()
            try:
                answer = self._client.interactions.create(
                    model=self._model,
                    system_instruction=instructions,
                    input=parts,
                    response_format={"type": "text", "mime_type": "application/json",
                                     "schema": shape.model_json_schema()},
                    store=False,  # otherwise Google keeps what is sent
                    timeout=TIME_LIMIT,
                )
                result = shape.model_validate_json(answer.output_text or "")
            except Exception as error:  # whatever it is, the tailor must lose nothing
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
                return result
        raise FillError("gemini_failed")


class GeminiFiller:
    """What both ways share: filling the form from words."""

    def __init__(self, extractor: Extractor):
        self._extractor = extractor

    def fill(self, transcript: str, context: VoiceContext, language: str | None = None) -> VoiceResult:
        order, problem = None, None
        try:
            order = self._extractor.extract(transcript, context.today)
        except FillError as error:
            problem = error.code
        return VoiceResult(transcript=transcript, detected_language=language, order=order,
                           error_code=problem)


class WhisperGeminiPipeline(GeminiFiller):
    """Whisper makes the words, on this computer. Gemini puts them in the form."""

    def __init__(self, transcriber: Transcriber, extractor: Extractor):
        super().__init__(extractor)
        self._transcriber = transcriber

    def start(self) -> None:
        self._transcriber.start()

    def process(self, audio: bytes, mime_type: str, context: VoiceContext) -> VoiceResult:
        words, language = self._transcriber.transcribe(audio, context.speech_language)
        if not words:
            return VoiceResult(transcript="", detected_language=language)
        return self.fill(words, context, language)


class GeminiAudioPipeline(GeminiFiller):
    """Gemini listens to the recording itself. The tailor's voice is sent to Google."""

    def start(self) -> None:
        pass  # nothing to load

    def process(self, audio: bytes, mime_type: str, context: VoiceContext) -> VoiceResult:
        sound = decode(audio)
        if not has_speech(sound):  # silence is not sent: it costs money, and an AI can invent words
            return VoiceResult(transcript="")
        try:
            heard = self._extractor.listen(as_flac(sound), context.speech_language, context.today)
        except FillError as error:
            # There are no words to show. With an error, the page keeps the recording.
            raise AppError(503, error.code, "Gemini could not read the recording.") from None
        return VoiceResult(transcript=heard.transcript, detected_language=heard.language_code(),
                           order=heard.order)

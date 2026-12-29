"""What every way of reading a recording looks like, so that they can be swapped and compared."""

from dataclasses import dataclass
from datetime import date
from typing import Protocol

from app.voice.extracted import ExtractedOrder


@dataclass(frozen=True)
class VoiceContext:
    speech_language: str  # "auto" or a language code
    today: date           # in the tailor's own time zone


@dataclass(frozen=True)
class VoiceResult:
    transcript: str  # empty when nobody spoke
    detected_language: str | None = None
    order: ExtractedOrder | None = None  # None when the words could not be turned into fields
    practice: bool = False  # True when these are example words, not what the tailor said


class VoicePipeline(Protocol):
    def process(self, audio: bytes, mime_type: str, context: VoiceContext) -> VoiceResult: ...

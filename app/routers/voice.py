"""Voice: a recording in, a filled draft out. Saves nothing, neither the recording nor the words."""

import logging
import time
from collections.abc import Callable

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool

from app.core.auth import CurrentTailor, Tailor
from app.core.config import Settings
from app.database.models import Profile, VoiceDraft, VoiceLimits, VoiceWords
from app.helpers.errors import AppError
from app.helpers.uploads import read_file
from app.routers.orders import today_in
from app.routers.profile import load_profile
from app.voice.audio import check_audio
from app.voice.base import VoiceContext, VoiceResult
from app.voice.draft import make_draft
from app.voice.fake import FakePipeline
from app.voice.gemini import Extractor, GeminiAudioPipeline, WhisperGeminiPipeline, make_client
from app.voice.whisper_stt import Transcriber, WordsOnlyPipeline

router = APIRouter(prefix="/api/voice", tags=["voice"])
log = logging.getLogger("tailortalk")

UPLOAD = {"requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
    "type": "object", "required": ["audio"],
    "properties": {"audio": {"type": "string", "format": "binary"}}}}}}}


def make_pipeline(settings: Settings):
    if settings.voice_pipeline == "fake":
        return FakePipeline()
    if settings.voice_pipeline == "gemini_audio":
        return GeminiAudioPipeline(make_extractor(settings))
    transcriber = Transcriber(
        settings.whisper_model, settings.whisper_device, settings.whisper_compute_type)
    if settings.voice_pipeline == "whisper":
        return WordsOnlyPipeline(transcriber)
    return WhisperGeminiPipeline(transcriber, make_extractor(settings))


def make_extractor(settings: Settings) -> Extractor:
    return Extractor(make_client(settings.gemini_api_key.get_secret_value()), settings.gemini_model)


@router.get("/limits")
def limits(request: Request, tailor: CurrentTailor) -> VoiceLimits:
    return VoiceLimits(max_seconds=request.app.state.settings.max_audio_seconds)


def make_answer(state, tailor: Tailor, read: Callable[[VoiceContext], VoiceResult],
                profile: Profile, seconds: float = 0) -> VoiceDraft:
    """read: how to get from a recording, or from words, to what was understood."""
    context = VoiceContext(speech_language=profile.speech_language, today=today_in(profile.timezone))
    state.voice_limiter.use(tailor.id, context.today, state.settings.voice_daily_limit)
    started = time.perf_counter()
    try:
        result = read(context)
    except AppError:
        state.voice_limiter.give_back(tailor.id, context.today)
        raise
    answer = make_draft(result, profile.default_unit, context.today)
    log.info("voice pipeline=%s audio=%.0fs took=%.1fs status=%s", state.settings.voice_pipeline,
             seconds, time.perf_counter() - started, answer.status)
    return answer


def read_order(request: Request, tailor: Tailor, audio: bytes) -> VoiceDraft:
    state = request.app.state
    voice = state.voice
    profile = load_profile(tailor)
    mime_type, seconds = check_audio(audio, state.settings.max_audio_seconds)
    return make_answer(state, tailor, lambda context: voice.process(audio, mime_type, context),
                       profile, seconds)


@router.post("/draft", openapi_extra=UPLOAD)
async def draft(request: Request, tailor: CurrentTailor) -> VoiceDraft:
    audio = await read_file(request, "audio", request.app.state.settings.max_audio_mb)
    # Slow work runs beside the app, so that other tailors' pages stay fast.
    return await run_in_threadpool(read_order, request, tailor, audio)


@router.post("/extract")
def extract(words: VoiceWords, request: Request, tailor: CurrentTailor) -> VoiceDraft:
    """Fills the form from words that were heard before, when Gemini failed the first time."""
    voice = request.app.state.voice
    return make_answer(request.app.state, tailor,
                       lambda context: voice.fill(words.transcript, context), load_profile(tailor))

"""Voice: a recording in, a filled draft out. Saves nothing, neither the recording nor the words."""

import logging
import time

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from app.core.auth import CurrentTailor, Tailor
from app.core.config import Settings
from app.database.models import VoiceDraft, VoiceLimits
from app.helpers.errors import AppError
from app.routers.orders import today_in
from app.routers.profile import load_profile
from app.voice.audio import check_audio
from app.voice.base import VoiceContext
from app.voice.draft import make_draft
from app.voice.fake import FakePipeline

router = APIRouter(prefix="/api/voice", tags=["voice"])
log = logging.getLogger("tailortalk")

FORM_EXTRA = 10_000  # bytes that a form adds around its file
UPLOAD = {"requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
    "type": "object", "required": ["audio"],
    "properties": {"audio": {"type": "string", "format": "binary"}}}}}}}


def make_pipeline(settings: Settings):
    """The real ones come in later steps. Until then, only "fake" works."""
    return FakePipeline() if settings.voice_pipeline == "fake" else None


@router.get("/limits")
def limits(request: Request, tailor: CurrentTailor) -> VoiceLimits:
    return VoiceLimits(max_seconds=request.app.state.settings.max_audio_seconds)


async def read_audio(request: Request, max_mb: int) -> bytes:
    """Reads the file named "audio". FastAPI's own way would first take in a file of any size, even
    from a visitor who is not logged in."""
    too_large = AppError(413, "audio_too_large", "This recording is too large.")
    max_bytes = max_mb * 1024 * 1024
    length = request.headers.get("Content-Length", "")
    if not length.isdecimal():
        raise AppError(411, "bad_audio", "The size of the recording is not known.")
    if int(length) > max_bytes + FORM_EXTRA:
        raise too_large
    async with request.form(max_files=1, max_fields=1) as form:
        file = form.get("audio")
        if not isinstance(file, UploadFile):
            raise AppError(422, "bad_audio", "Send one file named audio.")
        audio = await file.read()
    if len(audio) > max_bytes:
        raise too_large
    return audio


def read_order(request: Request, tailor: Tailor, audio: bytes) -> VoiceDraft:
    state = request.app.state
    if state.voice is None:
        raise AppError(503, "voice_not_ready", "This way of reading voice is not built yet.")
    profile = load_profile(tailor)
    mime_type, seconds = check_audio(audio, state.settings.max_audio_seconds)
    context = VoiceContext(speech_language=profile.speech_language, today=today_in(profile.timezone))
    state.voice_limiter.use(tailor.id, context.today, state.settings.voice_daily_limit)
    started = time.perf_counter()
    result = state.voice.process(audio, mime_type, context)
    answer = make_draft(result, profile.default_unit, context.today)
    log.info("voice pipeline=%s audio=%.0fs took=%.1fs status=%s", state.settings.voice_pipeline,
             seconds, time.perf_counter() - started, answer.status)
    return answer


@router.post("/draft", openapi_extra=UPLOAD)
async def draft(request: Request, tailor: CurrentTailor) -> VoiceDraft:
    audio = await read_audio(request, request.app.state.settings.max_audio_mb)
    # Slow work runs beside the app, so that other tailors' pages stay fast.
    return await run_in_threadpool(read_order, request, tailor, audio)

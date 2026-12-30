"""Checks a recording before it is used. It stays in memory and is never saved."""

import io
from collections.abc import Iterator

import av

from app.helpers.errors import AppError

EXTRA_SECONDS = 5  # the page stops at the limit, but a little late on a slow phone


def bad_audio() -> AppError:
    return AppError(422, "bad_audio", "This recording cannot be read.")


def find_type(audio: bytes) -> tuple[str, str]:
    """(reader, mime type), from the first bytes. The type that the browser names is not trusted.

    Only the two kinds that phones record are accepted. Some others can point to more files.
    """
    if audio.startswith(b"\x1a\x45\xdf\xa3"):
        return "matroska", "audio/webm"
    if audio[4:8] == b"ftyp":
        return "mp4", "audio/mp4"
    raise bad_audio()


def sound_of(audio: bytes) -> Iterator[av.AudioFrame]:
    """The sound, piece by piece. Damaged moments are left out, such as the end of an interrupted
    recording. Refuses a file with no sound at all."""
    reader, _ = find_type(audio)
    found = False
    try:
        with av.open(io.BytesIO(audio), format=reader) as container:
            if not container.streams.audio:
                raise bad_audio()
            for packet in container.demux(container.streams.audio[0]):
                try:
                    frames = packet.decode()
                except av.error.InvalidDataError:
                    continue
                for frame in frames:
                    found = True
                    yield frame
    except av.error.FFmpegError:
        pass  # it ends here. What came before is still good
    if not found:
        raise bad_audio()


def check_audio(audio: bytes, max_seconds: int) -> tuple[str, float]:
    """Gives (mime type, real length in seconds). Recordings often do not say their own length, or
    could say it wrongly, so the sound itself is measured. Reading stops soon after the limit."""
    _, mime_type = find_type(audio)
    seconds = 0.0
    for frame in sound_of(audio):
        seconds += frame.samples / frame.sample_rate
        if seconds > max_seconds + EXTRA_SECONDS:
            raise AppError(422, "audio_too_long", "This recording is too long.")
    return mime_type, seconds

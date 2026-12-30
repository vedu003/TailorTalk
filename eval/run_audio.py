"""Measures how often voice gets sizes right: python -m eval.run_audio --pipeline whisper_gemini

Put recordings (m4a, mp4 or webm) in eval/audio/, each with a .json file of the same name that says
what was really spoken. README explains how. Use made-up names: the words go to Google, and with
gemini_audio the recording too.
"""

import argparse
import json
import sys
import time
from collections import defaultdict
from datetime import date
from pathlib import Path

from app.core.config import SettingsError, load_settings
from app.helpers.errors import AppError
from app.routers.voice import make_pipeline
from app.voice.audio import check_audio
from app.voice.base import VoiceContext
from app.voice.draft import make_draft
from app.voice.gemini import FillError
from eval.compare import Score, score_sizes
from eval.run_text import patiently

KINDS = {".webm", ".m4a", ".mp4"}


def read_once(pipeline, audio: bytes, mime_type: str, context: VoiceContext):
    """Waits while the voice model loads. Raises FillError when Gemini was busy."""
    while True:
        try:
            result = pipeline.process(audio, mime_type, context)
        except AppError as error:
            if error.code == "voice_loading":
                time.sleep(1)
                continue
            if error.code.startswith("gemini"):
                raise FillError(error.code) from None
            raise
        if result.error_code:
            raise FillError(result.error_code)
        return result


def main() -> int:
    options = argparse.ArgumentParser(description="Measures how often voice gets sizes right.")
    options.add_argument("--pipeline", choices=["whisper_gemini", "gemini_audio"], required=True)
    options.add_argument("--folder", type=Path, default=Path(__file__).parent / "audio")
    chosen = options.parse_args()
    files = sorted(file for file in chosen.folder.glob("*") if file.suffix.lower() in KINDS
                   and file.with_suffix(".json").exists())
    if not files:
        sys.exit(f"No recordings with a .json file beside them in {chosen.folder}")
    try:
        settings = load_settings().model_copy(update={"voice_pipeline": chosen.pipeline})
    except SettingsError as error:
        sys.exit(str(error))
    if settings.gemini_api_key is None:
        sys.exit("Put GEMINI_API_KEY in .env first.")

    pipeline = make_pipeline(settings)
    pipeline.start()
    scores, seconds, unanswered = defaultdict(Score), [], []
    for file in files:
        said = json.loads(file.with_suffix(".json").read_text(encoding="utf-8"))
        audio, today = file.read_bytes(), date.today()
        mime_type, _ = check_audio(audio, settings.max_audio_seconds)
        context = VoiceContext(speech_language=said["language"], today=today)
        started = [0.0]

        def read():
            started[0] = time.perf_counter()
            return read_once(pipeline, audio, mime_type, context)

        try:
            result = patiently(read)
        except FillError:
            unanswered.append(file.name)
            continue
        seconds.append(time.perf_counter() - started[0])
        score = score_sizes(said["items"], make_draft(result, said["unit"], today), said["unit"])
        scores[said["language"]].add(score)
        print(f"{file.name}: {score.correct} of {score.spoken} right, {seconds[-1]:.0f} s\n   heard: {result.transcript}", flush=True)

    total = Score()
    for score in list(scores.values()):
        total.add(score)
    print(f"\n{chosen.pipeline}\nWRONG WITHOUT A WARNING: {len(total.unflagged)}",
          *[f"   {one}" for one in total.unflagged], sep="\n")
    print(f"Wrong, with a warning: {len(total.flagged)}", *[f"   {one}" for one in total.flagged], sep="\n")
    print(f"Spoken, but left empty: {len(total.empty)}", *[f"   {one}" for one in total.empty], sep="\n")
    print(f"\n{'language':10}{'sizes':>7}{'correct':>9}{'empty':>7}{'warned':>8}{'not warned':>12}")
    for name, one in [*sorted(scores.items()), ("all", total)]:
        print(f"{name:10}{one.spoken:7}{one.correct:9}{len(one.empty):7}{len(one.flagged):8}{len(one.unflagged):12}")
    if seconds:
        print(f"\nSeconds for each recording: {sum(seconds) / len(seconds):.0f} on average, {max(seconds):.0f} at most")
    if unanswered:
        print("Gemini did not answer for:", ", ".join(unanswered))
    return 0


if __name__ == "__main__":
    sys.exit(main())

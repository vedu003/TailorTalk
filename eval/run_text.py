"""Sends the text examples to the real Gemini and says which are right: python -m eval.run_text"""

import json
import sys
import time
from datetime import date
from pathlib import Path

from app.core.config import SettingsError, load_settings
from app.routers.voice import make_extractor
from app.voice.base import VoiceResult
from app.voice.draft import make_draft
from app.voice.gemini import FillError
from eval.compare import mistakes

CASES = Path(__file__).with_name("text_cases.json")
WAITS = 3  # times to wait when the free plan's limit is reached
WAIT = 25  # seconds


def patiently(ask):
    """Google's free plan allows only some requests a minute, and is sometimes busy."""
    for _ in range(WAITS):
        try:
            return ask()
        except FillError:
            print(f"   ... Gemini is busy, waiting {WAIT} seconds", flush=True)
            time.sleep(WAIT)
    return ask()


def main() -> int:
    try:
        settings = load_settings()
    except SettingsError as error:
        sys.exit(str(error))
    if settings.gemini_api_key is None:
        sys.exit("Put GEMINI_API_KEY in .env first.")
    extractor = make_extractor(settings)
    examples = json.loads(CASES.read_text(encoding="utf-8"))
    today, unit = date.fromisoformat(examples["today"]), examples["unit"]
    right, unanswered = 0, 0
    for case in examples["cases"]:
        try:
            order = patiently(lambda: extractor.extract(case["words"], today))
        except FillError:
            unanswered += 1
            print(f"??   {case['id']}: Gemini did not answer")
            continue
        wrong = mistakes(case, make_draft(VoiceResult(case["words"], order=order), unit, today), unit)
        right += not wrong
        print(f"{'BAD ' if wrong else 'ok  '} {case['id']}", *[f"       {one}" for one in wrong], sep="\n", flush=True)
    total = len(examples["cases"])
    print(f"\n{right} of {total} right with {settings.gemini_model}"
          + (f", {unanswered} without an answer" if unanswered else ""))
    return 0 if right == total else 1


if __name__ == "__main__":
    sys.exit(main())

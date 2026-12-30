"""Reads the app's settings from the .env file and checks them at start-up."""

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"  # in the project's main folder


class Settings(BaseSettings):
    # env_ignore_empty: "SUPABASE_URL=" with nothing after it counts as missing.
    model_config = SettingsConfigDict(
        env_file=ENV_FILE, env_file_encoding="utf-8", env_ignore_empty=True, extra="ignore"
    )

    supabase_url: str
    supabase_publishable_key: SecretStr  # SecretStr keeps the key out of logs
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    voice_pipeline: Literal["whisper_gemini", "gemini_audio", "whisper", "fake"] = "whisper_gemini"
    whisper_model: str = "turbo"
    whisper_device: Literal["cpu", "cuda"] = "cpu"
    whisper_compute_type: str = "int8"
    max_audio_seconds: int = Field(default=180, gt=0)
    max_audio_mb: int = Field(default=15, gt=0)
    voice_daily_limit: int = Field(default=100, gt=0)
    cookie_secure: bool = False


class SettingsError(Exception):
    """A setting is missing or wrong. The message is safe to show: it has no values."""


def load_settings(env_file: Path | None = ENV_FILE) -> Settings:
    missing: list[str] = []
    invalid: list[str] = []
    settings = None
    try:
        settings = Settings(_env_file=env_file)
    except ValidationError as error:
        for problem in error.errors():
            name = str(problem["loc"][0]).upper()
            (missing if problem["type"] == "missing" else invalid).append(name)

    if settings and "gemini" in settings.voice_pipeline and settings.gemini_api_key is None:
        missing.append("GEMINI_API_KEY (or set VOICE_PIPELINE=whisper or fake to run without it)")

    if missing or invalid:
        lines = ["TailorTalk cannot start. Please fix your .env file:"]
        lines += [f"  - missing: {name}" for name in missing]
        lines += [f"  - not a valid value: {name}" for name in invalid]
        lines.append("See .env.example for what each setting looks like.")
        raise SettingsError("\n".join(lines))
    return settings

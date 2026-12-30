"""Tests for the settings and the health check. No internet or real keys needed."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, SettingsError, load_settings
from app.main import create_app


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    """Stop settings on this computer from changing the test results."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)


def write_env(tmp_path, text):
    path = tmp_path / ".env"
    path.write_text(text, encoding="utf-8")
    return path


def test_health(tmp_path):
    env = write_env(
        tmp_path,
        "SUPABASE_URL=http://test\nSUPABASE_PUBLISHABLE_KEY=k\nVOICE_PIPELINE=fake  # note\n",
    )
    response = TestClient(create_app(load_settings(env))).get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_empty_settings_are_named_as_missing(tmp_path):
    env = write_env(tmp_path, "SUPABASE_URL=\nSUPABASE_PUBLISHABLE_KEY=\n")
    with pytest.raises(SettingsError) as error:
        load_settings(env)
    assert "missing: SUPABASE_URL" in str(error.value)
    assert "missing: SUPABASE_PUBLISHABLE_KEY" in str(error.value)


def test_gemini_key_is_needed_only_for_real_voice(tmp_path):
    base = "SUPABASE_URL=http://test\nSUPABASE_PUBLISHABLE_KEY=k\n"
    with pytest.raises(SettingsError, match="GEMINI_API_KEY"):
        load_settings(write_env(tmp_path, base))
    for free in ("fake", "whisper"):
        assert load_settings(write_env(tmp_path, base + f"VOICE_PIPELINE={free}\n"))


def test_error_message_never_shows_values(tmp_path):
    env = write_env(tmp_path, "SUPABASE_PUBLISHABLE_KEY=my-secret\nVOICE_PIPELINE=oops\n")
    with pytest.raises(SettingsError) as error:
        load_settings(env)
    assert "not a valid value: VOICE_PIPELINE" in str(error.value)
    assert "my-secret" not in str(error.value)
    assert "oops" not in str(error.value)

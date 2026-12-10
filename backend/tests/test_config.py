"""Tests for config.py (the Phase 1 checks, as permanent tests).

A real backend/.env file is never read here: load_dotenv is replaced by a no-op.
"""

import pytest

import config
from conftest import FAKE_API_KEY

AI_VARIABLES = ("AI_PROVIDER", "GEMINI_API_KEY", "GEMINI_MODEL", "AI_TIMEOUT_SECONDS", "GOOGLE_API_KEY")


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    monkeypatch.setattr(config, "load_dotenv", lambda *args, **kwargs: False)
    for name in AI_VARIABLES:
        monkeypatch.delenv(name, raising=False)


def test_defaults():
    settings = config.load_settings()
    assert settings.ai_provider == "gemini"
    assert settings.gemini_model == "gemini-3.8-flash"
    assert settings.ai_timeout_seconds == 45.0
    assert settings.ai_configured is False


def test_placeholder_key_counts_as_not_configured(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "your-gemini-api-key-here")
    assert config.load_settings().ai_configured is False


def test_real_looking_key_is_configured_and_trimmed(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", f"  {FAKE_API_KEY}  ")
    settings = config.load_settings()
    assert settings.ai_configured is True
    assert settings.gemini_api_key == FAKE_API_KEY


def test_key_is_hidden_when_settings_are_printed(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_API_KEY)
    settings = config.load_settings()
    assert FAKE_API_KEY not in repr(settings)
    assert FAKE_API_KEY not in str(settings)


def test_model_and_provider_from_environment(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("AI_PROVIDER", "  Gemini ")
    settings = config.load_settings()
    assert settings.gemini_model == "gemini-3.5-flash-lite"
    assert settings.ai_provider == "gemini"


def test_custom_timeout(monkeypatch):
    monkeypatch.setenv("AI_TIMEOUT_SECONDS", "30")
    assert config.load_settings().ai_timeout_seconds == 30.0


@pytest.mark.parametrize("value", ["abc", "0", "-5"])
def test_invalid_timeout_raises_clear_error(monkeypatch, value):
    monkeypatch.setenv("AI_TIMEOUT_SECONDS", value)
    with pytest.raises(ValueError, match="AI_TIMEOUT_SECONDS"):
        config.load_settings()


def test_unknown_provider_is_not_configured(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "unknown")
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_API_KEY)
    assert config.load_settings().ai_configured is False

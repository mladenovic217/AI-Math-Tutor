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


# --- CORS_ORIGINS (Phase 0B) ---------------------------------------------------


def test_cors_origins_default_to_the_local_dev_server(monkeypatch):
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    assert config._read_cors_origins() == config.DEFAULT_CORS_ORIGINS


def test_cors_origins_are_read_as_a_comma_separated_list(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", " https://tutor.example.com/ , http://localhost:4173 ")
    assert config._read_cors_origins() == ("https://tutor.example.com", "http://localhost:4173")


@pytest.mark.parametrize("value", ["*", "tutor.example.com", "https://tutor.example.com/app"])
def test_unsafe_or_invalid_cors_origins_are_refused(monkeypatch, value):
    monkeypatch.setenv("CORS_ORIGINS", value)
    with pytest.raises(ValueError):
        config._read_cors_origins()


# --- Tests never load the real backend/.env (conftest.py safety net) ---------------


def test_app_settings_in_tests_come_from_defaults_not_from_dotenv():
    # main.py read these settings when it was imported. If backend/.env had been
    # loaded, a real key would make ai_configured True. (Settings hides the key
    # from its repr, so a failure here never prints it.)
    import main

    settings = main.get_settings()
    assert settings.ai_configured is False
    assert settings.gemini_model == config.DEFAULT_GEMINI_MODEL
    assert settings.cors_origins == config.DEFAULT_CORS_ORIGINS

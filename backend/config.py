"""Backend settings, loaded from environment variables and backend/.env.

backend/.env holds secrets (API keys) and is ignored by Git.
See backend/.env.example for the list of settings.
"""

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent

# Values that mean "no real key was filled in yet" (from .env.example).
_PLACEHOLDER_KEYS = {"", "your-gemini-api-key-here"}

DEFAULT_AI_PROVIDER = "gemini"
DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
DEFAULT_AI_TIMEOUT_SECONDS = 45.0


@dataclass(frozen=True)
class Settings:
    """All backend settings. frozen=True: settings cannot be changed by accident."""

    ai_provider: str
    # repr=False keeps the key out of print() output, error messages and logs.
    gemini_api_key: str = field(repr=False)
    gemini_model: str
    ai_timeout_seconds: float

    @property
    def ai_configured(self) -> bool:
        """True if the selected AI provider has a real API key."""
        if self.ai_provider == "gemini":
            return self.gemini_api_key not in _PLACEHOLDER_KEYS
        return False


def _read_timeout() -> float:
    raw = os.getenv("AI_TIMEOUT_SECONDS", "").strip()
    if not raw:
        return DEFAULT_AI_TIMEOUT_SECONDS
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f"AI_TIMEOUT_SECONDS must be a number, got {raw!r}") from None
    if value <= 0:
        raise ValueError("AI_TIMEOUT_SECONDS must be greater than 0")
    return value


def load_settings() -> Settings:
    """Read settings from backend/.env and the environment.

    Real environment variables win over values in the .env file (override=False).
    """
    load_dotenv(BACKEND_DIR / ".env", override=False)
    return Settings(
        ai_provider=os.getenv("AI_PROVIDER", DEFAULT_AI_PROVIDER).strip().lower(),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_GEMINI_MODEL,
        ai_timeout_seconds=_read_timeout(),
    )


@lru_cache
def get_settings() -> Settings:
    """Settings for the running app, loaded once and then reused."""
    return load_settings()

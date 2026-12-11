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
# The Vite dev server. A deployed frontend sets CORS_ORIGINS instead.
DEFAULT_CORS_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")


@dataclass(frozen=True)
class Settings:
    """All backend settings. frozen=True: settings cannot be changed by accident."""

    ai_provider: str
    # repr=False keeps the key out of print() output, error messages and logs.
    gemini_api_key: str = field(repr=False)
    gemini_model: str
    ai_timeout_seconds: float
    # Web addresses (origins) whose pages may call this API from a browser.
    cors_origins: tuple[str, ...] = DEFAULT_CORS_ORIGINS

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


def _read_cors_origins() -> tuple[str, ...]:
    """CORS_ORIGINS: a comma-separated list, e.g. "https://tutor.example.com".

    Each entry must be a full origin (scheme + host [+ port]), without a path.
    "*" is refused on purpose: any website could then use this API (and its quota).
    """
    raw = os.getenv("CORS_ORIGINS", "").strip()
    if not raw:
        return DEFAULT_CORS_ORIGINS
    origins = tuple(origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip())
    for origin in origins:
        if origin == "*":
            raise ValueError("CORS_ORIGINS must list specific origins, not '*'")
        if not origin.startswith(("http://", "https://")) or "/" in origin.split("://", 1)[1]:
            raise ValueError(f"CORS_ORIGINS entries must look like https://example.com, got {origin!r}")
    return origins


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
        cors_origins=_read_cors_origins(),
    )


@lru_cache
def get_settings() -> Settings:
    """Settings for the running app, loaded once and then reused."""
    return load_settings()

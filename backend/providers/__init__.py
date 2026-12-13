"""Choose the AI provider named in the settings (AI_PROVIDER in backend/.env)."""

from collections.abc import Callable

from config import Settings
from providers.base import (
    AIAuthenticationError,
    AIImageNotSupportedError,
    AIInvalidResponseError,
    AINotConfiguredError,
    AIProvider,
    AIProviderError,
    AIRateLimitError,
    AIReply,
    AITimeoutError,
    AIUnavailableError,
    ChatMessage,
    ImageInput,
)
from providers.gemini import GeminiProvider

__all__ = [
    "AIAuthenticationError",
    "AIImageNotSupportedError",
    "AIInvalidResponseError",
    "AINotConfiguredError",
    "AIProvider",
    "AIProviderError",
    "AIRateLimitError",
    "AIReply",
    "AITimeoutError",
    "AIUnavailableError",
    "ChatMessage",
    "GeminiProvider",
    "ImageInput",
    "get_provider",
]

# Provider name -> function that builds it from the settings.
# To add a provider later (e.g. Claude): write providers/claude.py and add it here.
_PROVIDER_FACTORIES: dict[str, Callable[[Settings], AIProvider]] = {
    "gemini": GeminiProvider.from_settings,
}


def get_provider(settings: Settings) -> AIProvider:
    """Return the configured AI provider, or raise AINotConfiguredError."""
    factory = _PROVIDER_FACTORIES.get(settings.ai_provider)
    if factory is None:
        raise AINotConfiguredError(f"AI provider {settings.ai_provider!r} is not available")
    if not settings.ai_configured:
        raise AINotConfiguredError(f"No API key configured for {settings.ai_provider!r}")
    return factory(settings)

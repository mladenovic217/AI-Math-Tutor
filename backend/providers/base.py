"""The contract every AI provider (Gemini, later maybe Claude) must follow.

The rest of the backend only uses what is defined here, so a provider can be
replaced without changing main.py.
"""

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal


@dataclass(frozen=True)
class ChatMessage:
    """One message of the conversation, independent of any provider's format."""

    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class AIReply:
    """The tutor's reply text, plus whether the provider stopped it before the end."""

    text: str
    # True if the reply was cut off (e.g. the model hit its maximum output length).
    # The text is still usable, but the student must be told it is not complete.
    incomplete: bool = False


@dataclass(frozen=True)
class ImageInput:
    """One image sent to the AI, already checked by the API (type, size, signature)."""

    # repr=False: the image bytes never end up in logs or error messages.
    data: bytes = field(repr=False)
    mime_type: Literal["image/jpeg", "image/png", "image/webp"]


class AIProvider(ABC):
    """Base class for AI providers. ABC = "abstract base class": it cannot be
    used directly, only through a subclass that implements generate_reply()."""

    #: Short provider name, e.g. "gemini".
    name: str = "base"

    @abstractmethod
    def generate_reply(self, system_prompt: str, messages: Sequence[ChatMessage]) -> AIReply:
        """Return the tutor's next reply for the conversation.

        system_prompt: hidden instructions (tutoring mode, language rules).
        messages: the whole conversation, oldest first; the last one is the student's.

        Must return an AIReply with non-empty text, or raise one of the
        AIProviderError subclasses below.
        """

    def transcribe_image(self, instructions: str, image: ImageInput) -> AIReply:
        """Return the text of the math problem in the image (no solving).

        instructions: hidden instructions for the transcription (prompts.py).
        Same error contract as generate_reply(). Not abstract: a provider that
        cannot read images keeps this default and reports it with a clear error.
        """
        raise AIImageNotSupportedError(f"The {self.name!r} provider cannot read images")


# ---------------------------------------------------------------------------
# Errors. Each has a short, stable error_code that the frontend can translate.
# Messages are for server logs only and must never contain API keys.
# ---------------------------------------------------------------------------


class AIProviderError(Exception):
    """Base class for all AI provider errors."""

    error_code = "ai_error"


class AINotConfiguredError(AIProviderError):
    """No API key, a placeholder key, or an unknown provider name."""

    error_code = "ai_not_configured"


class AIAuthenticationError(AIProviderError):
    """The provider rejected the API key (invalid, revoked or no permission)."""

    error_code = "ai_auth_failed"


class AIRateLimitError(AIProviderError):
    """Too many requests, or the usage quota (e.g. free tier) is used up."""

    error_code = "rate_limited"


class AIUnavailableError(AIProviderError):
    """The provider is down, overloaded, unreachable or too slow (timeout)."""

    error_code = "ai_unavailable"


class AITimeoutError(AIUnavailableError):
    """The provider did not answer within the configured timeout.
    A special case of AIUnavailableError, so code that handles "unavailable"
    also handles timeouts."""

    error_code = "ai_timeout"


class AIImageNotSupportedError(AIProviderError):
    """The configured provider (or model) cannot read images."""

    error_code = "image_not_supported"


class AIInvalidResponseError(AIProviderError):
    """The provider answered, but the reply was empty, blocked or unusable."""

    error_code = "invalid_ai_response"

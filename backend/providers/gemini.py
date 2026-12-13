"""Gemini implementation of the AIProvider contract (official google-genai SDK).

This is the only file in the project that knows about Gemini. It:
  1. converts our ChatMessage list to Gemini's "contents" format,
  2. sends the system prompt as Gemini's system_instruction,
  3. checks that the reply is usable,
  4. converts every Gemini/network failure into one of our AIProviderError types.

API keys are never logged or included in error messages.
"""

import logging
from collections.abc import Sequence

import httpx
import httpx2
from google import genai
from google.genai import errors, types

from config import Settings
from providers.base import (
    AIAuthenticationError,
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

logger = logging.getLogger(__name__)

# Our role names -> Gemini's role names.
_GEMINI_ROLES = {"user": "user", "assistant": "model"}

# The SDK sends requests with httpx2 (or httpx). Their network errors are not
# converted by the SDK, so we catch them here. TimeoutException is a subclass
# of TransportError, so it must be checked first.
_TIMEOUT_ERRORS = (httpx2.TimeoutException, httpx.TimeoutException)
_NETWORK_ERRORS = (httpx2.TransportError, httpx.TransportError)

# Finish reasons meaning the reply was stopped or filtered, not completed normally.
_BLOCKED_FINISH_REASONS = {
    types.FinishReason.SAFETY,
    types.FinishReason.RECITATION,
    types.FinishReason.BLOCKLIST,
    types.FinishReason.PROHIBITED_CONTENT,
    types.FinishReason.SPII,
    types.FinishReason.LANGUAGE,
    types.FinishReason.MODEL_ARMOR,
}

# Finish reasons meaning the reply text is usable but was cut off before the end.
_TRUNCATED_FINISH_REASONS = {
    types.FinishReason.MAX_TOKENS,
}


class GeminiProvider(AIProvider):
    name = "gemini"

    def __init__(self, api_key: str, model: str, timeout_seconds: float):
        if not api_key:
            raise AINotConfiguredError("Gemini API key is missing")
        self.model = model
        # The key is passed directly, so the SDK never falls back to other
        # environment variables (GOOGLE_API_KEY / GEMINI_API_KEY) by accident.
        # Automatic retries stay off (SDK default): a retry would use free-tier
        # quota and could keep the student waiting longer than the timeout.
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=int(timeout_seconds * 1000)),  # milliseconds
        )

    @classmethod
    def from_settings(cls, settings: Settings) -> "GeminiProvider":
        return cls(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            timeout_seconds=settings.ai_timeout_seconds,
        )

    def generate_reply(self, system_prompt: str, messages: Sequence[ChatMessage]) -> AIReply:
        return self._generate(system_prompt, to_gemini_contents(messages))

    def transcribe_image(self, instructions: str, image: ImageInput) -> AIReply:
        # The same model as the chat: Gemini models read images natively.
        return self._generate(instructions, to_gemini_image_contents(image))

    def _generate(self, system_prompt: str, contents: list[types.Content]) -> AIReply:
        """One generate_content call, with every failure mapped to our errors."""
        try:
            response = self._client.models.generate_content(
                model=self.model,
                contents=contents,
                # Temperature is intentionally not set: Gemini 3.6+ models ignore it.
                config=types.GenerateContentConfig(system_instruction=system_prompt),
            )
        except errors.APIError as error:
            raise map_api_error(error, self.model) from error
        except _TIMEOUT_ERRORS as error:
            raise AITimeoutError(f"Gemini did not answer in time ({type(error).__name__})") from error
        except _NETWORK_ERRORS as error:
            raise AIUnavailableError(f"Cannot reach Gemini ({type(error).__name__})") from error

        return extract_reply(response)


def to_gemini_contents(messages: Sequence[ChatMessage]) -> list[types.Content]:
    """Convert our conversation into Gemini's list of Content objects."""
    if not messages:
        raise ValueError("The conversation must contain at least one message")
    return [
        types.Content(
            role=_GEMINI_ROLES[message.role],
            parts=[types.Part.from_text(text=message.content)],
        )
        for message in messages
    ]


# The short request that goes with the image; the rules are in the system instruction.
IMAGE_REQUEST_TEXT = "Transcribe the math problem in this image."


def to_gemini_image_contents(image: ImageInput) -> list[types.Content]:
    """One user turn: the image (inline bytes), then the short request."""
    return [
        types.Content(
            role="user",
            parts=[
                types.Part.from_bytes(data=image.data, mime_type=image.mime_type),
                types.Part.from_text(text=IMAGE_REQUEST_TEXT),
            ],
        )
    ]


def map_api_error(error: errors.APIError, model: str) -> AIProviderError:
    """Translate a Gemini API error (HTTP status code) into our error types.

    Gemini's own message is kept for the server log only; it is never sent to
    the browser. It does not contain the API key.
    """
    code = error.code
    details = f"Gemini API error {code} {error.status}: {error.message}"
    message = (error.message or "").lower()

    if code in (401, 403) or (code == 400 and "api key" in message):
        return AIAuthenticationError(details)
    if code == 404:
        return AINotConfiguredError(
            f"Model {model!r} was not found or is not available for this API key. {details}"
        )
    if code == 429:
        return AIRateLimitError(details)
    if code in (408, 504):
        return AITimeoutError(details)
    if code >= 500:
        return AIUnavailableError(details)
    return AIProviderError(details)


def extract_reply(response: types.GenerateContentResponse) -> AIReply:
    """Return the reply, or raise AIInvalidResponseError if it is unusable.

    A reply that was cut off (e.g. at the maximum output length) is still
    returned, marked incomplete, so the student can be told.
    """
    feedback = response.prompt_feedback
    if feedback is not None and feedback.block_reason:
        raise AIInvalidResponseError(f"Gemini blocked the request ({feedback.block_reason})")

    if not response.candidates:
        raise AIInvalidResponseError("Gemini returned no answer candidates")

    finish_reason = response.candidates[0].finish_reason
    if finish_reason in _BLOCKED_FINISH_REASONS:
        raise AIInvalidResponseError(f"Gemini stopped the answer ({finish_reason})")

    text = response.text
    if not text or not text.strip():
        raise AIInvalidResponseError(f"Gemini returned an empty answer (finish reason: {finish_reason})")

    incomplete = finish_reason in _TRUNCATED_FINISH_REASONS
    if incomplete:
        logger.warning("Gemini reply was cut off before the end (finish reason: %s)", finish_reason)
    return AIReply(text=text.strip(), incomplete=incomplete)

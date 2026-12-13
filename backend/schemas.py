"""Request and response models of the API (the contract with the frontend).

Pydantic models describe what a valid request looks like. FastAPI automatically
rejects anything else with a clear error (status 422).
"""

from typing import Literal

from pydantic import BaseModel, Field, model_validator
from pydantic_core import PydanticCustomError

# Limits of one request. The frontend (src/conversation.js) uses the same numbers.
# A student types at most 4000 characters (the input box enforces it too).
MAX_STUDENT_MESSAGE_CHARS = 4000
# Tutor replies come back in the conversation history and can be much longer than
# what a student types (a full solution with a check). They must never make the
# next request fail, so their limit is far higher.
MAX_TUTOR_MESSAGE_CHARS = 32000
# The most messages one request may contain. Longer conversations are shortened
# by the frontend before sending (it keeps the original problem and the latest turns).
MAX_MESSAGES = 50


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=MAX_TUTOR_MESSAGE_CHARS)

    @model_validator(mode="after")
    def _limit_student_messages(self) -> "Message":
        if self.role == "user" and len(self.content) > MAX_STUDENT_MESSAGE_CHARS:
            raise PydanticCustomError(
                "message_too_long",
                "A student message can have at most {max_chars} characters",
                {"max_chars": MAX_STUDENT_MESSAGE_CHARS},
            )
        return self


class ChatRequest(BaseModel):
    mode: Literal["direct", "socratic"]
    # The interface language. Only a fallback: the tutor replies in the language
    # of the student's latest message (see prompts.py).
    ui_language: Literal["en", "sl"] = "en"
    # The whole conversation so far, oldest message first.
    messages: list[Message] = Field(min_length=1, max_length=MAX_MESSAGES)


class Verification(BaseModel):
    """Independent SymPy check of the reply's final answer (verification/)."""

    # verified: the final answer is correct; mismatch: it is wrong;
    # unsupported: this problem or answer cannot be checked (yet).
    status: Literal["verified", "mismatch", "unsupported"]
    # Short code saying why, e.g. "answer_differs" or "not_direct_mode"; null if verified.
    reason: str | None = None


class ChatResponse(BaseModel):
    reply: str
    # True if the AI stopped before the end of its answer (e.g. it hit the maximum
    # length). The frontend then tells the student the answer is incomplete.
    incomplete: bool = False
    # Added in Phase 1. Clients that do not know this field can ignore it.
    verification: Verification = Verification(status="unsupported", reason=None)


class HealthResponse(BaseModel):
    status: Literal["ok"]
    # True if an AI provider and its API key are configured. Never exposes the key.
    ai_configured: bool


class ErrorResponse(BaseModel):
    # Short, stable code the frontend translates, e.g. "rate_limited" or
    # "conversation_too_long".
    code: str
    # Short English description for developers. Never contains secrets.
    detail: str


# --- Image input (POST /api/transcribe) -------------------------------------------

# Image types accepted for a photographed problem. The browser re-encodes every
# photo as JPEG before upload; PNG and WebP are accepted for other clients.
IMAGE_MIME_TYPES = ("image/jpeg", "image/png", "image/webp")
ImageMimeType = Literal["image/jpeg", "image/png", "image/webp"]
# Largest image after base64 decoding. The browser sends far less (about
# 0.2–1 MB after resizing); Gemini accepts up to 20 MB of inline data per request.
MAX_IMAGE_BYTES = 4 * 1024 * 1024
# The same limit as base64 text: every 3 bytes become 4 characters.
MAX_IMAGE_BASE64_CHARS = 4 * ((MAX_IMAGE_BYTES + 2) // 3)


class TranscribeRequest(BaseModel):
    # The image file, base64-encoded (standard alphabet, no "data:" prefix).
    image_base64: str = Field(min_length=1, max_length=MAX_IMAGE_BASE64_CHARS)
    mime_type: ImageMimeType


class TranscribeResponse(BaseModel):
    # The problem as plain text, for the student to check and correct before
    # sending it to the tutor. At most MAX_STUDENT_MESSAGE_CHARS characters.
    text: str
    # True if the text may be cut off (the AI stopped early, or it was too long).
    incomplete: bool = False

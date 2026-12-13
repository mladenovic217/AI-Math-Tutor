"""Image input: checking an uploaded image and cleaning the AI's transcription.

The flow is photo -> transcription -> the student checks and corrects the text
-> the text is sent to the tutor like a typed problem. This module holds the
parts of that flow that need no AI, so they are easy to test.
"""

import base64
import binascii
import re
from dataclasses import dataclass

from prompts import NO_MATH_PROBLEM_MARKER
from schemas import MAX_IMAGE_BYTES, MAX_STUDENT_MESSAGE_CHARS


class ImageRejectedError(Exception):
    """The uploaded image cannot be used. `code` is the API error code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class NoMathProblemError(Exception):
    """The AI found no readable math problem in the image."""


# The first bytes ("signature") of each accepted file type. The declared type
# must match the real content, so e.g. a PDF renamed to .jpg is refused.
def _matches_signature(data: bytes, mime_type: str) -> bool:
    if mime_type == "image/jpeg":
        return data.startswith(b"\xff\xd8\xff")
    if mime_type == "image/png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if mime_type == "image/webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return False


def decode_image(image_base64: str, mime_type: str) -> bytes:
    """Return the image bytes, or raise ImageRejectedError.

    Checks: valid base64 (strict, no whitespace tricks), size within
    MAX_IMAGE_BYTES, and content that really is the declared image type.
    """
    try:
        data = base64.b64decode(image_base64, validate=True)
    except (binascii.Error, ValueError):
        raise ImageRejectedError("invalid_image", "The image is not valid base64") from None
    if not data:
        raise ImageRejectedError("invalid_image", "The image is empty")
    if len(data) > MAX_IMAGE_BYTES:
        raise ImageRejectedError("image_too_large", f"The image is larger than {MAX_IMAGE_BYTES} bytes")
    if not _matches_signature(data, mime_type):
        raise ImageRejectedError("invalid_image", f"The image content is not {mime_type}")
    return data


@dataclass(frozen=True)
class Transcription:
    text: str
    incomplete: bool


_CODE_FENCE = re.compile(r"^```[a-zA-Z]*\s*\n?(.*?)\n?```$", re.DOTALL)


# What the prompt asks for in place of a symbol that cannot be read.
_UNREADABLE = re.compile(r"\[\s*\?+\s*\]")


def _has_content(text: str) -> bool:
    """False for text with no letter or digit besides the unreadable marks."""
    return any(character.isalnum() for character in _UNREADABLE.sub("", text))


def clean_transcription(raw_text: str, incomplete: bool) -> Transcription:
    """Turn the AI's transcription into text for the input box.

    Raises NoMathProblemError when the AI reports that there is no problem.
    Removes a code fence the model may add despite the prompt, and shortens text
    longer than a student message may be (the student sees it is cut off).
    """
    text = raw_text.strip()
    fenced = _CODE_FENCE.match(text)
    if fenced:
        text = fenced.group(1).strip()
    # No real problem contains the marker, so it counts even when the model adds
    # an explanation ("NO_MATH_PROBLEM. The photo shows a cat.").
    # Text of only "[?]" means nothing was readable: there is nothing to correct either.
    if NO_MATH_PROBLEM_MARKER in text or not _has_content(text):
        raise NoMathProblemError("No math problem found in the image")
    if len(text) > MAX_STUDENT_MESSAGE_CHARS:
        text = text[:MAX_STUDENT_MESSAGE_CHARS].rstrip()
        incomplete = True
    return Transcription(text=text, incomplete=incomplete)

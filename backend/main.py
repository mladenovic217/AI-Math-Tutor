import logging
from contextlib import asynccontextmanager
from functools import lru_cache

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config import Settings, get_settings
from prompts import add_tutor_notes, build_system_prompt, build_transcription_prompt
from providers import (
    AIAuthenticationError,
    AIImageNotSupportedError,
    AIInvalidResponseError,
    AINotConfiguredError,
    AIProvider,
    AIProviderError,
    AIRateLimitError,
    AITimeoutError,
    AIUnavailableError,
    ChatMessage,
    ImageInput,
    get_provider,
)
from schemas import (
    MAX_MESSAGES,
    MAX_STUDENT_MESSAGE_CHARS,
    MAX_IMAGE_BYTES,
    MAX_TUTOR_MESSAGE_CHARS,
    ChatRequest,
    ChatResponse,
    ErrorResponse,
    HealthResponse,
    TranscribeRequest,
    TranscribeResponse,
    Verification,
)
from transcription import ImageRejectedError, NoMathProblemError, clean_transcription, decode_image
from verification import verify_chat_reply

logger = logging.getLogger("ai_math_tutor")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Runs once when the server starts: warn early if the AI is not set up.
    if not get_settings().ai_configured:
        logger.warning(
            "AI is not configured. Copy backend/.env.example to backend/.env, "
            "set GEMINI_API_KEY and restart the backend."
        )
    yield


app = FastAPI(title="AI Math Tutor API", lifespan=lifespan)

# CORS: browsers block a page on one address (the React dev server on port 5173)
# from calling another address (this API on port 8000) unless the server allows it.
# The allowed addresses come from CORS_ORIGINS (default: the local dev server).
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(get_settings().cors_origins),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


# --- AI errors -> HTTP responses -------------------------------------------
# Each AI error becomes a status code plus a short code the frontend translates.
# Gemini's raw messages, API keys and stack traces are never sent to the browser.

ERROR_STATUS_CODES: dict[type[AIProviderError], int] = {
    AINotConfiguredError: 503,  # Service Unavailable: no key / unknown model
    AIAuthenticationError: 503,  # the key was rejected – a server setup problem
    AIRateLimitError: 429,  # Too Many Requests
    AITimeoutError: 504,  # Gateway Timeout
    AIUnavailableError: 503,  # provider down or unreachable
    AIInvalidResponseError: 502,  # Bad Gateway: the provider's answer was unusable
    AIImageNotSupportedError: 503,  # the configured provider cannot read images
}

PUBLIC_ERROR_DETAILS = {
    "ai_not_configured": "The AI tutor is not configured on the server.",
    "ai_auth_failed": "The AI provider rejected the server's credentials.",
    "rate_limited": "Too many requests to the AI provider. Please wait and try again.",
    "ai_timeout": "The AI provider did not answer in time.",
    "ai_unavailable": "The AI provider is currently unavailable.",
    "invalid_ai_response": "The AI provider returned an unusable answer.",
    "image_not_supported": "The configured AI provider cannot read images.",
    "ai_error": "The AI provider could not process the request.",
}


def status_code_for(error: AIProviderError) -> int:
    # Walk from the most specific class to the most general one,
    # so AITimeoutError (504) wins over its parent AIUnavailableError (503).
    for cls in type(error).__mro__:
        if cls in ERROR_STATUS_CODES:
            return ERROR_STATUS_CODES[cls]
    return 502


@app.exception_handler(AIProviderError)
async def handle_ai_provider_error(request: Request, error: AIProviderError) -> JSONResponse:
    # Full details go to the server log only (they never contain the API key).
    logger.warning("AI provider error [%s]: %s", error.error_code, error)
    body = ErrorResponse(
        code=error.error_code,
        detail=PUBLIC_ERROR_DETAILS.get(error.error_code, PUBLIC_ERROR_DETAILS["ai_error"]),
    )
    return JSONResponse(status_code=status_code_for(error), content=body.model_dump())


# --- Invalid requests -> {code, detail} ----------------------------------------
# Like AI errors, invalid requests get a short code the frontend can translate,
# so a too-long conversation is not reported as "something went wrong".

VALIDATION_ERROR_DETAILS = {
    "conversation_too_long": f"The conversation has more than {MAX_MESSAGES} messages.",
    "message_too_long": (
        f"A student message has more than {MAX_STUDENT_MESSAGE_CHARS} characters "
        f"(or a tutor message more than {MAX_TUTOR_MESSAGE_CHARS})."
    ),
    "invalid_request": "The request is not valid.",
    "image_too_large": f"The image is larger than {MAX_IMAGE_BYTES // (1024 * 1024)} MB.",
}

# Problems with an uploaded image or its content (POST /api/transcribe), all 422.
IMAGE_ERROR_DETAILS = {
    "invalid_image": "The image could not be read. Use a JPEG, PNG or WebP photo.",
    "image_too_large": VALIDATION_ERROR_DETAILS["image_too_large"],
    "no_math_found": "No math problem was found in the image.",
}


def validation_error_code(errors: list[dict]) -> str:
    """The most useful code for a list of Pydantic validation errors."""
    for error in errors:
        location = tuple(error.get("loc", ()))
        if location == ("body", "image_base64") and error.get("type") == "string_too_long":
            return "image_too_large"
    for error in errors:
        location = tuple(error.get("loc", ()))
        if location == ("body", "messages") and error.get("type") == "too_long":
            return "conversation_too_long"
    for error in errors:
        location = tuple(error.get("loc", ()))
        if location[:2] == ("body", "messages") and error.get("type") in (
            "message_too_long",
            "string_too_long",
        ):
            return "message_too_long"
    return "invalid_request"


def error_response(status_code: int, code: str, detail: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content=ErrorResponse(code=code, detail=detail).model_dump())


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
    errors = error.errors()
    code = validation_error_code(errors)
    # Where and what, for the server log. The submitted text itself is not logged.
    logger.info(
        "Invalid request [%s]: %s",
        code,
        "; ".join(f"{'.'.join(map(str, e.get('loc', ())))}: {e.get('type')}" for e in errors[:5]),
    )
    return error_response(422, code, VALIDATION_ERROR_DETAILS[code])


# --- AI provider dependency ------------------------------------------------


@lru_cache(maxsize=4)
def _provider_for(settings: Settings) -> AIProvider:
    # Built once per settings and reused, so the Gemini client is not recreated
    # on every request. Errors (e.g. missing key) are not cached.
    return get_provider(settings)


def get_ai_provider(settings: Settings = Depends(get_settings)) -> AIProvider | None:
    """FastAPI dependency: the configured AI provider, or None if it is not configured.

    It returns None instead of raising, because FastAPI prepares dependencies
    before it reports request validation errors: an invalid request must still
    get 422, not "AI not configured". Tests replace this with a fake provider.
    """
    try:
        return _provider_for(settings)
    except AINotConfiguredError:
        return None


# --- Endpoints -------------------------------------------------------------


@app.get("/")
def home():
    return {"message": "AI Math Tutor API is running!"}


@app.get("/health", response_model=HealthResponse)
def health(settings: Settings = Depends(get_settings)):
    return HealthResponse(status="ok", ai_configured=settings.ai_configured)


@app.post(
    "/api/chat",
    response_model=ChatResponse,
    responses={code: {"model": ErrorResponse} for code in (400, 422, 429, 502, 503, 504)},
)
def chat(request: ChatRequest, provider: AIProvider | None = Depends(get_ai_provider)):
    # A normal (non-async) function: FastAPI runs it in a worker thread, so a slow
    # AI answer does not block other requests such as /health.
    if request.messages[-1].role != "user":
        return error_response(400, "invalid_request", "The last message must come from the user.")
    if provider is None:
        raise AINotConfiguredError(
            "No AI provider is configured: check AI_PROVIDER and GEMINI_API_KEY in backend/.env"
        )

    system_prompt = build_system_prompt(request.mode, request.ui_language)
    messages = [ChatMessage(role=m.role, content=m.content) for m in request.messages]
    # Only the copy sent to the AI gets the internal notes, on the latest
    # message. The request and the reply sent back to the browser stay unchanged.
    messages[-1] = ChatMessage(
        role="user",
        content=add_tutor_notes(
            messages[-1].content, request.mode, request.ui_language, is_follow_up=len(messages) > 1
        ),
    )

    try:
        reply = provider.generate_reply(system_prompt, messages)
    except AIProviderError:
        raise  # handled by handle_ai_provider_error
    except Exception as error:
        # A bug or an unexpected library error: log it fully, answer with a safe error.
        logger.exception("Unexpected error while generating an AI reply")
        raise AIProviderError(f"Unexpected error: {type(error).__name__}") from error

    # Check the final answer with SymPy. Uses the student's own text (without the
    # language note). Never raises: problems it cannot check are "unsupported".
    result = verify_chat_reply(
        request.mode,
        request.messages[-1].content,
        reply.text,
        incomplete=reply.incomplete,
        first_student_message=sum(m.role == "user" for m in request.messages) == 1,
    )
    # Status and reason only: the student's math is not logged.
    log = logger.warning if result.status == "mismatch" else logger.info
    log("Answer verification: %s (%s)", result.status, result.reason or "-")

    # incomplete: the reply was cut off; the frontend tells the student (the provider logs it).
    return ChatResponse(
        reply=reply.text,
        incomplete=reply.incomplete,
        verification=Verification(status=result.status, reason=result.reason),
    )


@app.post(
    "/api/transcribe",
    response_model=TranscribeResponse,
    responses={code: {"model": ErrorResponse} for code in (422, 429, 502, 503, 504)},
)
def transcribe(request: TranscribeRequest, provider: AIProvider | None = Depends(get_ai_provider)):
    """Read the math problem in a photo. Nothing is stored.

    The text goes back to the browser, where the student checks and corrects it
    before sending it to the tutor like a typed problem (POST /api/chat).
    """
    try:
        data = decode_image(request.image_base64, request.mime_type)
    except ImageRejectedError as error:
        logger.info("Image rejected [%s]: %s", error.code, error)
        return error_response(422, error.code, IMAGE_ERROR_DETAILS[error.code])
    if provider is None:
        raise AINotConfiguredError(
            "No AI provider is configured: check AI_PROVIDER and GEMINI_API_KEY in backend/.env"
        )

    try:
        reply = provider.transcribe_image(
            build_transcription_prompt(), ImageInput(data=data, mime_type=request.mime_type)
        )
    except AIProviderError:
        raise  # handled by handle_ai_provider_error
    except Exception as error:
        logger.exception("Unexpected error while transcribing an image")
        raise AIProviderError(f"Unexpected error: {type(error).__name__}") from error

    try:
        result = clean_transcription(reply.text, reply.incomplete)
    except NoMathProblemError:
        logger.info("Image transcription: no math problem found (%s, %d bytes)", request.mime_type, len(data))
        return error_response(422, "no_math_found", IMAGE_ERROR_DETAILS["no_math_found"])

    # Type, size and length only: the image and the student's problem are not logged.
    logger.info(
        "Image transcribed (%s, %d bytes) -> %d characters%s",
        request.mime_type,
        len(data),
        len(result.text),
        ", incomplete" if result.incomplete else "",
    )
    return TranscribeResponse(text=result.text, incomplete=result.incomplete)

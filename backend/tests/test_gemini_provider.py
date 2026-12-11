"""Tests for providers/gemini.py with a fake Gemini client.

No real Gemini API calls: genai.Client is replaced by FakeGenaiClient, and the
network is blocked for every test (see conftest.py).
"""

import httpx
import httpx2
import pytest
from fastapi.testclient import TestClient
from google.genai import errors, types

import main
from providers import (
    AIAuthenticationError,
    AIInvalidResponseError,
    AINotConfiguredError,
    AIProviderError,
    AIRateLimitError,
    AITimeoutError,
    AIUnavailableError,
    ChatMessage,
    GeminiProvider,
    get_provider,
)
from providers import gemini as gemini_module
from conftest import FAKE_API_KEY, make_settings

LATEX_REPLY = r"Step 1: $2x + 3 = 7$ so $$x = \frac{7 - 3}{2} = 2$$"


# --- Fake Gemini client ------------------------------------------------------


def make_response(text="Hello", finish_reason=types.FinishReason.STOP, block_reason=None):
    """Build a real GenerateContentResponse object, like the SDK returns."""
    candidates = []
    if text is not None:
        candidates = [
            types.Candidate(
                content=types.Content(role="model", parts=[types.Part(text=text)]),
                finish_reason=finish_reason,
            )
        ]
    feedback = (
        types.GenerateContentResponsePromptFeedback(block_reason=block_reason)
        if block_reason
        else None
    )
    return types.GenerateContentResponse(candidates=candidates, prompt_feedback=feedback)


class FakeModels:
    def __init__(self):
        self.response = make_response(LATEX_REPLY)
        self.error = None
        self.calls = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.response


class FakeGenaiClient:
    instances = []

    def __init__(self, **kwargs):
        self.init_kwargs = kwargs
        self.models = FakeModels()
        FakeGenaiClient.instances.append(self)


@pytest.fixture
def fake_genai(monkeypatch):
    FakeGenaiClient.instances = []
    monkeypatch.setattr(gemini_module.genai, "Client", FakeGenaiClient)
    return FakeGenaiClient


@pytest.fixture
def provider(fake_genai):
    return GeminiProvider(api_key=FAKE_API_KEY, model="gemini-3.8-flash", timeout_seconds=45)


def api_error(code, message="Something happened", status="ERROR"):
    error_class = errors.ClientError if code < 500 else errors.ServerError
    return error_class(code, {"error": {"code": code, "message": message, "status": status}})


CONVERSATION = [
    ChatMessage("user", "Solve 2x + 3 = 7"),
    ChatMessage("assistant", "What could you do first?"),
    ChatMessage("user", "Subtract 3"),
]


# --- Initialization ----------------------------------------------------------


def test_client_gets_key_and_timeout_in_milliseconds(provider, fake_genai):
    (client,) = fake_genai.instances
    assert client.init_kwargs["api_key"] == FAKE_API_KEY
    assert client.init_kwargs["http_options"].timeout == 45_000
    # Retries are off (SDK default): no retry options are passed.
    assert client.init_kwargs["http_options"].retry_options is None


def test_model_is_stored(provider):
    assert provider.model == "gemini-3.8-flash"
    assert provider.name == "gemini"


def test_missing_key_raises_not_configured(fake_genai):
    with pytest.raises(AINotConfiguredError):
        GeminiProvider(api_key="", model="gemini-3.8-flash", timeout_seconds=45)
    assert fake_genai.instances == []


def test_from_settings_uses_model_and_timeout_from_settings(fake_genai):
    settings = make_settings(gemini_model="gemini-3.5-flash-lite", ai_timeout_seconds=12.5)
    provider = GeminiProvider.from_settings(settings)
    assert provider.model == "gemini-3.5-flash-lite"
    assert fake_genai.instances[0].init_kwargs["http_options"].timeout == 12_500


def test_get_provider_returns_gemini_for_configured_settings(fake_genai):
    assert isinstance(get_provider(make_settings()), GeminiProvider)


def test_get_provider_without_key_raises_not_configured(fake_genai):
    with pytest.raises(AINotConfiguredError):
        get_provider(make_settings(gemini_api_key=""))
    with pytest.raises(AINotConfiguredError):
        get_provider(make_settings(gemini_api_key="your-gemini-api-key-here"))
    assert fake_genai.instances == []


def test_get_provider_with_unknown_provider_raises_not_configured(fake_genai):
    with pytest.raises(AINotConfiguredError):
        get_provider(make_settings(ai_provider="unknown"))


# --- Message conversion ------------------------------------------------------


def test_messages_are_converted_with_gemini_roles_in_order():
    contents = gemini_module.to_gemini_contents(CONVERSATION)
    assert [c.role for c in contents] == ["user", "model", "user"]
    assert [c.parts[0].text for c in contents] == [m.content for m in CONVERSATION]
    assert all(len(c.parts) == 1 for c in contents)


def test_conversion_keeps_latex_and_slovenian_text_unchanged():
    text = r"Reši $\sqrt{x} = 4$ – čšž"
    (content,) = gemini_module.to_gemini_contents([ChatMessage("user", text)])
    assert content.parts[0].text == text


def test_empty_conversation_is_rejected():
    with pytest.raises(ValueError):
        gemini_module.to_gemini_contents([])


# --- Successful request ------------------------------------------------------


def test_generate_reply_sends_model_contents_and_system_prompt(provider, fake_genai):
    reply = provider.generate_reply("SYSTEM PROMPT", CONVERSATION)

    (call,) = fake_genai.instances[0].models.calls
    assert call["model"] == "gemini-3.8-flash"
    assert [c.role for c in call["contents"]] == ["user", "model", "user"]
    assert call["config"].system_instruction == "SYSTEM PROMPT"
    assert call["config"].temperature is None  # not set on purpose
    assert reply.text == LATEX_REPLY  # LaTeX is returned unchanged for Day 4
    assert reply.incomplete is False


def test_reply_whitespace_is_trimmed(provider, fake_genai):
    fake_genai.instances[0].models.response = make_response("  \n Answer \n ")
    assert provider.generate_reply("p", CONVERSATION).text == "Answer"


def test_reply_cut_off_at_max_tokens_is_returned_and_marked_incomplete(provider, fake_genai):
    fake_genai.instances[0].models.response = make_response(
        "Partial answer", finish_reason=types.FinishReason.MAX_TOKENS
    )
    reply = provider.generate_reply("p", CONVERSATION)
    assert reply.text == "Partial answer"
    assert reply.incomplete is True


@pytest.mark.parametrize(
    "finish_reason",
    [types.FinishReason.STOP, types.FinishReason.FINISH_REASON_UNSPECIFIED, None],
    ids=["stop", "unspecified", "missing"],
)
def test_normally_finished_reply_is_complete(provider, fake_genai, finish_reason):
    fake_genai.instances[0].models.response = make_response("Answer", finish_reason=finish_reason)
    assert provider.generate_reply("p", CONVERSATION).incomplete is False


# --- Invalid responses -------------------------------------------------------


@pytest.mark.parametrize(
    "response",
    [
        make_response(text=None),  # no candidates
        make_response(text=""),  # empty text
        make_response(text="   \n "),  # only whitespace
        make_response("Some text", finish_reason=types.FinishReason.SAFETY),
        make_response("Some text", finish_reason=types.FinishReason.RECITATION),
        make_response(text=None, block_reason=types.BlockedReason.SAFETY),  # prompt blocked
    ],
    ids=["no-candidates", "empty", "whitespace", "safety", "recitation", "prompt-blocked"],
)
def test_unusable_responses_raise_invalid_response(provider, fake_genai, response):
    fake_genai.instances[0].models.response = response
    with pytest.raises(AIInvalidResponseError):
        provider.generate_reply("p", CONVERSATION)


# --- API errors --------------------------------------------------------------


@pytest.mark.parametrize(
    ("code", "message", "expected"),
    [
        (400, "API key not valid. Please pass a valid API key.", AIAuthenticationError),
        (401, "Unauthenticated", AIAuthenticationError),
        (403, "Permission denied", AIAuthenticationError),
        (404, "models/gemini-3.8-flash is not found", AINotConfiguredError),
        (429, "Quota exceeded for metric", AIRateLimitError),
        (408, "Request timeout", AITimeoutError),
        (504, "Deadline exceeded", AITimeoutError),
        (500, "Internal error", AIUnavailableError),
        (503, "The model is overloaded", AIUnavailableError),
    ],
)
def test_api_errors_are_mapped(provider, fake_genai, code, message, expected):
    fake_genai.instances[0].models.error = api_error(code, message)
    with pytest.raises(expected) as caught:
        provider.generate_reply("p", CONVERSATION)
    assert isinstance(caught.value.__cause__, errors.APIError)  # original kept for the log
    assert FAKE_API_KEY not in str(caught.value)


def test_other_client_errors_become_generic_provider_error(provider, fake_genai):
    fake_genai.instances[0].models.error = api_error(400, "Invalid argument")
    with pytest.raises(AIProviderError) as caught:
        provider.generate_reply("p", CONVERSATION)
    assert type(caught.value) is AIProviderError
    assert caught.value.error_code == "ai_error"


def test_model_not_found_message_names_the_model(provider, fake_genai):
    fake_genai.instances[0].models.error = api_error(404, "not found")
    with pytest.raises(AINotConfiguredError, match="gemini-3.8-flash"):
        provider.generate_reply("p", CONVERSATION)


# --- Network errors and timeouts ---------------------------------------------


@pytest.mark.parametrize(
    "error",
    [httpx2.ReadTimeout("timed out"), httpx2.ConnectTimeout("timed out"), httpx.ReadTimeout("timed out")],
    ids=["httpx2-read", "httpx2-connect", "httpx-read"],
)
def test_timeouts_raise_timeout_error(provider, fake_genai, error):
    fake_genai.instances[0].models.error = error
    with pytest.raises(AITimeoutError):
        provider.generate_reply("p", CONVERSATION)


@pytest.mark.parametrize(
    "error",
    [httpx2.ConnectError("no route"), httpx.ConnectError("no route"), httpx2.RemoteProtocolError("closed")],
    ids=["httpx2-connect", "httpx-connect", "httpx2-protocol"],
)
def test_network_errors_raise_unavailable(provider, fake_genai, error):
    fake_genai.instances[0].models.error = error
    with pytest.raises(AIUnavailableError) as caught:
        provider.generate_reply("p", CONVERSATION)
    assert not isinstance(caught.value, AITimeoutError)


# --- Through the real app, with the real GeminiProvider and a fake client ---


@pytest.fixture
def app_with_fake_gemini(fake_genai):
    main._provider_for.cache_clear()
    main.app.dependency_overrides[main.get_settings] = lambda: make_settings()
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()
    main._provider_for.cache_clear()


def test_chat_through_real_gemini_provider(app_with_fake_gemini, fake_genai):
    response = app_with_fake_gemini.post(
        "/api/chat",
        json={"mode": "socratic", "ui_language": "sl", "messages": [{"role": "user", "content": "Reši 2x + 3 = 7"}]},
    )
    assert response.status_code == 200
    assert response.json() == {
        "reply": LATEX_REPLY,
        "incomplete": False,
        "verification": {"status": "unsupported", "reason": "not_direct_mode"},
    }
    (call,) = fake_genai.instances[0].models.calls
    assert "MODE: SOCRATIC TUTORING" in call["config"].system_instruction
    assert "reply in Slovenian" in call["config"].system_instruction


def test_cut_off_gemini_reply_reaches_browser_marked_incomplete(app_with_fake_gemini, fake_genai):
    body = {"mode": "direct", "messages": [{"role": "user", "content": "1+1"}]}
    app_with_fake_gemini.post("/api/chat", json=body)  # creates the fake client
    fake_genai.instances[0].models.response = make_response(
        "Step 1: $1 + 1", finish_reason=types.FinishReason.MAX_TOKENS
    )
    response = app_with_fake_gemini.post("/api/chat", json=body)
    assert response.status_code == 200
    assert response.json() == {
        "reply": "Step 1: $1 + 1",
        "incomplete": True,
        "verification": {"status": "unsupported", "reason": "incomplete_reply"},
    }


def test_gemini_client_is_reused_between_requests(app_with_fake_gemini, fake_genai):
    body = {"mode": "direct", "messages": [{"role": "user", "content": "1+1"}]}
    app_with_fake_gemini.post("/api/chat", json=body)
    app_with_fake_gemini.post("/api/chat", json=body)
    assert len(fake_genai.instances) == 1
    assert len(fake_genai.instances[0].models.calls) == 2


def test_gemini_rate_limit_reaches_browser_as_safe_429(app_with_fake_gemini, fake_genai):
    app_with_fake_gemini.post("/api/chat", json={"mode": "direct", "messages": [{"role": "user", "content": "1+1"}]})
    fake_genai.instances[0].models.error = api_error(429, "Quota exceeded: internal-project-123", "RESOURCE_EXHAUSTED")
    response = app_with_fake_gemini.post(
        "/api/chat", json={"mode": "direct", "messages": [{"role": "user", "content": "1+1"}]}
    )
    assert response.status_code == 429
    assert response.json()["code"] == "rate_limited"
    assert "internal-project-123" not in response.text  # Gemini's raw message stays in the log
    assert FAKE_API_KEY not in response.text

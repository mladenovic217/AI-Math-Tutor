"""Proof that the test safety net works: nothing can reach the internet in tests."""

import socket

import pytest

from conftest import FAKE_API_KEY, NetworkBlockedError
from providers import ChatMessage, GeminiProvider

GEMINI_HOST = "generativelanguage.googleapis.com"


def test_connections_to_gemini_are_blocked():
    with pytest.raises(NetworkBlockedError):
        socket.create_connection((GEMINI_HOST, 443), timeout=1)


def test_real_gemini_provider_cannot_reach_the_api():
    # The real SDK client (not a fake) with a fake key: the request must be
    # stopped before it leaves this computer.
    provider = GeminiProvider(api_key=FAKE_API_KEY, model="gemini-3.8-flash", timeout_seconds=5)
    with pytest.raises(Exception) as caught:
        provider.generate_reply("prompt", [ChatMessage("user", "1+1")])
    chain = []
    error = caught.value
    while error is not None:
        chain.append(error)
        error = error.__cause__ or error.__context__
    assert any(isinstance(e, NetworkBlockedError) for e in chain)

"""Shared test setup, loaded automatically by pytest.

Safety net: every test runs with real network connections blocked, so tests can
never call the Gemini API or use quota, even by mistake.
"""

import socket

import pytest
from fastapi.testclient import TestClient

import main
from config import Settings
from providers import AIProvider

FAKE_API_KEY = "FAKE-test-key-not-real-0000"


class NetworkBlockedError(RuntimeError):
    pass


_LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}


def _is_loopback(address) -> bool:
    host = address[0] if isinstance(address, tuple) else address
    return host in _LOOPBACK_HOSTS


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    """Make any connection to another computer fail loudly.

    Loopback (127.0.0.1, this computer only) stays allowed: on Windows, Python's
    event loop uses an internal loopback connection to run at all.
    """
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex
    real_getaddrinfo = socket.getaddrinfo

    def guarded_connect(sock, address):
        if not _is_loopback(address):
            raise NetworkBlockedError(f"Tests must not use the network (tried {address!r})")
        return real_connect(sock, address)

    def guarded_connect_ex(sock, address):
        if not _is_loopback(address):
            raise NetworkBlockedError(f"Tests must not use the network (tried {address!r})")
        return real_connect_ex(sock, address)

    def guarded_getaddrinfo(host, *args, **kwargs):
        if not _is_loopback(host):
            raise NetworkBlockedError(f"Tests must not use the network (looked up {host!r})")
        return real_getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", guarded_connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", guarded_getaddrinfo)


def make_settings(**overrides) -> Settings:
    values = dict(
        ai_provider="gemini",
        gemini_api_key=FAKE_API_KEY,
        gemini_model="gemini-3.8-flash",
        ai_timeout_seconds=45.0,
    )
    values.update(overrides)
    return Settings(**values)


class FakeProvider(AIProvider):
    """Records what it receives and returns a fixed reply (or raises an error)."""

    name = "fake"

    def __init__(self, reply="Fake tutor reply with $x = 2$", error=None):
        self.reply = reply
        self.error = error
        self.calls = []  # list of (system_prompt, messages)

    def generate_reply(self, system_prompt, messages):
        self.calls.append((system_prompt, list(messages)))
        if self.error is not None:
            raise self.error
        return self.reply


@pytest.fixture
def fake_provider():
    return FakeProvider()


@pytest.fixture
def client(fake_provider):
    """Test client for the real app, with the AI provider replaced by a fake."""
    main.app.dependency_overrides[main.get_ai_provider] = lambda: fake_provider
    main.app.dependency_overrides[main.get_settings] = lambda: make_settings()
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


@pytest.fixture
def client_without_ai():
    """Test client for the real app with no API key configured (real dependency)."""
    main._provider_for.cache_clear()
    main.app.dependency_overrides[main.get_settings] = lambda: make_settings(gemini_api_key="")
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()
    main._provider_for.cache_clear()

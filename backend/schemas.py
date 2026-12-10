"""Request and response models of the API (the contract with the frontend).

Pydantic models describe what a valid request looks like. FastAPI automatically
rejects anything else with a clear error (status 422).
"""

from typing import Literal

from pydantic import BaseModel, Field


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    mode: Literal["direct", "socratic"]
    # The interface language. Only a fallback: the tutor replies in the language
    # of the student's latest message (see prompts.py).
    ui_language: Literal["en", "sl"] = "en"
    # The whole conversation so far, oldest message first.
    messages: list[Message] = Field(min_length=1, max_length=50)


class ChatResponse(BaseModel):
    reply: str


class HealthResponse(BaseModel):
    status: Literal["ok"]
    # True if an AI provider and its API key are configured. Never exposes the key.
    ai_configured: bool


class ErrorResponse(BaseModel):
    # Short, stable code the frontend translates, e.g. "rate_limited".
    code: str
    # Short English description for developers. Never contains secrets.
    detail: str

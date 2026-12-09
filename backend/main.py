from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

app = FastAPI(title="AI Math Tutor API")

# CORS: browsers block a page on one address (the React dev server on port 5173)
# from calling another address (this API on port 8000) unless the server allows it.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


# Pydantic models describe what a valid request looks like.
# FastAPI automatically rejects anything else with a clear error (status 422).
class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    mode: Literal["direct", "socratic"]
    # The UI language. Only a fallback hint: the AI will answer in the
    # language the student writes in (added on Day 3).
    ui_language: Literal["en", "sl"] = "en"
    # The whole conversation so far, oldest message first.
    messages: list[Message] = Field(min_length=1, max_length=50)


class ChatResponse(BaseModel):
    reply: str


@app.get("/")
def home():
    return {"message": "AI Math Tutor API is running!"}


@app.get("/health")
def health():
    return {"status": "ok"}


# Day 1 placeholder texts – removed on Day 2 when Gemini is connected.
PLACEHOLDER_REPLIES = {
    "en": {
        "direct": "Direct solution",
        "socratic": "Socratic mode",
        "text": '✅ The backend received your problem in "{mode}" mode:\n\n{problem}\n\n'
        "AI explanations will be added on Day 2.",
    },
    "sl": {
        "direct": "Neposredna rešitev",
        "socratic": "Sokratski način",
        "text": "✅ Strežnik je prejel tvojo nalogo v načinu »{mode}«:\n\n{problem}\n\n"
        "Razlage z umetno inteligenco bodo dodane 2. dan.",
    },
}


@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    last_message = request.messages[-1]
    if last_message.role != "user":
        raise HTTPException(status_code=400, detail="The last message must come from the user.")

    # Day 1 placeholder – no AI yet. Day 2 replaces this with a call to Gemini.
    texts = PLACEHOLDER_REPLIES[request.ui_language]
    reply = texts["text"].format(mode=texts[request.mode], problem=last_message.content)
    return ChatResponse(reply=reply)

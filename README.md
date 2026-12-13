# AI Math Tutor

A web app that helps high-school students solve math problems step by step, in English and
Slovenian. It can show a full worked solution, or guide the student with one question at a time.

Built with **React** and **FastAPI**, with **Google Gemini** as the tutor and **SymPy** as an
independent check of its answers.

![Demo: a worked solution with a checked answer, then a Socratic exercise where the student makes and corrects two mistakes](docs/screenshots/demo.gif)

> **No public demo:** the project runs locally, with your own Gemini API key
> (see [Run it locally](#run-it-locally)).

## The problem it solves

A general AI chatbot gives a student the answer, which can be wrong and does not teach much.
This project tries to do better in three ways:

- **It can teach instead of tell.** In Socratic mode the tutor asks about the next step and
  is instructed not to reveal the answer.
- **It does not just trust the AI.** For supported problems, the backend solves the problem
  itself and compares the results.
- **It speaks the student's language.** The interface, the tutor's replies and the math
  notation (such as the decimal comma) work in English and Slovenian.

## Features

| | |
|---|---|
| **Direct solution** | Numbered steps and a framed final answer |
| **Socratic mode** | One guiding question at a time, with hints |
| **English and Slovenian** | The tutor answers in the language of the student's latest message; if that is unclear, in the interface language |
| **Math rendering** | LaTeX formulas with KaTeX |
| **Answer checking** | SymPy checks linear and quadratic equations, fractions and simple percentages |
| **Photo input** (experimental) | A photo of a problem becomes text that the student checks, corrects and then sends |
| **Responsive and accessible** | From 360 px phones to desktops; keyboard focus, screen-reader labels, reduced motion |

### Screenshots

| Direct solution, with a checked answer | Socratic mode |
|---|---|
| ![A worked solution of 4x - 7 = 9 with the note "Answer checked"](docs/screenshots/direct-solution.png) | ![The tutor asks which two numbers have a product of 12 and a sum of -7](docs/screenshots/socratic-mode.png) |

| Checking the text read from a photo | Slovenian, on a phone |
|---|---|
| ![A photo above the text box, with a warning about an unreadable symbol](docs/screenshots/photo-review.png) | <img src="docs/screenshots/mobile-slovenian.png" alt="A Slovenian solution on a phone, with the note Odgovor preverjen" width="300"> |

The [welcome screen](docs/screenshots/welcome.png) is also available.

*The pictures show the real interface with recorded Gemini replies, not live requests. The Socratic
part of the demo GIF is one complete, unedited conversation with `gemini-3.5-flash-lite`; the
student's messages, including the two mistakes, were planned, and the waiting times are shortened.
The "Answer checked" notes come from running the real SymPy check on the replies. In the photo
picture, the worksheet is a generated sample and its transcription was prepared by hand, so it does
not show how well photos are read.*

## Tech stack

| Area | Technologies |
|---|---|
| Frontend | React 19, Vite, plain CSS with design tokens, KaTeX, react-markdown |
| Backend | Python, FastAPI, Pydantic, SymPy |
| AI | Google Gemini (`google-genai`), behind a replaceable provider interface |
| Quality | Vitest, React Testing Library, pytest, oxlint, GitHub Actions |

## Architecture

```
Browser (React)                          FastAPI backend                        Gemini API
───────────────                          ───────────────                        ──────────
conversation  ── POST /api/chat ───────► validate, build the prompt ──────────► model
                                         check the answer (SymPy) ◄──────────── reply
              ◄── reply + check result ──

photo, resized ── POST /api/transcribe ► check the image ─────────────────────► model
in the browser ◄── text to review ────── clean the text ◄────────────────────── text
```

Some decisions behind it:

- **The API key stays on the server.** The browser only talks to the backend, and every error
  reaches it as a short code that the interface translates.
- **Model output is never executed.** A small, restricted parser reads the math. Anything it
  does not clearly recognize is "unsupported" and shows no badge; it never guesses.
- **The student confirms every photo.** The photo is shown next to the text box, unreadable
  symbols are marked `[?]`, and the app asks before sending a text that still contains one.
  The tutor and SymPy only see the confirmed text.
- **Student input is not lost.** Removing or replacing a photo never deletes text, a cancelled
  reading cannot change the text later, and a failed message goes back into the text box.
- **Language detection does not guess.** Slovenian shares many math words with Croatian and
  Serbian ("izračunaj", "koliko"). Only words that are clearly Slovenian decide the reply
  language; otherwise the interface language does.

<details>
<summary>Project structure</summary>

```
backend/
  main.py              API endpoints, CORS, error handling
  schemas.py           request/response models and limits (the contract with the frontend)
  prompts.py           tutoring and transcription prompts, language and LaTeX rules
  language.py          detects the language of a message (English / Slovenian / unknown)
  transcription.py     photo input: checks the image, cleans the transcribed text
  config.py            settings from backend/.env
  verification/        independent answer checking with SymPy (parser, LaTeX, comparison)
  providers/           AI provider interface and the Gemini implementation
  evaluation/          fixed problem set and checks for comparing prompts and models
  tests/
frontend/src/
  App.jsx              app state and the send / photo flows
  api.js               the only file that talks to the backend
  conversation.js      messages and what is sent to the backend
  imageUpload.js       photo input: checks, resizes and re-encodes a photo
  photoText.js         photo input: the "[?]" mark, adding the text to the input box
  components/          Header, ModeSelector, ChatWindow, MessageInput, PhotoPreview, MathMarkdown, Icons
  i18n/                English and Slovenian texts
docs/                  API reference, evaluation guide, screenshots
```

To add another AI provider, write `providers/<name>.py` implementing `AIProvider`, register it
in `providers/__init__.py` and set `AI_PROVIDER=<name>`.

</details>

More detail: [API reference](docs/API.md) · [Evaluating prompts and models](docs/EVALUATION.md)

## Run it locally

You need Python 3.11+, Node.js 22.13+ (22.x) or 24+, and a Gemini API key.

### 1. Install

```bash
# Backend
cd backend
python -m venv ../.venv
source ../.venv/Scripts/activate     # Windows, Git Bash
# ..\.venv\Scripts\Activate.ps1      # Windows, PowerShell (use this line instead)
# source ../.venv/bin/activate       # macOS / Linux (use this line instead)
pip install -r requirements-dev.txt  # or requirements.txt, without the test tools

# Frontend
cd ../frontend
npm install
```

### 2. Add your Gemini API key

1. Open [Google AI Studio](https://aistudio.google.com), sign in and choose **Get API key**.
2. From the project folder, copy the template: `cp backend/.env.example backend/.env`
3. Put your key in `backend/.env`, after `GEMINI_API_KEY=`. Check in AI Studio that your account
   has quota for the model in `GEMINI_MODEL`.

`backend/.env` is ignored by Git. **Never commit or share a real API key.**

<details>
<summary>All settings</summary>

| Variable | Default | Meaning |
|---|---|---|
| `AI_PROVIDER` | `gemini` | Which AI provider to use |
| `GEMINI_API_KEY` | *(none)* | Your Gemini API key – **required** |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Gemini model ID |
| `AI_TIMEOUT_SECONDS` | `45` | How long the backend waits for the AI |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated web addresses allowed to call the API from a browser (`*` is refused) |

Restart the backend after changing `.env`. The frontend calls `http://127.0.0.1:8000`; to use
another address, set `VITE_API_URL` (e.g. in `frontend/.env.local`).

</details>

### 3. Start

```bash
# Terminal 1 – backend (with the virtual environment active)
cd backend
uvicorn main:app --reload

# Terminal 2 – frontend
cd frontend
npm run dev
```

Open http://localhost:5173. The header shows **Online** when everything is ready, **AI not
configured** when the key is missing, and **Offline** when the backend is not running.

> **Privacy:** problems and photos are sent to Google Gemini, and on the free tier Google may use
> them to improve its products. Do not include personal information; photograph only the problem.
> The app itself does not store or log conversations or photos. Before upload, the browser
> shrinks the photo and removes its metadata, such as the GPS location.

## Tests

```bash
cd backend
pytest

cd ../frontend
npm test
npm run lint
npm run build
```

There are more than 1,000 backend tests and more than 180 frontend tests. They use fake AI
providers, so they need no API key and never call Gemini. GitHub Actions runs all of these
commands on every push to `main` and on pull requests.

## Limitations

- **Photo input is experimental.** The whole flow is tested, but with prepared AI answers.
  How well it reads real photos, handwriting and Slovenian handwriting **has not been verified yet**.
  HEIC photos are not accepted directly.
- **A misread photo can still get "Answer checked".** The check covers the text that was sent, so
  the student must compare that text with the photo.
- **Answer checking is limited** to the problem types above, in Direct mode, for the first
  message of a conversation. It checks the final answer, not the steps. Most other replies show
  no badge.
- **The Socratic tutor can still make mistakes.** It is instructed to check every answer against all
  conditions before confirming it, but this depends on the AI model; SymPy does not check it.
- **Some short Slovenian messages are ambiguous.** "Izračunaj 3/4 + 5/6" is also Croatian and
  Serbian, so it is answered in the interface language.
- **The Slovenian texts** still need a review by a native speaker.
- **Conversations are not saved.** Reloading the page clears them.
- **It is not ready for public hosting.** There is no login or rate limiting, so anyone could
  use up the API quota. A service for students under 18 would also need an AI provider whose
  terms allow it.

## Possible next steps

Testing with real handwritten photos, practice exercises with checked answers, saved
conversations in the browser, streaming replies.

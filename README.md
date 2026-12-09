# AI Math Tutor

A step-by-step math tutor for high-school students, available in English and Slovenian.
Students type a math problem and choose between two modes:

- **Direct mode** – shows the full solution step by step with the final answer.
- **Socratic mode** – guides the student with questions and hints instead of giving the answer.

The interface is available in English (default) and Slovenian. The tutor will answer in the
language the student writes in.

**Tech stack:** Python + FastAPI (backend), React + Vite (frontend), Gemini API (AI model), KaTeX (formulas).

> 🚧 Work in progress – the chat interface and backend connection work; the tutor currently
> sends a placeholder reply. AI explanations are coming next.

## Project structure

```
backend/    FastAPI API (main.py) – endpoints /health and POST /api/chat
frontend/   React app (Vite) – chat interface, EN/SL translations in src/i18n/
docs/       Local planning notes (not committed)
```

Run the backend and the frontend at the same time, in two separate terminals.

## Running the backend

```bash
cd backend
python -m venv ../.venv          # first time only
source ../.venv/Scripts/activate # Windows, Git Bash
# ..\.venv\Scripts\Activate.ps1  # Windows, PowerShell (use this line instead)
pip install -r requirements.txt  # first time only
uvicorn main:app --reload
```

Then open http://127.0.0.1:8000/health – you should see `{"status": "ok"}`.
Interactive API documentation is available at http://127.0.0.1:8000/docs.

## Running the frontend

Requires Node.js 20.19+ or 22.12+.

```bash
cd frontend
npm install      # first time only
npm run dev
```

Then open http://localhost:5173. The green "Online" dot means the frontend can reach the backend.

Other commands: `npm run lint` (check code), `npm run build` (production build).

## API

`POST /api/chat`

```json
{
  "mode": "direct",
  "ui_language": "en",
  "messages": [{ "role": "user", "content": "Solve 2x + 3 = 7" }]
}
```

`mode` is `direct` or `socratic`. `messages` is the whole conversation so far, oldest first,
and the last message must come from the user. The response is `{ "reply": "..." }`.

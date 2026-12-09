# AI Math Tutor

A step-by-step math tutor for high-school students, available in English and Slovenian.
Students type a math problem and choose between two modes:

- **Direct mode** – shows the full solution step by step with the final answer.
- **Socratic mode** – guides the student with questions and hints instead of giving the answer.

**Tech stack:** Python + FastAPI (backend), React (frontend), Gemini API (AI model), KaTeX (formulas).

> 🚧 Work in progress – currently only the basic backend is set up.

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

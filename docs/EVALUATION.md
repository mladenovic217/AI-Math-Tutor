# Evaluating prompts and models

`backend/evaluation/` contains a fixed set of 29 problems (`problems.json`) in English and
Slovenian, for both tutoring modes. It includes:
- language-fallback cases
- a language switch in the middle of a conversation
- Socratic follow-up turns: correct answers, wrong signs, answers that meet only one of two
  conditions, and a clarification question
- a student asking for the answer directly
- incomplete or off-topic questions

Each reply is checked automatically (`checks.py`):
- **Every reply:** reply language, no praise or filler, no repeated internal language note, only
  `$...$` / `$$...$$` math delimiters.
- **Direct:** LaTeX final answer with the correct label, and a first step that does more than
  repeat the problem.
- **Socratic:** exactly one question, the answer not revealed, a wrong answer not confirmed and its
  mistake named, and a correct answer not rejected.
- **Slovenian:** the decimal comma and no dual forms.

The checks catch rule violations; the quality of the explanation still needs a manual review.

The runner makes **real API calls** (it uses quota) and is never run by `pytest`:

```bash
cd backend
python -m evaluation.run_evaluation --list                    # show problems, no API calls
python -m evaluation.run_evaluation --smoke                   # 8 representative problems
python -m evaluation.run_evaluation --smoke --model gemini-3.8-flash
python -m evaluation.run_evaluation --ids en-direct-linear,sl-direct-fractions
python -m evaluation.run_evaluation --all                     # all 29 problems
```

It waits 5 seconds between requests (`--delay`). It records AI errors (e.g. 503) without stopping, and marks
replies the model cut off. Reports are written to `backend/evaluation/results/`, which is
ignored by Git.

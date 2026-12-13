"""Run evaluation problems against a real AI model and write a local report.

This makes REAL API calls (it uses quota). It is never run by pytest.
Run from the backend folder, for example:

    python -m evaluation.run_evaluation --list
    python -m evaluation.run_evaluation --smoke
    python -m evaluation.run_evaluation --smoke --model gemini-3.8-flash
    python -m evaluation.run_evaluation --ids en-direct-linear,sl-direct-fractions

The API key is read from backend/.env and never printed. Reports are written to
backend/evaluation/results/ (ignored by Git).
"""

import argparse
import dataclasses
import json
import sys
import time
from datetime import datetime
from pathlib import Path

from config import load_settings
from evaluation.checks import CheckResult, run_checks
from prompts import add_tutor_notes, build_system_prompt
from providers import AIProvider, AIProviderError, ChatMessage, get_provider

EVALUATION_DIR = Path(__file__).resolve().parent
PROBLEMS_FILE = EVALUATION_DIR / "problems.json"
RESULTS_DIR = EVALUATION_DIR / "results"


@dataclasses.dataclass
class ProblemResult:
    problem: dict
    reply: str | None
    error_code: str | None
    seconds: float
    checks: list[CheckResult]
    # True if the model stopped before the end of its answer (e.g. maximum length).
    incomplete: bool = False

    @property
    def passed(self) -> int:
        return sum(check.passed for check in self.checks)


def load_problems(path: Path = PROBLEMS_FILE) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["problems"]


def select_problems(problems: list[dict], ids: list[str] | None, smoke: bool, run_all: bool) -> list[dict]:
    if ids:
        by_id = {p["id"]: p for p in problems}
        unknown = [i for i in ids if i not in by_id]
        if unknown:
            raise SystemExit(f"Unknown problem id(s): {', '.join(unknown)}")
        return [by_id[i] for i in ids]
    if smoke:
        return [p for p in problems if p.get("smoke")]
    if run_all:
        return problems
    raise SystemExit("Choose which problems to run: --smoke, --ids ... or --all (or --list to see them).")


def run_problem(provider: AIProvider, problem: dict) -> ProblemResult:
    """Send one problem to the provider and check the reply. AI errors are recorded, not raised."""
    system_prompt = build_system_prompt(problem["mode"], problem["ui_language"])
    messages = [ChatMessage(m["role"], m["content"]) for m in problem["messages"]]
    # Exactly like the app (main.py): the latest message gets the internal notes.
    messages[-1] = ChatMessage(
        "user",
        add_tutor_notes(
            messages[-1].content, problem["mode"], problem["ui_language"], is_follow_up=len(messages) > 1
        ),
    )
    started = time.monotonic()
    try:
        reply = provider.generate_reply(system_prompt, messages)
    except AIProviderError as error:
        return ProblemResult(problem, None, error.error_code, time.monotonic() - started, [])
    seconds = time.monotonic() - started
    return ProblemResult(problem, reply.text, None, seconds, run_checks(problem, reply.text), reply.incomplete)


def write_report(results: list[ProblemResult], model: str, path: Path) -> None:
    """Write a Markdown report with a summary table and every reply for manual review."""
    total_checks = sum(len(r.checks) for r in results)
    passed_checks = sum(r.passed for r in results)
    errors = sum(r.error_code is not None for r in results)
    lines = [
        f"# Evaluation report – {model}",
        "",
        f"- Date: {datetime.now():%Y-%m-%d %H:%M}",
        f"- Problems: {len(results)} (errors: {errors})",
        f"- Automatic checks passed: {passed_checks}/{total_checks}",
        "",
        "| Problem | Mode | Lang | Result | Time | Failed checks |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        p = r.problem
        if r.error_code:
            result, failed = f"ERROR `{r.error_code}`", "–"
        else:
            result = f"{r.passed}/{len(r.checks)}"
            failed = ", ".join(c.name for c in r.checks if not c.passed) or "–"
            if r.incomplete:
                result += " (cut off)"
        lines.append(f"| `{p['id']}` | {p['mode']} | {p['expected_language']} | {result} | {r.seconds:.1f}s | {failed} |")

    for r in results:
        p = r.problem
        lines += ["", "---", "", f"## `{p['id']}`", "", f"*{p.get('notes', '')}*", ""]
        lines.append(f"**Student:** {p['messages'][-1]['content']}")
        lines += ["", "**Reply:**", ""]
        if r.error_code:
            lines.append(f"> ERROR: `{r.error_code}`")
        else:
            lines += [f"> {line}" if line else ">" for line in r.reply.splitlines()]
            if r.incomplete:
                lines += ["", "**Warning:** the model stopped before the end of this reply (cut off)."]
            lines += ["", "**Checks:**", ""]
            for c in r.checks:
                mark = "✅" if c.passed else "❌"
                lines.append(f"- {mark} `{c.name}`" + (f" – {c.detail}" if c.detail else ""))
        lines += ["", "**Manual review:** _(quality of explanation, correctness, wording)_"]

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate tutor replies with a real AI model.")
    parser.add_argument("--model", help="Model ID to test (default: GEMINI_MODEL from backend/.env)")
    parser.add_argument("--smoke", action="store_true", help="Run only the representative subset")
    parser.add_argument("--ids", help="Comma-separated problem ids to run")
    parser.add_argument("--all", action="store_true", help="Run all problems")
    parser.add_argument("--delay", type=float, default=5.0, help="Seconds to wait between requests (free-tier limits)")
    parser.add_argument("--list", action="store_true", help="List problems and exit (no API calls)")
    args = parser.parse_args(argv)

    problems = load_problems()
    if args.list:
        for p in problems:
            print(f"{'*' if p.get('smoke') else ' '} {p['id']:36} {p['mode']:9} ui={p['ui_language']} expect={p['expected_language']}")
        print("\n* = part of --smoke")
        return 0

    selected = select_problems(problems, args.ids.split(",") if args.ids else None, args.smoke, args.all)
    settings = load_settings()
    if args.model:
        settings = dataclasses.replace(settings, gemini_model=args.model)
    provider = get_provider(settings)  # raises AINotConfiguredError without a key
    model = settings.gemini_model

    print(f"Model: {model} | problems: {len(selected)} | delay: {args.delay}s (real API calls)")
    results = []
    for index, problem in enumerate(selected):
        if index:
            time.sleep(args.delay)
        result = run_problem(provider, problem)
        status = f"ERROR {result.error_code}" if result.error_code else f"{result.passed}/{len(result.checks)} checks"
        print(f"  {problem['id']:36} {status:16} {result.seconds:5.1f}s")
        results.append(result)

    report = RESULTS_DIR / f"{datetime.now():%Y%m%d-%H%M%S}_{model}.md"
    write_report(results, model, report)
    print(f"\nReport: {report}")
    return 1 if any(r.error_code for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())

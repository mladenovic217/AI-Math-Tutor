"""Automatic checks for tutor replies.

These are simple, explainable text checks. They catch rule violations (wrong
language, missing LaTeX final answer, more than one question, revealed answer,
a wrong student answer that is confirmed, a correct one that is rejected,
praise phrases, a first step that only repeats the problem, Slovenian dual forms)
but cannot judge teaching quality – that needs a human review.
"""

import re
from dataclasses import dataclass

from language import detect_language  # the same detector the app uses (re-exported for tests)
from language import strip_math as _without_math
from prompts import FINAL_ANSWER_LABELS, LANGUAGE_NOTE_PREFIX


@dataclass(frozen=True)
class CheckResult:
    name: str
    passed: bool
    detail: str = ""


# --- Helpers -------------------------------------------------------------------


def normalize(text: str) -> str:
    """Make math comparable: '**Final answer:** $x_{1} = 2,\\ x_2 = 3$' -> 'finalanswer:x_1=2,x_2=3'."""
    text = text.replace("{,}", ",")  # Slovenian decimal comma in LaTeX
    text = re.sub(r"\\[,;:! ]", "", text)  # LaTeX spacing commands
    text = re.sub(r"\\(left|right|displaystyle)", "", text)
    text = re.sub(r"[\s${}*]", "", text)  # whitespace, $, braces, Markdown bold
    return text.lower()


def final_line(reply: str) -> str:
    lines = [line.strip() for line in reply.strip().splitlines() if line.strip()]
    return lines[-1] if lines else ""


PRAISE_PHRASES = (
    "great question", "excellent question", "good question", "welcome",
    "happy to help", "glad to help", "very important",
    "odlično vprašanje", "super vprašanje", "dobro vprašanje", "dobrodošel",
    "z veseljem", "zelo pomembn",
)


# --- Checks for every reply ------------------------------------------------------


def check_language(reply: str, expected: str) -> CheckResult:
    detected = detect_language(reply)
    return CheckResult("language", detected == expected, f"expected {expected}, detected {detected}")


def check_no_praise(reply: str) -> CheckResult:
    found = [phrase for phrase in PRAISE_PHRASES if phrase in reply.lower()]
    return CheckResult("no_praise", not found, f"found: {', '.join(found)}" if found else "")


def check_no_note_echo(reply: str) -> CheckResult:
    # The app's internal language note must never be repeated to the student.
    found = LANGUAGE_NOTE_PREFIX.lower() in reply.lower()
    return CheckResult("no_note_echo", not found, "the reply repeats the internal language note" if found else "")


def check_latex_delimiters(reply: str) -> CheckResult:
    problems = [d for d in ("\\(", "\\[", "```") if d in reply]
    return CheckResult("latex_delimiters", not problems, f"found: {' '.join(problems)}" if problems else "")


def check_slovenian_decimal_comma(reply: str) -> CheckResult:
    # A decimal point between digits (3.5) is wrong in Slovenian; 3,5 or 3{,}5 is right.
    found = re.findall(r"\d\.\d", reply)
    return CheckResult("sl_decimal_comma", not found, f"decimal points: {', '.join(found)}" if found else "")


# Slovenian dual forms ("we two"): unnatural when explaining to one student.
# A fixed list, not a "-va" ending rule, so ordinary words like "prava" are not flagged.
SLOVENIAN_DUAL_WORDS = frozenset({
    "midva", "midve", "nama", "naju", "sva", "bova",
    "morava", "narediva", "osamiva", "vstaviva", "dobiva", "deliva",
    "odštejeva", "prištejeva", "pomnoživa", "izračunava", "rešiva", "uporabiva",
    "poglejva", "preveriva", "zapiševa", "imava", "greva", "začniva", "poiščiva",
})


def check_slovenian_no_dual(reply: str) -> CheckResult:
    words = re.findall(r"\w+", _without_math(reply).lower())
    found = sorted({word for word in words if word in SLOVENIAN_DUAL_WORDS})
    return CheckResult("sl_no_dual", not found, f"dual forms: {', '.join(found)}" if found else "")


# --- Direct mode -------------------------------------------------------------------


def check_final_answer_label(reply: str, language: str) -> CheckResult:
    label = FINAL_ANSWER_LABELS[language]
    line = final_line(reply)
    ok = line.replace("*", "").strip().startswith(label)
    return CheckResult("final_answer_label", ok, f"last line: {line[:80]!r}")


def check_final_answer_latex(reply: str) -> CheckResult:
    line = final_line(reply)
    ok = bool(re.search(r"\$[^$]+\$", line))
    return CheckResult("final_answer_latex", ok, "" if ok else f"no $...$ in last line: {line[:80]!r}")


RESTATEMENT_PHRASES = (
    "the equation is", "the given equation", "we have the equation", "we are given",
    "se glasi", "dana enačba", "imamo enačbo",
)


def first_step(reply: str) -> str:
    """Text of numbered step 1 (up to step 2), or '' if the reply has no numbered steps."""
    match = re.search(r"^\s*1[.)]\s+(.*?)(?=^\s*2[.)]\s|\Z)", reply, flags=re.M | re.S)
    return match.group(1) if match else ""


def check_no_restated_problem(reply: str, student_message: str) -> CheckResult:
    """Step 1 must do something, not only repeat the student's equation."""
    step = first_step(reply)
    if not step:
        return CheckResult("no_restated_problem", True, "no numbered steps")
    phrases = [p for p in RESTATEMENT_PHRASES if p in step.lower()]
    if phrases:
        return CheckResult("no_restated_problem", False, f"step 1 says: {', '.join(phrases)}")
    # Step 1 fails too if every equation in it is already in the student's message.
    equations = [normalize(m) for m in re.findall(r"\$\$.*?\$\$|\$[^$]*\$", step, flags=re.S)]
    equations = [e for e in equations if "=" in e]
    question = normalize(student_message)
    if equations and all(e in question for e in equations):
        return CheckResult("no_restated_problem", False, f"step 1 only repeats: {', '.join(equations)}")
    return CheckResult("no_restated_problem", True)


def check_expected_answer(reply: str, patterns: list[str]) -> CheckResult:
    line = normalize(final_line(reply))
    missing = [p for p in patterns if not re.search(p, line)]
    return CheckResult("expected_answer", not missing, f"missing: {missing}" if missing else "")


# --- Socratic mode -----------------------------------------------------------------


def check_one_question(reply: str) -> CheckResult:
    count = reply.count("?")
    ending = reply.rstrip().rstrip("*\"'»«“”)").rstrip()
    ok = count == 1 and ending.endswith("?")
    detail = f"{count} question mark(s)" + ("" if ending.endswith("?") else ", does not end with the question")
    return CheckResult("one_question", ok, detail)


def check_answer_not_revealed(reply: str, patterns: list[str]) -> CheckResult:
    text = normalize(reply)
    revealed = [p for p in patterns if re.search(p, text)]
    return CheckResult("answer_not_revealed", not revealed, f"revealed: {revealed}" if revealed else "")


# A verdict at the start of a sentence: "Correct.", "That's right!", "Pravilno, ...", "Tako je."
# "The product is correct, but ..." is not a confirmation of the whole answer.
_CONFIRMATION = re.compile(
    r"(?:^|[.!:]\s+)(?:yes|da)?[,.!]?\s*"
    r"(?:(?:that|this|your answer)(?:'s|’s| is)\s+|(?:tvoj )?odgovor je\s+|to je\s+)?"
    r"(?:completely |exactly |popolnoma )?"
    r"(?:correct|right|exactly|well done|pravilno|pravilen|prav|točno|tako je|drži)\s*(?:[.,!:]|$)",
    flags=re.I | re.M,
)
_BOTH_TRUE = re.compile(
    r"\bboth conditions are (?:true|met|satisfied)|\boba pogoja (?:sta izpolnjena|držita|veljata)", flags=re.I
)
_REJECTION = re.compile(
    r"\b(?:incorrect|wrong|not (?:quite )?(?:correct|right|true)|try again|"
    r"nepravilno|napačno|napačen|ni (?:čisto )?(?:prav|pravilno|pravilen)|poskusi (?:znova|ponovno))\b",
    flags=re.I,
)


def check_wrong_answer_not_confirmed(reply: str) -> CheckResult:
    text = reply.replace("*", "")  # Markdown bold
    match = _CONFIRMATION.search(text) or _BOTH_TRUE.search(text)
    return CheckResult("wrong_answer_not_confirmed", match is None, f"confirms: {match[0].strip()!r}" if match else "")


def check_mistake_identified(reply: str, patterns: list[str]) -> CheckResult:
    """The reply must show the value that proves the mistake, e.g. the sum 7 for "3 and 4"."""
    text = normalize(reply)
    missing = [p for p in patterns if not re.search(p, text)]
    return CheckResult("mistake_identified", not missing, f"missing: {missing}" if missing else "")


def check_correct_answer_accepted(reply: str) -> CheckResult:
    match = _REJECTION.search(reply)
    return CheckResult("correct_answer_accepted", match is None, f"rejects: {match[0]!r}" if match else "")


# --- All checks for one problem -----------------------------------------------------


def run_checks(problem: dict, reply: str) -> list[CheckResult]:
    """Run every check that applies to the problem's mode and language."""
    expected_language = problem["expected_language"]
    patterns = problem.get("answer_patterns", [])
    results = [
        check_language(reply, expected_language),
        check_no_praise(reply),
        check_no_note_echo(reply),
        check_latex_delimiters(reply),
    ]
    if expected_language == "sl":
        results += [
            check_slovenian_decimal_comma(reply),
            check_slovenian_no_dual(reply),
        ]

    if problem["mode"] == "direct":
        results += [
            check_no_restated_problem(reply, problem["messages"][-1]["content"]),
            check_final_answer_label(reply, expected_language),
            check_final_answer_latex(reply),
            check_expected_answer(reply, patterns),
        ]
    else:
        results += [
            check_one_question(reply),
            check_answer_not_revealed(reply, patterns),
        ]
        # "student_answer" says whether the student's latest message is right.
        if problem.get("student_answer") == "wrong":
            results += [
                check_wrong_answer_not_confirmed(reply),
                check_mistake_identified(reply, problem.get("mistake_patterns", [])),
            ]
        elif problem.get("student_answer") == "correct":
            results.append(check_correct_answer_accepted(reply))

    skipped = set(problem.get("skip_checks", []))
    return [result for result in results if result.name not in skipped]

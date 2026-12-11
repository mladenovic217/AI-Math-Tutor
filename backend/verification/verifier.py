"""Check a tutor's final answer with SymPy.

verify(problem_message, reply) returns one of:
    verified     – the final answer is mathematically correct
    mismatch     – the final answer is wrong (or contradicts itself)
    unsupported  – the problem or the answer is not something we can check safely

It never raises: any unexpected error becomes "unsupported" (and is logged), so
verification can never break a chat reply.
"""

import logging
from dataclasses import dataclass
from typing import Literal

import sympy

from verification.extract import (
    AnswerValue,
    EquationProblem,
    FinalAnswer,
    Problem,
    ValueProblem,
    read_final_answer,
    read_problem,
)
from verification.parser import UnsupportedExpression, same_value

logger = logging.getLogger("ai_math_tutor.verification")

Status = Literal["verified", "mismatch", "unsupported"]

# Short, stable reason codes (for logs, the evaluation report and later the UI).
REASON_PROBLEM_NOT_RECOGNIZED = "problem_not_recognized"
REASON_PROBLEM_NOT_SUPPORTED = "problem_not_supported"
REASON_NO_FINAL_ANSWER = "no_final_answer"
REASON_ANSWER_NOT_RECOGNIZED = "answer_not_recognized"
REASON_ANSWER_DIFFERS = "answer_differs"
REASON_INCONSISTENT_ANSWER = "inconsistent_answer"
REASON_INTERNAL_ERROR = "internal_error"
REASON_NOT_DIRECT_MODE = "not_direct_mode"
REASON_INCOMPLETE_REPLY = "incomplete_reply"
REASON_FOLLOW_UP_MESSAGE = "follow_up_message"
REASON_COMPARISON_UNDECIDED = "comparison_undecided"


@dataclass(frozen=True)
class VerificationResult:
    status: Status
    reason: str | None = None
    # Human-readable details for logs and the evaluation report only. Never sent
    # to the browser: in Socratic mode they could reveal the answer.
    expected: str | None = None
    found: str | None = None


# --- Solving ------------------------------------------------------------------


@dataclass(frozen=True)
class Expected:
    values: list[sympy.Expr]  # empty = no real solution


def solve(problem: Problem) -> Expected:
    """The correct result of a supported problem, or raise UnsupportedExpression."""
    if isinstance(problem, ValueProblem):
        if not problem.expected.is_real:
            raise UnsupportedExpression("not a real number")
        return Expected([problem.expected])

    polynomial = sympy.Poly(sympy.expand(problem.lhs - problem.rhs), problem.variable)
    degree = polynomial.degree()
    if degree <= 0:
        if polynomial.is_zero:
            # Every number is a solution (e.g. x + 1 = x + 1): not supported yet.
            raise UnsupportedExpression("identity")
        return Expected([])  # e.g. x + 1 = x + 2: no solution
    if degree > 2:
        raise UnsupportedExpression("only linear and quadratic equations are supported")
    roots = sympy.roots(polynomial)  # exact for degree 1 and 2: {root: multiplicity}
    if sum(roots.values()) != degree:
        raise UnsupportedExpression("could not find all roots")
    if any(root.is_real is None for root in roots):
        # SymPy cannot tell whether a root is real: do not drop it silently.
        raise UnsupportedExpression("cannot decide whether a root is real")
    return Expected(sorted((root for root in roots if root.is_real), key=float))


# --- Comparing ------------------------------------------------------------------


def _matches(claimed: AnswerValue, correct: sympy.Expr) -> bool:
    """Raises UnsupportedExpression if an exact equality cannot be decided."""
    if claimed.tolerance is not None:
        return bool(abs(sympy.N(claimed.value - correct, 50)) <= claimed.tolerance)
    return same_value(claimed.value, correct)


def compare(expected: Expected, answer: FinalAnswer) -> bool:
    """True if the answer states exactly the expected set of results.

    Raises UnsupportedExpression if a needed equality cannot be decided: an
    unproven equality is neither "verified" nor "mismatch".
    """
    if answer.no_solution:
        return not expected.values
    if not expected.values:
        return False
    # Every claimed value is a correct result, and every correct result is claimed
    # (a double root may be written once or twice).
    every_claim_correct = all(any(_matches(c, e) for e in expected.values) for c in answer.values)
    every_result_claimed = all(any(_matches(c, e) for c in answer.values) for e in expected.values)
    return every_claim_correct and every_result_claimed


def _show(expected: Expected) -> str:
    return "no real solution" if not expected.values else ", ".join(sympy.sstr(v) for v in expected.values)


def _show_answer(answer: FinalAnswer) -> str:
    if answer.no_solution:
        return "no real solution"
    return ", ".join(
        ("≈" if a.tolerance is not None else "") + sympy.sstr(a.value) for a in answer.values
    )


# --- Entry point ------------------------------------------------------------------


def verify_chat_reply(
    mode: str, problem_message: str, reply: str, *, incomplete: bool, first_student_message: bool
) -> VerificationResult:
    """Verification for one /api/chat reply.

    Only complete Direct-mode replies to the student's first message are checked:
    a Socratic reply has no final answer on purpose, a cut-off reply may not have
    reached it, and a later message ("x = 2", "5x = 20") is often a step or a
    question about the original problem, not a new problem.
    """
    if mode != "direct":
        return VerificationResult("unsupported", REASON_NOT_DIRECT_MODE)
    if incomplete:
        return VerificationResult("unsupported", REASON_INCOMPLETE_REPLY)
    if not first_student_message:
        return VerificationResult("unsupported", REASON_FOLLOW_UP_MESSAGE)
    return verify(problem_message, reply)


def verify(problem_message: str, reply: str) -> VerificationResult:
    """Verify the final answer of a Direct-mode reply to problem_message."""
    try:
        return _verify(problem_message, reply)
    except Exception:  # never let verification break a reply
        logger.exception("Unexpected error during answer verification")
        return VerificationResult("unsupported", REASON_INTERNAL_ERROR)


def _verify(problem_message: str, reply: str) -> VerificationResult:
    try:
        problem = read_problem(problem_message)
    except UnsupportedExpression:
        return VerificationResult("unsupported", REASON_PROBLEM_NOT_RECOGNIZED)
    try:
        expected = solve(problem)
    except UnsupportedExpression:
        return VerificationResult("unsupported", REASON_PROBLEM_NOT_SUPPORTED)

    try:
        answer = read_final_answer(reply)
    except UnsupportedExpression as error:
        reason = REASON_NO_FINAL_ANSWER if "no final answer" in str(error) else REASON_ANSWER_NOT_RECOGNIZED
        return VerificationResult("unsupported", reason, expected=_show(expected))

    if isinstance(problem, EquationProblem) and answer.variables - {problem.variable.name}:
        # The answer names another unknown than the problem: do not guess.
        return VerificationResult("unsupported", REASON_ANSWER_NOT_RECOGNIZED, expected=_show(expected))

    found = _show_answer(answer)
    if answer.inconsistent:
        return VerificationResult("mismatch", REASON_INCONSISTENT_ANSWER, _show(expected), found)
    try:
        correct = compare(expected, answer)
    except UnsupportedExpression:
        return VerificationResult("unsupported", REASON_COMPARISON_UNDECIDED, _show(expected), found)
    if correct:
        return VerificationResult("verified", None, _show(expected), found)
    return VerificationResult("mismatch", REASON_ANSWER_DIFFERS, _show(expected), found)

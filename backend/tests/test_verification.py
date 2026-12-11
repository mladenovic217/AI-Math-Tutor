"""Tests for answer verification with SymPy (verification/).

Deterministic: fixed problems and fixed tutor replies, no AI provider, no network.
"""

import builtins

import pytest
import sympy

from verification import verify, verify_chat_reply
from verification.extract import (
    EquationProblem,
    ValueProblem,
    final_answer_text,
    read_final_answer,
    read_problem,
)
from verification.parser import UnsupportedExpression


def reply(final_line: str, label: str = "**Final answer:**") -> str:
    """A typical Direct-mode reply ending with the final-answer line."""
    return f"We look for $x$.\n\n1. Some step.\n2. Check.\n\n{label} {final_line}"


def sl_reply(final_line: str) -> str:
    return reply(final_line, "**Končni odgovor:**")


# --- Linear equations -------------------------------------------------------------


@pytest.mark.parametrize(
    "problem, answer",
    [
        ("Solve 4x - 7 = 9", "$x = 4$"),
        ("Solve 4x - 7 = 9", "$x = 4$."),
        ("Reši enačbo 3(x + 2) = 21", "$x = 5$"),
        ("Reši enačbo 0,5x = 1,75", "$x = 3{,}5$"),
        ("Reši enačbo 0,5x = 1,75", "$x = 3,5$"),
        ("Reši enačbo 0,5x = 1,75", r"$x = \frac{7}{2}$"),
        ("Solve 2x = 7", r"$x = \frac{7}{2} = 3.5$"),
        ("3x + 4 = 19", "$x = 5$"),
        ("Solve for x: 5x + 2 = 17", "$x = 3$"),
        ("Solve $2x + 3 = 7$", "$x = 2$"),
        (r"Solve $\frac{x}{2} + 1 = 4$", "$x = 6$"),
        ("Solve 2t − 4 = 0", "$t = 2$"),
        ("Solve 12 : 4 + x = 5", "$x = 2$"),  # ":" is division in Slovenian schools
        ("Solve x + 1 = x + 2", "There is no solution."),
    ],
)
def test_correct_linear_answers_are_verified(problem, answer):
    result = verify(problem, reply(answer) if "Reši" not in problem else sl_reply(answer))
    assert (result.status, result.reason) == ("verified", None)


@pytest.mark.parametrize(
    "problem, answer",
    [
        ("Solve 4x - 7 = 9", "$x = 5$"),
        ("Solve 4x - 7 = 9", "$x = -4$"),
        ("Reši enačbo 0,5x = 1,75", "$x = 3{,}6$"),
        ("Solve 2x = 7", "$x = 3$"),
        ("Solve 4x - 7 = 9", "There is no solution."),
        ("Solve x + 1 = x + 2", "$x = 1$"),
    ],
)
def test_wrong_linear_answers_are_mismatches(problem, answer):
    result = verify(problem, reply(answer))
    assert (result.status, result.reason) == ("mismatch", "answer_differs")


def test_self_contradicting_answer_is_a_mismatch():
    result = verify("Solve 2x = 7", reply(r"$x = \frac{7}{2} = 3$"))
    assert (result.status, result.reason) == ("mismatch", "inconsistent_answer")


# --- Quadratic equations ------------------------------------------------------------


@pytest.mark.parametrize(
    "problem, answer",
    [
        ("Solve x^2 - 7x + 10 = 0", r"$x_1 = 2,\ x_2 = 5$"),
        ("Solve x^2 - 7x + 10 = 0", r"$x_1 = 5$, $x_2 = 2$"),
        ("Solve x^2 - 7x + 10 = 0", r"$x = 2$ or $x = 5$"),
        ("Solve x^2 - 7x + 10 = 0", r"$x_{1} = 2 \quad x_{2} = 5$"),
        ("Solve x^2 - 7x + 10 = 0", r"$x = 2 \text{ or } x = 5$"),
        ("x^2 - 9 = 0", r"$x = \pm 3$"),
        ("x^2 - 9 = 0", r"$x_{1,2} = \pm 3$"),
        ("x² - 9 = 0", r"$x_1 = -3,\ x_2 = 3$"),
        ("Solve x^2 - 6x + 9 = 0", r"$x = 3$"),  # double root written once
        ("Solve x^2 - 6x + 9 = 0", r"$x_1 = x_2 = 3$"),
        ("Solve x^2 = 2", r"$x = \pm\sqrt{2}$"),
        ("Solve x^2 - 2x - 1 = 0", r"$x_{1,2} = 1 \pm \sqrt{2}$"),
        ("Solve x^2 - 2x - 1 = 0", r"$x_{1,2} = \frac{2 \pm \sqrt{8}}{2}$"),
        ("Solve x^2 = 2", r"$x = \pm\sqrt{2} \approx \pm 1.41$"),
        ("Solve x^2 = 2", r"$x_1 \approx 1.414,\ x_2 \approx -1.414$"),
        ("Solve 2x^2 = 8", r"$x_1 = -2,\ x_2 = 2$"),
        ("Solve (x - 1)(x + 4) = 0", r"$x_1 = 1,\ x_2 = -4$"),
        ("Solve x^2 + 4 = 0 in the real numbers.", "The equation has no real solutions."),
        (
            "Solve x^2 + 4 = 0 in the real numbers.",
            "The equation $x^2 + 4 = 0$ has no real solution.",
        ),
        ("Solve x^2 + 4 = 0", r"$x \in \emptyset$".replace(r"x \in ", "")),
    ],
)
def test_correct_quadratic_answers_are_verified(problem, answer):
    result = verify(problem, reply(answer))
    assert (result.status, result.reason) == ("verified", None)


@pytest.mark.parametrize(
    "problem, answer",
    [
        ("Solve x^2 - 7x + 10 = 0", r"$x_1 = 2,\ x_2 = 6$"),
        ("Solve x^2 - 7x + 10 = 0", r"$x = 2$"),  # one solution missing
        ("Solve x^2 - 7x + 10 = 0", r"$x_1 = 2,\ x_2 = 5,\ x_3 = 7$"),  # one too many
        ("x^2 - 9 = 0", r"$x = 3$"),  # forgot the negative root
        ("Solve x^2 = 2", r"$x = \pm 2$"),
        ("Solve x^2 = 2", r"$x_1 \approx 1.5,\ x_2 \approx -1.5$"),
        ("Solve x^2 + 4 = 0", r"$x = \pm 2$"),
        ("Solve x^2 - 1 = 0", "The equation has no real solutions."),
    ],
)
def test_wrong_quadratic_answers_are_mismatches(problem, answer):
    result = verify(problem, reply(answer))
    assert (result.status, result.reason) == ("mismatch", "answer_differs")


def test_slovenian_no_solution_is_verified():
    result = verify("Reši enačbo x^2 + 1 = 0", sl_reply("Enačba nima realnih rešitev."))
    assert result.status == "verified"


# --- Fractions --------------------------------------------------------------------


@pytest.mark.parametrize(
    "problem, answer",
    [
        ("Izračunaj 2/3 + 3/4 in rezultat zapiši kot okrajšan ulomek.", r"$\frac{17}{12}$"),
        ("Izračunaj 2/3 + 3/4 in rezultat zapiši kot okrajšan ulomek.", r"$1\frac{5}{12}$"),
        (
            "Izračunaj 2/3 + 3/4 in rezultat zapiši kot okrajšan ulomek.",
            r"$\frac{2}{3} + \frac{3}{4} = \frac{17}{12} = 1\frac{5}{12}$",
        ),
        ("Calculate 1/2 - 3/4", r"$-\frac{1}{4}$"),
        ("Calculate 1/2 - 3/4", r"$-\frac14$"),
        ("Calculate 2/3 * 9/4", r"$\frac{3}{2} = 1\frac12$"),
        ("Calculate (2/3) / (4/9)", r"$\frac{3}{2}$"),
        ("Simplify 6/8", r"$\frac{3}{4}$"),
        ("Calculate 1/3 + 1/6", r"$\frac{1}{2} = 0.5$"),
        ("Izračunaj 2,5 + 1/4", r"$2{,}75$"),
        ("What is $\\frac{1}{2} + \\frac{1}{3}$?", r"$\frac{5}{6}$"),
    ],
)
def test_correct_fraction_answers_are_verified(problem, answer):
    result = verify(problem, reply(answer))
    assert (result.status, result.reason) == ("verified", None)


@pytest.mark.parametrize(
    "problem, answer",
    [
        ("Izračunaj 2/3 + 3/4 in rezultat zapiši kot okrajšan ulomek.", r"$\frac{5}{7}$"),
        ("Izračunaj 2/3 + 3/4 in rezultat zapiši kot okrajšan ulomek.", r"$1\frac{5}{7}$"),
        ("Calculate 1/2 - 3/4", r"$\frac{1}{4}$"),  # sign error
        ("Calculate 1/3 + 1/6", r"$\frac{2}{9}$"),
    ],
)
def test_wrong_fraction_answers_are_mismatches(problem, answer):
    assert verify(problem, reply(answer)).status == "mismatch"


def test_mixed_number_is_not_read_as_multiplication():
    # 1\frac{5}{12} is 1 + 5/12 = 17/12, not 1 * 5/12.
    (value,) = read_final_answer(reply(r"$1\frac{5}{12}$")).values
    assert value.value == sympy.Rational(17, 12)
    (negative,) = read_final_answer(reply(r"$-1\frac{1}{2}$")).values
    assert negative.value == sympy.Rational(-3, 2)


# --- Percentages ------------------------------------------------------------------


@pytest.mark.parametrize(
    "problem, answer",
    [
        ("What is 15% of 80?", "$12$"),
        ("Calculate 20 % of 150", "$30$"),
        ("Koliko je 25 % od 60?", "$15$"),
        ("Izračunaj 12,5 % od 80.", "$10$"),
        ("Increase 80 by 15%", "$92$"),
        ("Decrease 80 by 15%", "$68$"),
        ("Zmanjšaj 200 za 10 %", "$180$"),
        ("Povečaj število 50 za 20 %", "$60$"),
        (
            "A jacket costs 80 euros. The price is reduced by 15%. What is the new price?",
            "The new price is $68$ €.",
        ),
        (
            "A jacket costs 80 euros. The price is reduced by 15%. What is the new price?",
            r"$68\,\text{€}$",
        ),
        ("Bunda stane 120 €. Cena se zniža za 25 %. Kolikšna je nova cena?", "$90$ €"),
        ("A bike costs 200 euros. The price is increased by 10%. What is the new price?", "$220$ euros"),
        ("Calculate 15% * 80", "$12$"),
    ],
)
def test_correct_percentage_answers_are_verified(problem, answer):
    result = verify(problem, reply(answer))
    assert (result.status, result.reason) == ("verified", None)


@pytest.mark.parametrize(
    "problem, answer",
    [
        ("What is 15% of 80?", "$15$"),
        ("Decrease 80 by 15%", "$92$"),  # increased instead of decreased
        (
            "A jacket costs 80 euros. The price is reduced by 15%. What is the new price?",
            "The new price is $12$ €.",  # the discount, not the new price
        ),
    ],
)
def test_wrong_percentage_answers_are_mismatches(problem, answer):
    assert verify(problem, reply(answer)).status == "mismatch"


# --- Unsupported problems: never guessed ----------------------------------------------


@pytest.mark.parametrize(
    "problem",
    [
        "Solve the system of equations: x + y = 10 and x - y = 4",
        "Kateti pravokotnega trikotnika merita 6 cm in 8 cm. Kolikšna je hipotenuza?",
        "Ana is 3 times as old as her brother. Together they are 24 years old. How old is Ana?",
        "Solve for x: 3x + 5 =",
        "Kdo je zmagal na zadnjem svetovnem prvenstvu v nogometu?",
        "If x = 3, what is 2x + 1?",  # "x = 3" is given, not asked
        "Solve x^3 - x = 0",  # cubic: not supported yet
        "Solve x + 1 = x + 1",  # every number is a solution
        "Solve sin(x) = 0",
        "Solve 1/x = 2",
        "2 + 2 = 4",  # no unknown
        "Solve x + y = 3",
        "Prištejem 3 in dobim 4x = 16.",  # a student's step, not a problem
        "A car costs 12,000 euros. It is 10% cheaper now. What is the new price?",  # 12,000 or 12.0?
        "The price went up by 10% and then down by 10%. What is the new price?",
        "Simplify 2x + 3x",
        "",
    ],
)
def test_unsupported_problems_are_never_guessed(problem):
    result = verify(problem, reply("$x = 2$"))
    assert result.status == "unsupported"


@pytest.mark.parametrize(
    "answer",
    [
        "",  # no final answer line
        "x = 4",  # no LaTeX
        r"$x = \frac{a}{2}$",
        r"$x = 2i$",
        r"$y = 4$",  # another unknown than the problem's x
        r"$4x = 16 \Rightarrow x = 4$",
        r"$x \in \mathbb{R}$",
        r"$x = 4$ and also no solution",
        r"$x = 1 \pm 2 \pm 3$",
        "$x = 12,000$",  # 12000 or 12.0?
    ],
)
def test_unreadable_answers_are_unsupported(answer):
    text = reply(answer) if answer else "1. Some step without a final answer."
    assert verify("Solve 4x - 7 = 9", text).status == "unsupported"


def test_missing_final_answer_has_its_own_reason():
    result = verify("Solve 4x - 7 = 9", "Here is how to start: add $7$ to both sides.")
    assert (result.status, result.reason) == ("unsupported", "no_final_answer")


def test_unrecognized_problem_reason():
    result = verify("Tell me a joke", reply("$x = 4$"))
    assert (result.status, result.reason) == ("unsupported", "problem_not_recognized")


def test_unsupported_problem_reason():
    result = verify("Solve x^3 = 8", reply("$x = 2$"))
    assert (result.status, result.reason) == ("unsupported", "problem_not_supported")


# --- Final-answer line --------------------------------------------------------------


def test_last_final_answer_line_is_used():
    text = "**Final answer:** $x = 1$\n\nSorry, a correction:\n\n**Final answer:** $x = 4$"
    assert verify("Solve 4x - 7 = 9", text).status == "verified"


def test_final_answer_on_the_next_line_in_display_math():
    text = "Steps...\n\n**Final answer:**\n\n$$x = 4$$"
    assert final_answer_text(text) == "$$x = 4$$"
    assert verify("Solve 4x - 7 = 9", text).status == "verified"


def test_final_answer_label_is_case_insensitive():
    assert verify("Solve 4x - 7 = 9", "FINAL ANSWER: $x = 4$").status == "verified"


def test_slovenian_label():
    assert verify("Reši enačbo 4x - 7 = 9", sl_reply("$x = 4$")).status == "verified"


def test_answer_in_text_before_the_label_is_ignored():
    text = "We get $x = 5$ at first, but that is wrong.\n\n**Final answer:** $x = 4$"
    assert verify("Solve 4x - 7 = 9", text).status == "verified"


# --- Problem reading ------------------------------------------------------------------


def test_read_problem_kinds():
    assert isinstance(read_problem("Solve 4x - 7 = 9"), EquationProblem)
    assert isinstance(read_problem("2/3 + 3/4"), ValueProblem)
    assert read_problem("What is 15% of 80?").expected == 12


def test_six_colon_three_x_is_ambiguous_and_unsupported():
    # 6 : 3x could be (6 / 3)x or 6 / (3x): refused, not guessed.
    assert verify("Solve 6 : 3x = 4", reply("$x = 2$")).status == "unsupported"


@pytest.mark.parametrize("message", ["Solve 1,500x = 3", "Solve 1.500x = 3"])
def test_ambiguous_thousands_separators_are_unsupported(message):
    with pytest.raises(UnsupportedExpression):
        read_problem(message)


# --- Chat integration rules --------------------------------------------------------------


def test_socratic_replies_are_not_verified():
    result = verify_chat_reply("socratic", "Solve 4x - 7 = 9", reply("$x = 4$"), incomplete=False, first_student_message=True)
    assert (result.status, result.reason) == ("unsupported", "not_direct_mode")


def test_cut_off_replies_are_not_verified():
    result = verify_chat_reply("direct", "Solve 4x - 7 = 9", reply("$x = 4$"), incomplete=True, first_student_message=True)
    assert (result.status, result.reason) == ("unsupported", "incomplete_reply")


def test_direct_reply_is_verified():
    result = verify_chat_reply("direct", "Solve 4x - 7 = 9", reply("$x = 4$"), incomplete=False, first_student_message=True)
    assert result.status == "verified"


def test_unexpected_errors_become_unsupported(monkeypatch, caplog):
    import verification.verifier as verifier

    def crash(message):
        raise RuntimeError("bug")

    monkeypatch.setattr(verifier, "read_problem", crash)
    result = verify("Solve 4x - 7 = 9", reply("$x = 4$"))
    assert (result.status, result.reason) == ("unsupported", "internal_error")
    assert "Unexpected error during answer verification" in caplog.text


def test_verification_never_uses_eval_or_sympify(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("eval/exec/sympify must never be called")

    monkeypatch.setattr(builtins, "eval", forbidden)
    monkeypatch.setattr(builtins, "exec", forbidden)
    monkeypatch.setattr(sympy, "sympify", forbidden)
    assert verify("Solve x^2 - 2x - 1 = 0", reply(r"$x_{1,2} = 1 \pm \sqrt{2}$")).status == "verified"
    assert verify("Izračunaj 2/3 + 3/4", sl_reply(r"$1\frac{5}{12}$")).status == "verified"
    assert verify("Decrease 80 by 15%", reply("$68$")).status == "verified"
    malicious = r"$x = \text{__import__('os').system('echo hacked')}$ __import__('os')"
    assert verify("__import__('os').system('echo hacked') = 1", reply(malicious)).status == "unsupported"

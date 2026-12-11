"""Regression tests for the Phase 1 review findings (H1-H4, M1-M4, L1-L4).

Every case here once produced a false "verified" or a false "mismatch". The rule
they protect: when the problem or the answer is ambiguous or only partly
understood, the result is "unsupported" - never a confident wrong verdict.

Deterministic: fixed texts, no AI provider, no network.
"""

import time

import pytest
import sympy

from verification import verify, verify_chat_reply
from verification.extract import read_final_answer
from verification.parser import UnsupportedExpression, parse_expression, same_value


def reply(final_line: str, label: str = "**Final answer:**") -> str:
    return f"We look for the result.\n\n1. Some step.\n\n{label} {final_line}"


def sl_reply(final_line: str) -> str:
    return reply(final_line, "**Končni odgovor:**")


def assert_unsupported(problem: str, text: str) -> None:
    result = verify(problem, text)
    assert result.status == "unsupported", (problem, text, result)


# --- H1: numbers and symbols around the math are not ignored --------------------------

H1_PROBLEMS = [
    "Solve x^2 = 4 for x > 0",
    "Solve x^2 = 4, x < 0",
    "Solve x^2 = 4 for x ≠ 2",
    "3 : 4 = x : 8",  # a proportion: x = 6, not 3/4
    "12 : x = 3",  # x = 4, not 3
    "Solve 4x - 7 = 9. Find 2x.",
    "Solve 4x - 7 = 9 and then 2x",
    "Calculate |2/3 - 3/4|",
    "Calculate √(2/3 + 3/4)",
    "Calculate 2/3 + 3/4 & 1/2",
    "Solve 2x = 4 (see exercise 3)",
    "What's 2/3 + 3/4?",  # the apostrophe is not sentence punctuation
]


@pytest.mark.parametrize("problem", H1_PROBLEMS)
@pytest.mark.parametrize(
    "answer",
    ["$x = 2$", r"$x = \pm 2$", "$x = -2$", "$x = 6$", r"$x = \frac{3}{4}$", "$x = 3$", "$x = 4$", "$8$",
     r"$\frac{1}{12}$", r"$-\frac{1}{12}$", r"$\frac{17}{12}$"],
)
def test_h1_leftover_numbers_or_symbols_make_the_problem_unsupported(problem, answer):
    assert_unsupported(problem, reply(answer))


@pytest.mark.parametrize(
    "problem",
    [
        "Solve for x: 5x + 2 = 17",  # the colon is sentence punctuation
        "Solve 5x + 2 = 17.",
        "Solve 5x + 2 = 17!",
        "Reši enačbo: 5x + 2 = 17",
        "Solve 5x + 2 = 17 in the real numbers.",
    ],
)
def test_h1_sentence_punctuation_is_still_allowed(problem):
    assert verify(problem, reply("$x = 3$")).status == "verified"


# --- H2: only the first student message is verified --------------------------------------


def test_h2_follow_up_message_is_not_verified():
    # "x = 2" after "Solve x^2 - 5x + 6 = 0" is a step, not a new problem: the tutor's
    # correct answer x_1 = 2, x_2 = 3 must not become a mismatch.
    result = verify_chat_reply(
        "direct", "x = 2", reply(r"$x_1 = 2,\ x_2 = 3$"), incomplete=False, first_student_message=False
    )
    assert (result.status, result.reason) == ("unsupported", "follow_up_message")


def test_h2_follow_up_is_unsupported_even_if_it_would_verify():
    result = verify_chat_reply("direct", "5x = 20", reply("$x = 4$"), incomplete=False, first_student_message=False)
    assert result.status == "unsupported"


def test_h2_first_message_is_verified():
    result = verify_chat_reply("direct", "Solve 5x = 20", reply("$x = 4$"), incomplete=False, first_student_message=True)
    assert result.status == "verified"


# --- H3: only named values or one bare value on the final-answer line ------------------------


@pytest.mark.parametrize(
    "problem, answer",
    [
        ("Solve 4x - 7 = 9", r"$x = 4$ (check: $4 \cdot 4 - 7 = 9$)"),
        ("Solve 2x + 3 = 7", r"$x = 2$, because $2 \cdot 2 + 3 = 7$"),
        ("Izračunaj 2/3 + 3/4", r"$\frac{17}{12}$, which is about $1.42$"),
        ("Decrease 80 by 15%", "$68$ € (a discount of $12$ €)"),
        (
            "A jacket costs 80 euros. It is reduced by 15%. What is the new price?",
            "The discount is $12$ € and the new price is $68$ €",
        ),
        ("Solve x^2 - 7x + 10 = 0", "$2$ and $5$"),  # unnamed values: which is which?
        ("Solve 4x - 7 = 9", "$x = 4$ is not a solution"),
        ("Solve 4x - 7 = 9", "$x = 4$ ni rešitev enačbe"),
        ("Solve 4x - 7 = 9", r"$x = 4$, never $x = 5$"),
    ],
)
def test_h3_extra_math_or_negation_on_the_final_line_is_unsupported(problem, answer):
    assert_unsupported(problem, reply(answer))


@pytest.mark.parametrize(
    "problem, answer",
    [
        ("Solve 4x - 7 = 9", "$x = 4$"),
        ("Solve 4x - 7 = 9", "The solution is $x = 4$."),
        ("Solve x^2 - 7x + 10 = 0", r"$x_1 = 2$ and $x_2 = 5$"),
        ("Izračunaj 2/3 + 3/4", r"$\frac{2}{3} + \frac{3}{4} = \frac{17}{12} = 1\frac{5}{12}$"),
        ("Decrease 80 by 15%", "The new price is $68$ €."),
    ],
)
def test_h3_normal_final_lines_are_still_verified(problem, answer):
    assert verify(problem, reply(answer)).status == "verified"


# --- H4: reverse percentage problems are not misread ------------------------------------------


@pytest.mark.parametrize(
    "problem, answer",
    [
        ("After a 15% discount the new price is 68 euros. What was the old price?", "$80$"),
        ("After a 15% discount the new price is 68 euros. What was the old price?", "$57.8$"),
        ("The new price after a 15% discount is 68 euros. What was the price before?", "$80$"),
        ("Nova cena po 25 % popustu je 90 €. Kolikšna je bila prvotna cena?", "$120$"),
        ("Nova cena po 25 % popustu je 90 €. Kolikšna je bila prvotna cena?", "$67{,}5$"),
        (
            "A jacket costs 80 euros. It is reduced by 15%. By how much is it reduced? What is the new price?",
            "$68$",
        ),
        ("The original price of 80 euros is reduced by 15%. What is the new price?", "$68$"),
        ("What is the new price? A jacket costs 80 euros and is reduced by 15%.", "$68$"),
    ],
)
def test_h4_reverse_or_ambiguous_price_problems_are_unsupported(problem, answer):
    assert_unsupported(problem, reply(answer))


@pytest.mark.parametrize(
    "problem",
    [
        "A jacket costs 80 euros. The price is reduced by 15%. What is the new price?",
        "A jacket costs 80 euros. The price was reduced by 15%. What is the new price?",
        "Jakna stane 80 €. Cena se zniža za 15 %. Kolikšna je nova cena?",
    ],
)
def test_h4_forward_price_problems_are_still_verified(problem):
    assert verify(problem, reply("$68$ €")).status == "verified"


# --- M1: bounded work for any final-answer line -------------------------------------------------


@pytest.mark.parametrize(
    "answer",
    [
        "$" + ", ".join([r"x = \sqrt{2}"] * 1500) + "$",
        "$" + ", ".join(["x = 2"] * 7) + "$",  # more parts than allowed
        " ".join(["$x = 2$"] * 5),  # more math blocks than allowed
        "$x = 2$ " + "word " * 100,  # final line too long
        r"$x = (\sqrt{2}+\sqrt{3}+\sqrt{5}+\sqrt{7}+\sqrt{11}+\sqrt{13}+\sqrt{17}+\sqrt{19})^{6}$",
        r"$x = (\sqrt{2}+\sqrt{3})^{2}$",  # power of a sum with roots
        r"$x = \sqrt{3 + 2\sqrt{2}}$",  # nested root
        r"$x = \sqrt{2} + \sqrt{3} + \sqrt{5}$",  # more than two roots
    ],
)
def test_m1_oversized_or_heavy_answers_are_rejected_quickly(answer):
    started = time.perf_counter()
    result = verify("Solve x^2 = 2", reply(answer))
    assert time.perf_counter() - started < 0.5
    assert result.status == "unsupported"


def test_m1_tiny_differences_are_never_treated_as_equal():
    # 2 + 1/999999999999^6 differs from 2 by about 10^-72: a numeric check alone
    # would call it equal. It must be a mismatch.
    result = verify("Solve x - 2 = 0", reply(r"$x = 2 + \frac{1}{999999999999^{6}}$"))
    assert result.status == "mismatch"


def test_m1_unprovable_equality_is_unsupported_not_mismatch(monkeypatch):
    # If SymPy cannot prove two numerically equal values equal, the result is
    # "unsupported" - never "mismatch" and never "verified".
    import verification.parser as parser

    # A SymPy that can neither prove zero nor nonzero:
    monkeypatch.setattr(parser.sympy, "simplify", lambda expr: sympy.Symbol("undecided"))
    with pytest.raises(UnsupportedExpression):
        same_value((1 + sympy.sqrt(2)) ** 2, 3 + 2 * sympy.sqrt(2))
    result = verify("Solve x^2 - 2x - 1 = 0", reply(r"$x_{1,2} = \frac{2 \pm \sqrt{8}}{2} + 0$"))
    assert result.status in ("verified", "unsupported")  # never a mismatch
    # Identical values need no proof:
    result = verify("Solve x^2 - 2x - 1 = 0", reply(r"$x_{1,2} = 1 \pm \sqrt{2}$"))
    assert result.status == "verified"


def test_m1_undecided_comparison_gives_its_own_reason(monkeypatch):
    import verification.verifier as verifier

    def undecided(a, b):
        raise UnsupportedExpression("equality could not be decided")

    monkeypatch.setattr(verifier, "same_value", undecided)
    result = verify("Solve x^2 = 2", reply(r"$x = \pm\sqrt{2}$"))
    assert (result.status, result.reason) == ("unsupported", "comparison_undecided")


def test_m1_same_value_basics():
    assert same_value(sympy.Rational(1, 2), sympy.Rational(2, 4)) is True
    assert same_value(sympy.sqrt(8), 2 * sympy.sqrt(2)) is True
    assert same_value(sympy.Integer(2), sympy.Integer(3)) is False


# --- M2: "80 - 15%" is ambiguous ---------------------------------------------------------------


@pytest.mark.parametrize(
    "problem, answer",
    [
        ("What is 80 - 15%?", "$68$"),
        ("What is 80 - 15%?", "$79.85$"),
        ("Calculate 80 + 15%", "$92$"),
        ("Solve x + 20% = 60", "$x = 48$"),
        ("Solve x + 20%x = 60", "$x = 50$"),
    ],
)
def test_m2_percent_with_plus_or_minus_is_unsupported(problem, answer):
    assert_unsupported(problem, reply(answer))


def test_m2_percent_forms_that_are_clear_still_work():
    assert verify("What is 15% of 80?", reply("$12$")).status == "verified"
    assert verify("Calculate 15% * 80", reply("$12$")).status == "verified"
    assert verify("Decrease 80 by 15%", reply("$68$")).status == "verified"


# --- M3: "1.500" in an exact answer is ambiguous --------------------------------------------------


@pytest.mark.parametrize("answer", ["$1.500$ €", "$x = 1.500$", "$2.250$"])
def test_m3_dot_thousands_separator_is_unsupported(answer):
    assert_unsupported("Bunda stane 2000 €. Cena se zniža za 25 %. Kolikšna je nova cena?", sl_reply(answer))


def test_m3_plain_numbers_and_approximations_still_work():
    problem = "Bunda stane 2000 €. Cena se zniža za 25 %. Kolikšna je nova cena?"
    assert verify(problem, sl_reply("$1500$ €")).status == "verified"
    assert verify("Solve x^2 = 2", reply(r"$x_1 \approx 1.414,\ x_2 \approx -1.414$")).status == "verified"
    assert verify("Solve 2x = 7", reply("$x = 3.5$")).status == "verified"


# --- M4: a wrong approximation next to a correct exact value ----------------------------------------


@pytest.mark.parametrize(
    "problem, answer",
    [
        ("Solve x^2 = 2", r"$x = \pm\sqrt{2} \approx \pm 1.73$"),
        ("Izračunaj 2/3 + 3/4", r"$\frac{17}{12} \approx 5.00$"),
        ("Solve x^2 = 2", r"$x_1 = \sqrt{2} \approx 1.73,\ x_2 = -\sqrt{2}$"),
    ],
)
def test_m4_wrong_approximation_is_a_mismatch(problem, answer):
    result = verify(problem, reply(answer))
    assert (result.status, result.reason) == ("mismatch", "inconsistent_answer")


def test_m4_correct_approximation_next_to_exact_value_is_verified():
    assert verify("Solve x^2 = 2", reply(r"$x = \pm\sqrt{2} \approx \pm 1.41$")).status == "verified"
    assert verify("Izračunaj 2/3 + 3/4", reply(r"$\frac{17}{12} \approx 1.42$")).status == "verified"


# --- L1: the unknown in a denominator or with exponent 0 ------------------------------------------


@pytest.mark.parametrize(
    "problem, answer",
    [
        ("Solve x/x + x = 1", "$x = 0$"),
        ("Solve x^2/x = 0", "$x = 0$"),
        ("Solve x^0 + x = 1", "$x = 0$"),
        ("Calculate 0^0 + 1", "$2$"),
        ("Solve 6/(x - 1) = 3", "$x = 3$"),
    ],
)
def test_l1_cancelled_conditions_are_unsupported(problem, answer):
    assert_unsupported(problem, reply(answer))


@pytest.mark.parametrize("text", ["x/x", "x^2/x", "x^0", "0^0", "1/(x+1)"])
def test_l1_parser_refuses_cancellation(text):
    with pytest.raises(UnsupportedExpression):
        parse_expression(text)


def test_l1_constant_denominators_and_powers_still_work():
    assert verify("Solve x/2 + 1 = 4", reply("$x = 6$")).status == "verified"
    assert verify("Calculate 2^0 + 1/2", reply(r"$\frac{3}{2}$")).status == "verified"


# --- L2: approximations must be decimal numbers --------------------------------------------------


@pytest.mark.parametrize(
    "answer",
    [r"$x \approx 1$, $x \approx -1$", r"$x \approx \pm\frac{3}{2}$", r"$x \approx \pm 1$"],
)
def test_l2_loose_approximations_are_unsupported(answer):
    assert_unsupported("Solve x^2 = 2", reply(answer))


def test_l2_decimal_approximations_still_work():
    assert verify("Solve x^2 = 2", reply(r"$x \approx \pm 1.41$")).status == "verified"
    assert verify("Solve x^2 = 2", reply(r"$x \approx \pm 1.5$")).status == "mismatch"


# --- L3: decimal commas next to a subscript comma ------------------------------------------------


def test_l3_bare_decimal_comma_with_subscript_comma_is_unsupported():
    assert_unsupported("Solve x^2 - 3x + 2 = 0", reply(r"$x_{1,2} = 1,5 \pm 0,5$"))


def test_l3_braced_decimal_comma_with_subscript_comma_works():
    assert verify("Solve x^2 - 3x + 2 = 0", sl_reply(r"$x_{1,2} = 1{,}5 \pm 0{,}5$")).status == "verified"


def test_l3_subscript_comma_alone_still_works():
    assert verify("x^2 - 9 = 0", reply(r"$x_{1,2} = \pm 3$")).status == "verified"


# --- L4: roots whose realness cannot be decided ---------------------------------------------------


def test_l4_undecidable_root_is_unsupported(monkeypatch):
    import verification.verifier as verifier

    class Unknown(sympy.Symbol):
        @property
        def is_real(self):
            return None

    monkeypatch.setattr(verifier.sympy, "roots", lambda polynomial: {Unknown("r"): 1})
    result = verify("Solve 2x = 4", reply("$x = 2$"))
    assert (result.status, result.reason) == ("unsupported", "problem_not_supported")


# --- Answers still read correctly ------------------------------------------------------------------


def test_answer_reading_is_unchanged_for_normal_forms():
    answer = read_final_answer(reply(r"$x_1 = 2,\ x_2 = 5$"))
    assert sorted(v.value for v in answer.values) == [2, 5]
    assert answer.variables == {"x"}


# --- Found while re-testing: an implicit product right after an exponent ---------------------------


@pytest.mark.parametrize("text", ["2^3x", "x^2x", "2^2sqrt(2)", "x^2 3"])
def test_implicit_product_after_a_bare_exponent_is_refused(text):
    with pytest.raises(UnsupportedExpression):
        parse_expression(text)


def test_exponent_followed_by_brackets_or_operators_still_works():
    x = sympy.Symbol("x", real=True)
    assert sympy.expand(parse_expression("x^2(x + 1)") - (x**3 + x**2)) == 0
    assert sympy.expand(parse_expression("3x^2 - 2x") - (3 * x**2 - 2 * x)) == 0
    assert verify("Solve 2^3x = 16", reply("$x = 2$")).status == "unsupported"

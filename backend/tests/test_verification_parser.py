"""Tests for the safe math parser and the LaTeX converter (verification/).

Pure functions: no AI provider, no network.
"""

import builtins
import time

import pytest
import sympy

from verification.latex import latex_to_text
from verification.parser import (
    MAX_TEXT_LENGTH,
    UnsupportedExpression,
    parse_expression,
)

x = sympy.Symbol("x", real=True)
R = sympy.Rational


# --- Valid school math ---------------------------------------------------------


@pytest.mark.parametrize(
    "text, expected",
    [
        ("4x - 7", 4 * x - 7),
        ("3(x + 2)", 3 * x + 6),
        ("(x + 1)(x - 1)", x**2 - 1),
        ("x^2 - 7x + 10", x**2 - 7 * x + 10),
        ("2x^2", 2 * x**2),
        ("-x^2", -(x**2)),  # -(x^2), not (-x)^2
        ("x**2", x**2),
        ("x²", x**2),
        ("0.5x", x / 2),
        (".25", R(1, 4)),
        ("2/3 + 3/4", R(17, 12)),
        ("2 · 3 × 4 ÷ 6", 4),
        ("5 − 7", -2),  # unicode minus
        ("15%", R(3, 20)),
        ("15% * 80", 12),
        ("2^-1", R(1, 2)),
        ("sqrt(2) * sqrt(2)", 2),
        ("2sqrt(9)", 6),
        ("x/2 + 1", x / 2 + 1),
        ("--3", 3),
    ],
)
def test_parses_school_math_exactly(text, expected):
    assert sympy.expand(parse_expression(text) - expected) == 0


def test_decimals_are_exact_rationals_not_floats():
    value = parse_expression("0.1 + 0.2")
    assert value == R(3, 10)
    assert value.is_Rational


def test_variable_is_real():
    assert parse_expression("x").is_real


# --- Rejected input ------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        "x + y",  # two variables
        "1/2x",  # ambiguous: (1/2)x or 1/(2x)?
        "2 3",  # two numbers without an operator
        "x 2",
        "1/0",
        "0^-1",
        "x^1.5",
        "x^(1/2)",
        "x^-1",
        "2^x",
        "2^3^2",  # chained powers
        "(x^2)^3",  # power of a power
        "x^7",  # exponent over the limit
        "sqrt(x)",
        "sqrt(-4)",
        "(x + 1",
        "x + 1)",
        "x +",
        "* x",
        "1234567890123",  # number too long
        "x = 2",  # "=" is handled by the caller, not the parser
        "3!",
        "abs(x)",
        "sin(x)",
        "pi",
    ],
)
def test_rejects_unsupported_input(text):
    with pytest.raises(UnsupportedExpression):
        parse_expression(text)


# --- Security: text is parsed, never executed --------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "__import__('os').system('echo hacked')",
        "eval('1+1')",
        "exec('x=1')",
        "lambda: 1",
        "x.__class__",
        "[x for x in ()]",
        "open('secrets.txt')",
        "Symbol('x')",
        "1; import os",
        "x\nimport os",
        "{'a': 1}",
        "x if x else 2",
        "`x`",
        "@x",
        "x and 2",
        "Integer(2)",
    ],
)
def test_code_is_never_executed(text, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("eval/exec/sympify must never be called")

    monkeypatch.setattr(builtins, "eval", forbidden)
    monkeypatch.setattr(builtins, "exec", forbidden)
    monkeypatch.setattr(sympy, "sympify", forbidden)
    with pytest.raises(UnsupportedExpression):
        parse_expression(text)


def test_valid_math_is_parsed_without_eval_or_sympify(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("eval/exec/sympify must never be called")

    monkeypatch.setattr(builtins, "eval", forbidden)
    monkeypatch.setattr(builtins, "exec", forbidden)
    monkeypatch.setattr(sympy, "sympify", forbidden)
    assert parse_expression("3(x + 2) - 0.5x^2 + 15%") is not None


# --- Resource limits: bounded work whatever the input ----------------------------


@pytest.mark.parametrize(
    "text",
    [
        "9" * 12 + "^6^6",
        "((((999999999999^6)^6)^6)^6)",
        "(" * 50 + "x" + ")" * 50,
        "-" * 50 + "1",
        "x" + " + x" * 200,
        "1" + "+1" * (MAX_TEXT_LENGTH // 2),
        "((x+1)^6(x+2))^6",
        "((((x+1)^6(x+2))^6(x+3))^6)",
    ],
)
def test_oversized_or_deep_input_is_rejected_quickly(text):
    started = time.perf_counter()
    with pytest.raises(UnsupportedExpression):
        parse_expression(text)
    assert time.perf_counter() - started < 1.0


# --- LaTeX -> plain text ------------------------------------------------------------


@pytest.mark.parametrize(
    "latex, expected",
    [
        (r"\frac{7}{2}", R(7, 2)),
        (r"\dfrac{17}{12}", R(17, 12)),
        (r"\tfrac12", R(1, 2)),
        (r"\frac{\frac{1}{2}}{3}", R(1, 6)),
        (r"3{,}5", R(7, 2)),
        (r"2 \cdot 3", 6),
        (r"6 \div 4", R(3, 2)),
        (r"2 \times 3", 6),
        (r"\sqrt{16}", 4),
        (r"\left(2 + 3\right) \cdot 2", 10),
        (r"x^{2}", x**2),
        (r"15\%", R(3, 20)),
        (r"68\,\text{€}", 68),
        (r"10 \text{ cm}", 10),
    ],
)
def test_latex_values(latex, expected):
    assert sympy.expand(parse_expression(latex_to_text(latex)) - expected) == 0


@pytest.mark.parametrize(
    "latex",
    [
        r"\sqrt[3]{8}",
        r"\int x",
        r"\sin x",
        r"\frac{1}",
        r"\frac{1}{2",
        "\\",
        r"\input{/etc/passwd}",
        r"\def\x{1}",
    ],
)
def test_unknown_or_broken_latex_is_rejected(latex):
    with pytest.raises(UnsupportedExpression):
        parse_expression(latex_to_text(latex))


def test_plus_minus_and_approx_are_kept_for_the_caller():
    assert latex_to_text(r"\pm 3") == "± 3"
    assert latex_to_text(r"\approx 1.41") == "≈ 1.41"

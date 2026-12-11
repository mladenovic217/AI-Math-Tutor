"""A small, safe parser for school math: text -> SymPy expression.

Why not sympy.sympify() or parse_expr()? Both run Python's eval() on the text,
so text written by a student or an AI model could execute code. This parser
never evaluates text: it reads tokens one by one and builds SymPy objects
(Integer, Rational, Symbol, +, *, ^) directly.

Accepted input (plain text, after LaTeX conversion in latex.py):
    numbers        12, 3.5, 0.25          (decimal comma is handled before parsing)
    one variable   a single letter: x, y, t, ...
    operators      + - * / ^ ( )  and implicit multiplication: 4x, 3(x+2), (x+1)(x-1)
    percent        15%  ->  15/100
    square root    sqrt(2)
    unicode        − – · × ÷ ² ³

Everything else raises UnsupportedExpression. Hard limits keep the work
small and bounded, whatever the input: see the MAX_* constants.
"""

import re
from dataclasses import dataclass
from fractions import Fraction

import sympy

MAX_TEXT_LENGTH = 300  # characters
MAX_TOKENS = 120
MAX_DEPTH = 12  # nested brackets / unary signs / powers
MAX_DIGITS = 12  # per number (integer and decimal digits together)
MAX_EXPONENT = 6  # largest integer exponent, e.g. x^2, 2^6
MAX_VARIABLES = 1
MAX_NUMBER_BITS = 256  # numerator/denominator size of any constant power result
MAX_DEGREE = 12  # highest power of the variable before expanding


class UnsupportedExpression(ValueError):
    """The text is not (safely) supported math. Never an internal crash."""


@dataclass(frozen=True)
class Token:
    kind: str  # "num", "var", "func", "op", "(", ")", "%", "end"
    text: str


_UNICODE_REPLACEMENTS = {
    "−": "-",  # minus sign
    "–": "-",  # en dash, often typed as minus
    "·": "*",
    "×": "*",
    "÷": "/",
    "²": "^2",
    "³": "^3",
}

_TOKEN_RE = re.compile(
    r"""
    (?P<space>\s+)
  | (?P<num>\d+(?:\.\d+)?|\.\d+)
  | (?P<func>sqrt)
  | (?P<var>[A-Za-z])
  | (?P<op>[-+*/^])
  | (?P<open>\()
  | (?P<close>\))
  | (?P<percent>%)
    """,
    re.VERBOSE,
)


def tokenize(text: str) -> list[Token]:
    if len(text) > MAX_TEXT_LENGTH:
        raise UnsupportedExpression("expression too long")
    for old, new in _UNICODE_REPLACEMENTS.items():
        text = text.replace(old, new)
    text = text.replace("**", "^")

    tokens: list[Token] = []
    position = 0
    while position < len(text):
        match = _TOKEN_RE.match(text, position)
        if match is None:
            raise UnsupportedExpression(f"unsupported character {text[position]!r}")
        position = match.end()
        kind = match.lastgroup
        value = match.group()
        if kind == "space":
            continue
        if kind == "num" and len(value.replace(".", "")) > MAX_DIGITS:
            raise UnsupportedExpression("number too long")
        kind = {"open": "(", "close": ")", "percent": "%"}.get(kind, kind)
        tokens.append(Token(kind, value))
        if len(tokens) > MAX_TOKENS:
            raise UnsupportedExpression("expression too long")
    if not tokens:
        raise UnsupportedExpression("empty expression")
    tokens.append(Token("end", ""))
    return tokens


def _number(text: str) -> sympy.Rational:
    # Fraction reads "3.5" exactly (7/2), without floats and without eval().
    value = Fraction(text)
    return sympy.Rational(value.numerator, value.denominator)


class _Parser:
    """Recursive descent over the grammar:

        expression := term (("+" | "-") term)*
        term       := unary (("*" | "/") unary | <implicit> power)*
        unary      := ("+" | "-") unary | power
        power      := postfix ("^" unary)?
        postfix    := atom "%"?
        atom       := number | variable | sqrt "(" expression ")" | "(" expression ")"
    """

    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.index = 0
        self.depth = 0
        self.variables: set[str] = set()

    # --- helpers ---

    @property
    def current(self) -> Token:
        return self.tokens[self.index]

    def take(self, kind: str, text: str | None = None) -> Token:
        token = self.current
        if token.kind != kind or (text is not None and token.text != text):
            raise UnsupportedExpression(f"expected {text or kind}, found {token.text or 'end'!r}")
        self.index += 1
        return token

    def enter(self) -> None:
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise UnsupportedExpression("expression nested too deeply")

    def starts_atom(self) -> bool:
        return self.current.kind in ("num", "var", "func", "(")

    # --- grammar ---

    def parse(self) -> sympy.Expr:
        result = self.expression()
        if self.current.kind != "end":
            raise UnsupportedExpression(f"unexpected {self.current.text!r}")
        return result

    def expression(self) -> sympy.Expr:
        result = self.term()
        while self.current.kind == "op" and self.current.text in "+-":
            operator = self.take("op").text
            right = self.term()
            result = result + right if operator == "+" else result - right
        return result

    def term(self) -> sympy.Expr:
        result = self.unary()
        while True:
            token = self.current
            if token.kind == "op" and token.text in "*/":
                self.index += 1
                right = self.unary()
                if token.text == "*":
                    result = result * right
                else:
                    # "1/2x" could mean (1/2)x or 1/(2x): refuse instead of guessing.
                    if self.starts_atom():
                        raise UnsupportedExpression("ambiguous division, e.g. 1/2x")
                    result = _divide(result, right)
            elif self.starts_atom():
                # Implicit multiplication: 4x, 3(x + 2), (x + 1)(x - 1), 2sqrt(3).
                if token.kind == "num":
                    raise UnsupportedExpression("a number cannot follow without an operator")
                result = result * self.power()
            else:
                return result

    def unary(self) -> sympy.Expr:
        if self.current.kind == "op" and self.current.text in "+-":
            operator = self.take("op").text
            self.enter()
            operand = self.unary()
            self.depth -= 1
            return -operand if operator == "-" else operand
        return self.power()

    def power(self) -> sympy.Expr:
        base = self.postfix()
        if not (self.current.kind == "op" and self.current.text == "^"):
            return base
        self.take("op", "^")
        bracketed = self.current.kind == "("
        self.enter()
        exponent = self.unary()
        self.depth -= 1
        if self.current.kind == "op" and self.current.text == "^":
            raise UnsupportedExpression("chained powers")
        if not bracketed and self.current.kind in ("num", "var", "func"):
            # "2^3x": 2^3 * x or 2^(3x)? Refuse instead of guessing. x^2(x + 1) is fine.
            raise UnsupportedExpression("ambiguous exponent, e.g. 2^3x")
        return _power(base, exponent)

    def postfix(self) -> sympy.Expr:
        value = self.atom()
        if self.current.kind == "%":
            self.take("%")
            value = value / 100
        return value

    def atom(self) -> sympy.Expr:
        token = self.current
        if token.kind == "num":
            self.index += 1
            return _number(token.text)
        if token.kind == "var":
            self.index += 1
            self.variables.add(token.text)
            if len(self.variables) > MAX_VARIABLES:
                raise UnsupportedExpression("more than one variable")
            return sympy.Symbol(token.text, real=True)
        if token.kind == "func":
            self.index += 1
            self.take("(")
            self.enter()
            argument = self.expression()
            self.depth -= 1
            self.take(")")
            if argument.free_symbols:
                raise UnsupportedExpression("square root of an expression with a variable")
            if argument.is_negative:
                raise UnsupportedExpression("square root of a negative number")
            return sympy.sqrt(argument)
        if token.kind == "(":
            self.index += 1
            self.enter()
            inner = self.expression()
            self.depth -= 1
            self.take(")")
            return inner
        raise UnsupportedExpression(f"unexpected {token.text or 'end'!r}")


def _divide(numerator: sympy.Expr, denominator: sympy.Expr) -> sympy.Expr:
    if denominator == 0:
        raise UnsupportedExpression("division by zero")
    if denominator.free_symbols:
        # SymPy would cancel x/x to 1 and lose the condition x != 0, so an
        # excluded value could be "verified". Equations with the unknown in a
        # denominator are not supported.
        raise UnsupportedExpression("the unknown in a denominator")
    return numerator / denominator


def _power(base: sympy.Expr, exponent: sympy.Expr) -> sympy.Expr:
    if not exponent.is_Integer:
        raise UnsupportedExpression("only whole-number exponents are supported")
    if abs(int(exponent)) > MAX_EXPONENT:
        raise UnsupportedExpression("exponent too large")
    if base.is_Pow:
        raise UnsupportedExpression("power of a power")
    if exponent < 0 and base.free_symbols:
        raise UnsupportedExpression("negative power of a variable")
    if exponent < 0 and base == 0:
        raise UnsupportedExpression("division by zero")
    if exponent == 0 and (base.free_symbols or base == 0):
        # x^0 = 1 only for x != 0, and 0^0 is undefined: SymPy would silently use 1.
        raise UnsupportedExpression("zero exponent")
    result = base**exponent
    if result.is_Rational and max(abs(result.p), result.q).bit_length() > MAX_NUMBER_BITS:
        raise UnsupportedExpression("number too large")
    return result


def degree_bound(expr: sympy.Expr) -> int:
    """An upper bound of the variable's degree, computed without expanding."""
    if not expr.free_symbols:
        return 0
    if expr.is_Symbol:
        return 1
    if expr.is_Add:
        return max(degree_bound(arg) for arg in expr.args)
    if expr.is_Mul:
        return sum(degree_bound(arg) for arg in expr.args)
    if expr.is_Pow and expr.exp.is_Integer and expr.exp > 0:
        return degree_bound(expr.base) * int(expr.exp)
    raise UnsupportedExpression("not a polynomial")


MAX_SQUARE_ROOTS = 2  # per expression


def check_simple_radicals(expr: sympy.Expr) -> None:
    """Allow only square roots of positive fractions (sqrt(2), 1/sqrt(3)), at most
    MAX_SQUARE_ROOTS of them, and no powers of sums that contain a root.

    School answers never need more. It keeps SymPy's equality checks fast and
    reliable: (sqrt(2) + sqrt(3))^6 or nested roots could take seconds to compare,
    or not be decided at all.
    """
    roots = 0
    for node in sympy.preorder_traversal(expr):
        if not node.is_Pow:
            continue
        exponent = node.exp
        if exponent.is_Integer:
            if any(inner.is_Pow and not inner.exp.is_Integer for inner in sympy.preorder_traversal(node.base)):
                raise UnsupportedExpression("power of an expression with a square root")
        elif exponent in (sympy.Rational(1, 2), sympy.Rational(-1, 2)):
            if not (node.base.is_Rational and node.base > 0):
                raise UnsupportedExpression("only square roots of positive numbers")
            roots += 1
        else:
            raise UnsupportedExpression("unsupported power")
    if roots > MAX_SQUARE_ROOTS:
        raise UnsupportedExpression("too many square roots")


def parse_expression(text: str) -> sympy.Expr:
    """Parse plain-text math into a SymPy expression, or raise UnsupportedExpression."""
    result = _Parser(tokenize(text)).parse()
    if result.has(sympy.zoo, sympy.nan, sympy.oo, -sympy.oo):
        raise UnsupportedExpression("undefined value")
    if degree_bound(result) > MAX_DEGREE:
        raise UnsupportedExpression("degree too high")
    check_simple_radicals(result)
    return result


def same_value(a: sympy.Expr, b: sympy.Expr) -> bool:
    """True if a == b, False if a != b; UnsupportedExpression if it cannot be decided.

    A numeric evaluation (50 digits) settles clearly different numbers. Numbers
    that agree numerically must also be proven equal by SymPy: tiny differences
    such as 1/999999999999^6 are never accepted as equal, and an unproven
    equality is never reported as a difference either.
    """
    difference = a - b
    if difference == 0:
        return True
    numeric = sympy.N(difference, 50)
    if not numeric.is_number or not numeric.is_real:
        raise UnsupportedExpression("cannot compare")
    if abs(numeric) > sympy.Float("1e-30", 50):
        return False
    simplified = sympy.simplify(difference)
    if simplified == 0:
        return True
    if simplified.is_zero is False:  # proven different, e.g. a tiny nonzero fraction
        return False
    raise UnsupportedExpression("equality could not be decided")

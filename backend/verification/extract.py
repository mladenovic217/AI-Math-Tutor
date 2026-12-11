"""Find the math in free text.

- read_problem(): the problem in the student's message, e.g. "Reši enačbo 0,5x = 1,75".
- read_final_answer(): the claim on the tutor's "Final answer:" line.

Both are deliberately conservative. A false "mismatch" would wrongly tell a
student that a correct answer is wrong, so anything that is not clearly
recognized raises UnsupportedExpression (-> status "unsupported").
"""

import re
from dataclasses import dataclass, field

import sympy

from prompts import FINAL_ANSWER_LABELS
from verification.latex import latex_to_text
from verification.parser import UnsupportedExpression, parse_expression, same_value

# --- Problems -------------------------------------------------------------------


@dataclass(frozen=True)
class EquationProblem:
    """lhs = rhs in one variable."""

    lhs: sympy.Expr
    rhs: sympy.Expr
    variable: sympy.Symbol


@dataclass(frozen=True)
class ValueProblem:
    """Compute one number: fraction arithmetic or a percentage."""

    expected: sympy.Expr
    kind: str  # "arithmetic" | "percentage"


Problem = EquationProblem | ValueProblem

# Words that may surround the math of a supported problem (lower case).
# Any other word means the message asks something else (e.g. "If x = 3, what is
# 2x + 1?"), and the problem is not verified.
ALLOWED_WORDS = frozenset(
    """
    solve the equation for find in real numbers number please calculate compute evaluate
    what is are solution solutions of quadratic linear set value values and write result
    as a an fraction simplest form lowest terms reduced simplify answer give your determine
    get mixed improper decimal unknown its exact exactly
    reši rešite enačbo enačba linearno kvadratno poišči poiščite določi določite izračunaj
    izračunajte koliko je rešitev rešitve rešitvi realnih številih število števil v množici
    za prosim in rezultat zapiši zapišite kot okrajšan okrajšani okrajšanega ulomek ulomkom
    obliki vrednost neznanko neznanke kaj decimalno mešano ali na čim najbolj
    od of
    """.split()
)

_AMBIGUOUS_THOUSANDS = re.compile(r"(?<![\d.,])[1-9]\d{0,2}[.,]\d{3}(?![\d.,])")
_NUMBER = r"\d+(?:\.\d+)?"


def _clean_math_text(text: str) -> str:
    """Unicode operators, decimal commas and $...$ LaTeX -> parser-ready plain text."""
    if _AMBIGUOUS_THOUSANDS.search(text):
        # 1,500 / 1.500: a thousands separator or a decimal? Do not guess.
        raise UnsupportedExpression("ambiguous number")
    text = re.sub(r"\$+([^$]*)\$+", lambda m: " " + latex_to_text(m.group(1)) + " ", text)
    if "\\" in text or "$" in text:
        raise UnsupportedExpression("LaTeX outside math delimiters")
    for old, new in {"−": "-", "–": "-", "·": "*", "×": "*", "÷": "/", "²": "^2", "³": "^3"}.items():
        text = text.replace(old, new)
    text = re.sub(r"(?<=\d),(?=\d)", ".", text)  # Slovenian decimal comma: 0,5 -> 0.5
    text = re.sub(r"(?<=[\d)])\s*:\s*(?=[\d(])", " / ", text)  # 6 : 3 (division in Slovenian schools)
    return text


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W\d_]+", text.lower())


def _check_only_allowed_words(text: str, variable: str | None = None) -> None:
    """The text around the math may contain only allowed words and sentence
    punctuation. A leftover number or symbol ("for x > 0", "x : 8", "|...|",
    "√", "Find 2x.") means the message asks something else: not verified."""
    if re.search(r"[^\s.,!?:;]", re.sub(r"[^\W\d_]+", " ", text)):
        raise UnsupportedExpression("unrecognized numbers or symbols around the math")
    extra = [word for word in _words(text) if word not in ALLOWED_WORDS and word != variable]
    if extra:
        raise UnsupportedExpression(f"unrecognized words: {' '.join(extra[:5])}")


def _is_math_word(word: str) -> bool:
    # 4x, x^2, 3(x, +, 2), -7, 15%: math characters only, no two letters in a row
    # (two letters in a row are a word, e.g. "in", "is").
    return bool(re.fullmatch(r"[0-9A-Za-z.()+\-*/^%]+", word)) and not re.search(r"[A-Za-z]{2}", word)


def _read_equation(text: str) -> EquationProblem:
    left, right = text.split("=")
    left_words, right_words = left.split(), right.split()

    math_left: list[str] = []
    while left_words and _is_math_word(left_words[-1]):
        math_left.insert(0, left_words.pop())
    math_right: list[str] = []
    while right_words:
        word = right_words[0]
        stripped = word.rstrip(".,;:!?")
        if not _is_math_word(stripped):
            break
        math_right.append(stripped)
        right_words.pop(0)
        if stripped != word:  # sentence punctuation ends the equation
            break
    if not math_left or not math_right:
        raise UnsupportedExpression("incomplete equation")
    if "%" in "".join(math_left + math_right):
        # "x + 20% = 60": 20% of what? Percentages are only read in the fixed forms below.
        raise UnsupportedExpression("percent sign in an equation")

    lhs = parse_expression(" ".join(math_left))
    rhs = parse_expression(" ".join(math_right))
    symbols = (lhs - rhs).free_symbols | lhs.free_symbols | rhs.free_symbols
    if len(symbols) != 1:
        raise UnsupportedExpression("the equation must have exactly one unknown")
    (variable,) = symbols
    _check_only_allowed_words(" ".join(left_words + right_words), variable.name.lower())
    return EquationProblem(lhs, rhs, variable)


# Percentages ------------------------------------------------------------------

_PERCENT_OF = re.compile(rf"({_NUMBER})\s*%\s*(?:of|od|števila)\s+({_NUMBER})", re.IGNORECASE)
_PERCENT_CHANGE = re.compile(
    rf"\b(increase|raise|decrease|reduce|povečaj\w*|zvišaj\w*|zmanjšaj\w*|znižaj\w*)\s+"
    rf"(?:the\s+number\s+|število\s+)?({_NUMBER})\s+(?:by|za)\s+({_NUMBER})\s*%",
    re.IGNORECASE,
)
_INCREASE_WORDS = re.compile(
    r"\b(increase\w*|raise\w*|rises?|more expensive|goes up|povečaj\w*|poveča\w*|zvišaj\w*|zviša\w*|"
    r"podraž\w*|dražj\w*)",
    re.IGNORECASE,
)
_DECREASE_WORDS = re.compile(
    r"\b(decrease\w*|reduce\w*|discount\w*|cheaper|lowered|drops?|falls?|zmanjšaj\w*|zmanjša\w*|"
    r"znižaj\w*|zniža\w*|pocen\w*|popust\w*)",
    re.IGNORECASE,
)
_NEW_PRICE_QUESTION = re.compile(
    r"new price|price now|final price|price after|cost now|costs now|"
    r"nov[aoi] cen|končn[aoi] cen|cena po|ceno po|zdaj stane|sedaj stane|stane zdaj|stane sedaj",
    re.IGNORECASE,
)


# Words about the price before the change: the question is then about the
# original price (a reverse percentage problem), which is not supported.
_ORIGINAL_PRICE_WORDS = re.compile(
    r"\b(original\w*|old|older|before|previous\w*|initial\w*|prvotn\w*|star[aeoi]\w*|prej\w*|"
    r"pred|začetn\w*|osnovn\w*)\b",
    re.IGNORECASE,
)


def _percent(value: str) -> sympy.Expr:
    return parse_expression(value) / 100


def _read_percentage(text: str) -> ValueProblem | None:
    match = _PERCENT_OF.search(text)
    if match:
        rest = text[: match.start()] + " " + text[match.end() :]
        if not re.search(r"\d", rest):
            _check_only_allowed_words(rest)
            expected = _percent(match.group(1)) * parse_expression(match.group(2))
            return ValueProblem(expected, "percentage")

    match = _PERCENT_CHANGE.search(text)
    if match:
        rest = text[: match.start()] + " " + text[match.end() :]
        if not re.search(r"\d", rest):
            _check_only_allowed_words(rest)
            sign = 1 if re.match(r"increase|raise|poveč|zviš", match.group(1), re.IGNORECASE) else -1
            expected = parse_expression(match.group(2)) * (1 + sign * _percent(match.group(3)))
            return ValueProblem(expected, "percentage")

    # A price change word problem: "A jacket costs 80 euros. The price is reduced
    # by 15%. What is the new price?" Only with exactly one price, one percentage,
    # one direction, and one question - the last sentence - that asks for the new
    # price. "The new price is 68 euros. What was the old price?" is refused.
    numbers = re.findall(rf"({_NUMBER})(\s*%)?", text)
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    question = sentences[-1] if sentences else ""
    if (
        len(numbers) == 2
        and text.count("?") == 1
        and question.endswith("?")
        and _NEW_PRICE_QUESTION.search(question)
        and not re.search(r"\d", question)
        and not _ORIGINAL_PRICE_WORDS.search(text)
    ):
        percents = [value for value, sign in numbers if sign]
        prices = [value for value, sign in numbers if not sign]
        increase = bool(_INCREASE_WORDS.search(text))
        decrease = bool(_DECREASE_WORDS.search(text))
        if len(percents) == 1 and len(prices) == 1 and increase != decrease:
            sign = 1 if increase else -1
            expected = parse_expression(prices[0]) * (1 + sign * _percent(percents[0]))
            return ValueProblem(expected, "percentage")
    return None


def _read_arithmetic(text: str) -> ValueProblem:
    spans = [
        span.strip().rstrip(".")
        for span in re.findall(r"[0-9.()+\-*/^%\s]+", text)
        if re.search(r"\d", span)
    ]
    if len(spans) != 1 or len(re.findall(_NUMBER, spans[0])) < 2:
        raise UnsupportedExpression("no single arithmetic expression")
    if "%" in spans[0] and re.search(r"[+\-]", spans[0]):
        # "80 - 15%" usually means 80 minus 15% of 80 (68), not 80 - 0.15: do not guess.
        raise UnsupportedExpression("percent sign with + or -")
    expected = parse_expression(spans[0])
    if expected.free_symbols:
        raise UnsupportedExpression("not a number")
    _check_only_allowed_words(text.replace(spans[0], " "))
    return ValueProblem(expected, "arithmetic")


def read_problem(message: str) -> Problem:
    """The supported problem in a student message, or raise UnsupportedExpression."""
    text = _clean_math_text(message)
    equals = text.count("=")
    if equals == 1:
        return _read_equation(text)
    if equals > 1:
        raise UnsupportedExpression("more than one equation (e.g. a system)")
    return _read_percentage(text) or _read_arithmetic(text)


# --- Final answers --------------------------------------------------------------

# Limits for the final-answer line (model output, so its size is not under our
# control). School answers are short; anything longer is not verified, which
# also keeps the work of a check small.
MAX_ANSWER_TEXT_LENGTH = 300  # characters of the final-answer line
MAX_ANSWER_SEGMENTS = 4  # $...$ blocks
MAX_ANSWER_PARTS = 6  # "x_1 = 2", "x_2 = 5", ...
MAX_ANSWER_VALUES = 6


@dataclass(frozen=True)
class AnswerValue:
    value: sympy.Expr
    # For "≈" answers: the largest allowed difference, from the shown decimals.
    tolerance: sympy.Expr | None = None


@dataclass
class FinalAnswer:
    values: list[AnswerValue] = field(default_factory=list)
    # The letters on the left of "=", e.g. {"x"} for "x_1 = 2, x_2 = 3".
    variables: set[str] = field(default_factory=set)
    no_solution: bool = False
    # The answer states two different values for one result, e.g. "x = 3 = 4",
    # or an approximation that does not fit its exact value, e.g. "√2 ≈ 1.73".
    inconsistent: bool = False


_NO_SOLUTION = re.compile(
    r"no (real )?solutions?|has no solutions?|nima (realnih )?rešit|ni (realnih )?rešit|"
    r"brez (realnih )?rešit|\\emptyset|\\varnothing|\\\{\s*\\\}",
    re.IGNORECASE,
)
# Words outside the math that can change what the math claims ("x = 4 is not a
# solution"). With one of them the answer is not verified.
_NEGATION_WORDS = frozenset("not no none never isn ni ne nima noben nobena nobene brez".split())
_LABEL = re.compile(r"^([A-Za-z])(?:_(?:\{[^{}]*\}|\w))?$")
_SPACING = re.compile(r"\\[,;:! ]|\\q?quad\b|~")


def final_answer_text(reply: str) -> str | None:
    """The text after the last "Final answer:" / "Končni odgovor:" label."""
    lowered = reply.lower()
    positions = [
        (lowered.rfind(label.lower()), label) for label in FINAL_ANSWER_LABELS.values()
    ]
    position, label = max(positions)
    if position < 0:
        return None
    rest = reply[position + len(label) :].lstrip("*_ :\t")
    lines = rest.splitlines()
    first = lines[0].strip() if lines else ""
    if not first.strip("*_ ") and len(lines) > 1:
        # The label alone on its line, the answer below it (e.g. in $$...$$).
        first = next((line.strip() for line in lines[1:] if line.strip()), "")
        if first.startswith("$$") and first.count("$$") == 1:
            # $$ ... $$ over several lines
            block = "\n".join(lines[1:])
            start = block.find("$$")
            end = block.find("$$", start + 2)
            first = block[start : end + 2] if end > 0 else first
    return first or None


def _split_top_level(text: str, separators: re.Pattern) -> list[str]:
    """Split at separators that are not inside {...} or (...)."""
    parts, depth, start, index = [], 0, 0, 0
    while index < len(text):
        char = text[index]
        if char in "{(":
            depth += 1
        elif char in "})":
            depth -= 1
        elif depth == 0:
            match = separators.match(text, index)
            if match and match.end() > index:
                parts.append(text[start:index])
                index = start = match.end()
                continue
        if char == "\\":
            # Skip a whole command such as \, or \{ : its characters are not separators.
            command = re.match(r"\\(?:[A-Za-z]+|.)", text[index : index + 40])
            index += command.end() if command else 1
            continue
        index += 1
    parts.append(text[start:])
    return [part for part in parts if part.strip()]


# In an answer, "12,000" could be 12000 or 12.0: do not guess.
_AMBIGUOUS_ANSWER_COMMA = re.compile(r"(?<![\d.,{])[1-9]\d{0,2},\d{3}(?![\d.,])")
# "1.500" is 1500 in Slovenian but 1.5 in English. Allowed only as an
# approximation (x ≈ 1.414), never as an exact claim.
_AMBIGUOUS_ANSWER_DOT = re.compile(r"(?<![\d.])[1-9]\d{0,2}\.\d{3}(?![\d.])")
# An approximation must be a plain decimal number, e.g. "1.41", "-0.5", "\pm 1.41".
_DECIMAL_APPROXIMATION = re.compile(r"^(?:\\pm|[-+])?\s*\d+\.\d+$")
_ANSWER_SEPARATORS = re.compile(r",|;|\\q?quad\b|\\text\{[^{}]*\}|\\lor\b|\\vee\b")
# 1\frac{5}{12} (or 1\frac5{12}) is a mixed number, 1 + 5/12, as written in schools.
_MIXED_NUMBER = re.compile(r"(?<![\w.})])(\d+)\s*\\[dt]?frac\s*(?:\{(\d+)\}|(\d))\s*(?:\{(\d+)\}|(\d))")
# "x = 3" or "x_1 \approx -1.5": a value claimed for a variable.
_ASSIGNMENT = re.compile(r"^\s*[A-Za-z](?:_(?:\{[^{}]*\}|\w))?\s*(?:=|\\approx)\s*[-+]?\s*[\d\\]")


def _decimals(text: str) -> int:
    found = re.findall(r"\.(\d+)", text)
    return max((len(digits) for digits in found), default=0)


def _values_of_side(latex: str) -> list[sympy.Expr]:
    """One side of "=" -> its value(s); "a ± b" gives two values."""
    latex = _MIXED_NUMBER.sub(
        lambda m: f"({m.group(1)}+\\frac{{{m.group(2) or m.group(3)}}}{{{m.group(4) or m.group(5)}}})", latex
    )
    text = latex_to_text(latex)
    text = text.replace("€", " ")
    signs = text.count("±") + text.count("∓")
    if signs > 1:
        raise UnsupportedExpression("more than one ±")
    if signs == 1:
        variants = [text.replace("±", "+").replace("∓", "-"), text.replace("±", "-").replace("∓", "+")]
    else:
        variants = [text]
    values = [parse_expression(variant) for variant in variants]
    if any(value.free_symbols for value in values):
        raise UnsupportedExpression("the answer still contains a variable")
    if any(value.is_real is not True for value in values):
        raise UnsupportedExpression("not a real number")
    return values


def _matches_any(value: AnswerValue, exact: list[sympy.Expr]) -> bool:
    return any(abs(sympy.N(value.value - e, 50)) <= value.tolerance for e in exact)


def _read_answer_part(part: str, answer: FinalAnswer) -> bool:
    """One "x_1 = 2" or "\\frac{17}{12} = 1\\frac{5}{12}" or "x \\approx 1.41".

    Returns True if the part names a variable ("x = ..."), False for a bare value.
    """
    sides = re.split(r"(=|\\approx)", part)
    # sides: [side, "=" or "\approx", side, ...]
    exact: list[list[sympy.Expr]] = []
    approximate: list[AnswerValue] = []
    labeled = False
    for index in range(0, len(sides), 2):
        side = _SPACING.sub(" ", sides[index]).strip()
        if not side:
            raise UnsupportedExpression("empty side of =")
        label = _LABEL.match(side)
        if label:
            answer.variables.add(label.group(1))
            labeled = True
            continue
        is_approximate = index > 0 and sides[index - 1] == "\\approx"
        if is_approximate:
            if not _DECIMAL_APPROXIMATION.match(side):
                # "x ≈ 1" or "x ≈ 3/2": too loose to check, do not guess.
                raise UnsupportedExpression("an approximation must be a decimal number")
            tolerance = sympy.Rational(1, 2) * sympy.Rational(1, 10 ** _decimals(side)) + sympy.Rational(1, 10**9)
            approximate += [AnswerValue(value, tolerance) for value in _values_of_side(side)]
        else:
            if _AMBIGUOUS_ANSWER_DOT.search(side):
                raise UnsupportedExpression("ambiguous number")
            exact.append(_values_of_side(side))
    if not exact and not approximate:
        raise UnsupportedExpression("no value in the answer")
    if exact:
        first = exact[0]
        for other in exact[1:]:
            if len(other) != len(first) or not all(
                any(same_value(a, b) for b in other) for a in first
            ):
                answer.inconsistent = True
        # An approximation that fits none of the exact values is a wrong number.
        if any(not _matches_any(value, first) for value in approximate):
            answer.inconsistent = True
        answer.values.extend(AnswerValue(value) for value in first)
    else:
        answer.values.extend(approximate)
    return labeled


def read_final_answer(reply: str) -> FinalAnswer:
    """The claim on the tutor's final-answer line, or raise UnsupportedExpression."""
    text = final_answer_text(reply)
    if text is None:
        raise UnsupportedExpression("no final answer line")
    if len(text) > MAX_ANSWER_TEXT_LENGTH:
        raise UnsupportedExpression("final answer too long")

    segments = re.findall(r"\$\$(.+?)\$\$|\$(.+?)\$", text, flags=re.DOTALL)
    math = [double or single for double, single in segments]
    if _NO_SOLUTION.search(text):
        if any(_ASSIGNMENT.match(segment) for segment in math):
            raise UnsupportedExpression("no-solution statement together with values")
        return FinalAnswer(no_solution=True)
    if not math:
        raise UnsupportedExpression("the final answer has no LaTeX math")
    if len(math) > MAX_ANSWER_SEGMENTS:
        raise UnsupportedExpression("too many math blocks in the final answer")
    words_outside_math = set(_words(re.sub(r"\$\$.+?\$\$|\$.+?\$", " ", text, flags=re.DOTALL)))
    if words_outside_math & _NEGATION_WORDS:
        raise UnsupportedExpression("a negation next to the answer")

    parts: list[str] = []
    for segment in math:
        if _AMBIGUOUS_ANSWER_COMMA.search(segment):
            raise UnsupportedExpression("ambiguous number")
        segment = segment.replace("{,}", ".")
        if re.search(r"_\{[^}]*,", segment):
            # x_{1,2}: the comma belongs to the label. Any other comma between
            # digits (1,5 a decimal or a list?) is then ambiguous.
            if re.search(r"\d,\d", re.sub(r"_\{[^}]*\}", "", segment)):
                raise UnsupportedExpression("ambiguous comma")
        else:
            segment = re.sub(r"(?<=\d),(?=\d)", ".", segment)  # Slovenian decimal comma
        parts += [part for part in _split_top_level(segment, _ANSWER_SEPARATORS) if part.strip(" \\,;:!~")]
    if len(parts) > MAX_ANSWER_PARTS:
        raise UnsupportedExpression("too many parts in the final answer")

    answer = FinalAnswer()
    labeled = [_read_answer_part(part, answer) for part in parts]
    if not all(labeled) and len(parts) > 1:
        # Several values without "x =" ("$68$ € (a discount of $12$ €)",
        # "$x = 4$ (check: $4 \cdot 4 - 7 = 9$)"): which one is the answer? Do not guess.
        raise UnsupportedExpression("several values, not all of them named")
    if not answer.values:
        raise UnsupportedExpression("no value in the final answer")
    if len(answer.values) > MAX_ANSWER_VALUES:
        raise UnsupportedExpression("too many values in the final answer")
    return answer

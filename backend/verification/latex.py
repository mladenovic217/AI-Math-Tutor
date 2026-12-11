"""Convert the LaTeX of a tutor reply (or a student message) to the plain text
that parser.py reads, e.g. "\\frac{7}{2}" -> "((7)/(2))".

Only a small, known set of commands is converted. Any other command raises
UnsupportedExpression, so unknown notation is never guessed.
"""

import re

from verification.parser import UnsupportedExpression

# Commands that are only spacing or sizing: removed.
_IGNORED_COMMANDS = {
    "left", "right", "displaystyle", "textstyle", "big", "Big", "bigl", "bigr", "Bigl", "Bigr",
    "quad", "qquad",
}
# Commands replaced by plain-text operators.
_OPERATOR_COMMANDS = {
    "cdot": "*",
    "times": "*",
    "div": "/",
    "pm": "±",
    "mp": "∓",
    "approx": "≈",
    "%": "%",
}
_FRACTION_COMMANDS = {"frac", "dfrac", "tfrac"}
# Commands whose argument is plain text: removed with their argument (units, words).
_TEXT_COMMANDS = {"text", "textrm", "mathrm", "textbf", "mbox", "operatorname"}


def _read_group(text: str, start: int) -> tuple[str, int]:
    """Read "{...}" (balanced) or one character at text[start]. Returns (content, end)."""
    while start < len(text) and text[start] == " ":
        start += 1
    if start >= len(text):
        raise UnsupportedExpression("missing argument")
    if text[start] != "{":
        return text[start], start + 1
    depth = 0
    for index in range(start, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1 : index], index + 1
    raise UnsupportedExpression("unbalanced braces")


def latex_to_text(latex: str, depth: int = 0) -> str:
    """Convert LaTeX math (without the $ delimiters) to plain text for the parser.

    The result may still contain "±", "∓", "≈" and "=", which the caller handles.
    """
    if depth > 10:
        raise UnsupportedExpression("LaTeX nested too deeply")
    # Slovenian decimal comma in LaTeX: 3{,}5 -> 3.5
    latex = latex.replace("{,}", ".")
    output: list[str] = []
    index = 0
    while index < len(latex):
        char = latex[index]
        if char == "\\":
            match = re.match(r"\\([A-Za-z]+|.)", latex[index:])
            if match is None:
                raise UnsupportedExpression("lone backslash")
            name = match.group(1)
            index += match.end()
            if name in (",", ";", ":", "!", " "):
                output.append(" ")
            elif name in _IGNORED_COMMANDS:
                output.append(" ")
            elif name in _OPERATOR_COMMANDS:
                output.append(_OPERATOR_COMMANDS[name])
            elif name in _FRACTION_COMMANDS:
                numerator, index = _read_group(latex, index)
                denominator, index = _read_group(latex, index)
                output.append(
                    f"(({latex_to_text(numerator, depth + 1)})/({latex_to_text(denominator, depth + 1)}))"
                )
            elif name == "sqrt":
                if index < len(latex) and latex[index] == "[":
                    raise UnsupportedExpression("only square roots are supported")
                argument, index = _read_group(latex, index)
                output.append(f"sqrt({latex_to_text(argument, depth + 1)})")
            elif name in _TEXT_COMMANDS:
                _, index = _read_group(latex, index)
                output.append(" ")
            elif name in ("{", "}"):
                output.append("(" if name == "{" else ")")
            else:
                raise UnsupportedExpression(f"unsupported LaTeX command \\{name}")
        elif char == "^":
            exponent, index = _read_group(latex, index + 1)
            output.append(f"^({latex_to_text(exponent, depth + 1)})")
        elif char == "{":
            output.append("(")
            index += 1
        elif char == "}":
            output.append(")")
            index += 1
        elif char == "~":
            output.append(" ")
            index += 1
        else:
            output.append(char)
            index += 1
    return "".join(output)

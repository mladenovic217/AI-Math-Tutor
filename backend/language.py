"""Language detection for student messages and tutor replies.

The tutor supports only English and Slovenian. detect_language() returns
"en", "sl" or "unknown". "unknown" means: the text does not clearly show one
of the two languages, for example only a formula ("5x = 20"), a single short
word ("ja", "ne", "ok"), or another language such as Croatian or German.

The rules are simple and explainable:
- Words are scored. Words that clearly belong to one language score 2; short,
  common words that also appear in other languages (e.g. "je", "na", "to") score 1.
- A language needs at least 2 points, more points than the other one, and at
  least one clear (2-point) word. So short shared words ("je", "na", "kako",
  "ja", "ne") are never enough on their own.
- Math between $...$ is ignored, and so are letters like č, š, ž on their own:
  Croatian uses them too.
- Clear Croatian (or Serbian) words or the letters ć / đ mean "unknown",
  because these languages are not supported.

choose_reply_language() then uses the interface language whenever the
message language is unknown.
"""

import re

MIN_SCORE = 2

# --- English -------------------------------------------------------------------

_EN_WEAK = frozenset({"the", "and", "is", "to", "of", "it", "we", "you", "i", "so", "then", "a", "an", "my"})
_EN_STRONG = frozenset({
    "what", "how", "why", "which", "solve", "equation", "equations", "answer", "side", "sides",
    "both", "solution", "first", "step", "next", "get", "got", "add", "subtract", "multiply",
    "divide", "know", "don", "help", "please", "find", "calculate", "correct", "wrong", "does",
    "need", "should", "understand", "explain",
})

# --- Slovenian -------------------------------------------------------------------

# Short words that Croatian (or English, for "in") also has: weak evidence only.
_SL_WEAK = frozenset({"je", "da", "na", "se", "za", "ali", "kako", "koliko", "to", "ni", "in", "pa"})
_SL_STRONG = frozenset({
    "kaj", "ki", "obe", "vem", "zakaj", "sem", "nisem", "ker", "tudi", "lahko", "najprej",
    "potem", "dobim", "dobiš", "dobimo", "delim", "pravilno", "naprej", "kje", "kateri",
    "katera", "moram", "moraš", "zdaj", "sedaj", "razumem", "pomagaj", "prosim", "obeh", "kdo",
})
# Word beginnings that only Slovenian uses (e.g. "enačba", "enačbo", "rešitev", "prištejem").
_SL_STRONG_STEMS = (
    "enačb", "neznank", "reš", "prište", "odšte", "pomnož", "okrajš", "ulom", "pravokotn", "trikotnik",
)

# --- Unsupported languages close to Slovenian (Croatian, Serbian, Bosnian) ---------

_UNSUPPORTED_LETTERS = ("ć", "đ")
_UNSUPPORTED_WORDS = frozenset({
    "što", "šta", "zašto", "ili", "jer", "nije", "trebam", "molim", "mogu", "zadatak",
    "jesam", "nisam", "dobijem", "dobiješ", "ovo", "ovaj", "ovu",
})
_UNSUPPORTED_STEMS = ("jednadžb", "jednačin", "riješ", "rješ", "nepoznanic", "oduzm", "podijel", "zadatk")


def strip_math(text: str) -> str:
    """Remove LaTeX math ($$...$$ and $...$), which says nothing about the language."""
    return re.sub(r"\$\$.*?\$\$|\$[^$]*\$", " ", text, flags=re.S)


def _words(text: str) -> list[str]:
    # Letters only: numbers, symbols and formulas without $ (e.g. "5x = 20") give no words
    # except single letters like "x", which are in no word list.
    return re.findall(r"[^\W\d_]+", strip_math(text).lower())


def _is_unsupported(words: list[str], text: str) -> bool:
    lowered = text.lower()
    return (
        any(letter in lowered for letter in _UNSUPPORTED_LETTERS)
        or any(word in _UNSUPPORTED_WORDS for word in words)
        or any(word.startswith(_UNSUPPORTED_STEMS) for word in words)
    )


def _english_points(word: str) -> int:
    return 2 if word in _EN_STRONG else 1 if word in _EN_WEAK else 0


def _slovenian_points(word: str) -> int:
    if word in _SL_STRONG or word.startswith(_SL_STRONG_STEMS):
        return 2
    return 1 if word in _SL_WEAK else 0


def detect_language(text: str) -> str:
    """Return "en", "sl" or "unknown" (see the module description)."""
    words = _words(text)
    if _is_unsupported(words, text):
        return "unknown"
    english = [_english_points(w) for w in words]
    slovenian = [_slovenian_points(w) for w in words]
    en_score, sl_score = sum(english), sum(slovenian)
    if en_score >= MIN_SCORE and en_score > sl_score and 2 in english:
        return "en"
    if sl_score >= MIN_SCORE and sl_score > en_score and 2 in slovenian:
        return "sl"
    return "unknown"


def choose_reply_language(latest_message: str, ui_language: str) -> str:
    """The language of the latest message if it is clear, otherwise the interface language."""
    detected = detect_language(latest_message)
    return ui_language if detected == "unknown" else detected

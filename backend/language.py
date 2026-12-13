"""Language detection for student messages and tutor replies.

The tutor supports only English and Slovenian. detect_language() returns
"en", "sl" or "unknown". "unknown" means: the text does not clearly show one
of the two languages, for example only a formula ("5x = 20"), a single short
word ("ja", "ne", "ok"), or another language such as Croatian or German.

The rules are simple and explainable:
- Words are scored. CLEAR words, which belong to one supported language only,
  score 2. SHARED words, which other languages use too ("je", "na", "is"), score 1.
- A language needs at least 2 points, more points than the other one, and at
  least one clear word. So shared words are never enough, however many there are.
- Clear Croatian or Serbian words, or the letters ć / đ, mean "unknown",
  because these languages are not supported.
- Formulas are ignored, and so are letters like č, š, ž on their own: Croatian
  and Serbian use them too.

Which list does a Slovenian word belong to? Ask: is it ALSO a normal Croatian or
Serbian word? Many math words are: "izračunaj", "koliko", "reši" (Serbian),
"pomnoži", "funkcija", "vrednost" (Serbian). They are SHARED, so a message with
nothing else ("Izračunaj 3/4 + 5/6") stays "unknown": the detector never guesses
between the three languages. "enačba", "določi" or "nariši" are only Slovenian,
so one of them is enough.

choose_reply_language() then uses the interface language whenever the
message language is unknown.
"""

import re
import unicodedata

MIN_SCORE = 2
CLEAR_POINTS = 2
SHARED_POINTS = 1


def _word_set(text: str) -> frozenset[str]:
    return frozenset(text.split())


# --- English -------------------------------------------------------------------

# Also words in other languages (Slovenian "to", "so", "a"; Spanish "determine", "total").
_EN_SHARED = _word_set("""
    and is to of it we you i so then a an my for has are by on be do me
    determine total area angle triangle fraction fractions volume
""")
# Not Slovenian words: "let" (years), "most" (bridge), "pet" (five) and "plot"
# (fence) must never be added here.
_EN_CLEAR = _word_set("""
    the this that these there with from into between because if not can could would should
    what how why which where when who many much old long

    solve solving solved calculate compute evaluate simplify simplified factor factorise factorize
    expand find draw sketch graph prove show write convert round compare estimate check
    differentiate integrate explain understand help please need know don does want tell give hint work stuck

    add adding added subtract subtracting subtracted multiply multiplying multiplied
    divide dividing divided get got equals equal

    equation equations inequality system answer solution solutions side sides both expression
    first next last step steps value values number numbers sum difference product quotient
    root roots square squared cube cubed power zeros percent percentage average mean probability
    derivative rectangle circle perimeter circumference length height width right correct wrong
    price cost costs increase increased decrease decreased reduced discount cheaper
""")

# --- Slovenian -------------------------------------------------------------------

# Croatian and/or Serbian (or English, for "in" and "so") have the same word.
_SL_SHARED = _word_set("""
    je da na se za ali kako koliko to ni in pa so od
    obe obema delim pravilno moram moraš razumem pomagaj vrednost cena koren
""")
_SL_SHARED_STEMS = ("izračun", "reš", "pomnož", "izraz", "funkcij", "zapiš")

_SL_CLEAR = _word_set("""
    kaj kdo kje kdaj zakaj ki ker če kot tudi lahko še že ampak vse vsi vsak vsaka vseh nič
    kateri katera katero katere katerega katerem katerih katerim
    sem nisem jaz bom boš vem prosim prav narobe napačno
    najprej potem naprej zdaj sedaj obeh dobim dobiš dobimo iščem iščemo najdi
    nalogo krog kroga krogu evrov več skupaj jih
""")
# Word beginnings, so that every ending is covered ("enačba", "enačbo", "enačbe").
# A stem also matches text typed without č, š, ž ("enacbo"), as on a phone. It must
# therefore stay unlike English, Croatian and Serbian words without those letters:
# "štev" would match the name "Steve".
_SL_CLEAR_STEMS = (
    # what to do
    "določ", "poenostav", "razstav", "nariš", "poišč", "sešte", "odšte", "prište", "okrajš",
    "krajšaj", "zmanjš", "zniž", "primerjaj", "prever", "rešuj", "izpostav",
    # algebra
    "enačb", "neenačb", "neznank", "rešitev", "rešitv", "ničl", "ničel", "ulom", "števec", "števc",
    "števil", "števk", "imenovalec", "imenovalc", "odstot", "člen", "vsot", "zmnožek", "zmnožk",
    "korenjen", "odvod", "zaporedj", "povpreč", "verjetnost", "kolikšn", "enak", "manjš", "večj",
    "oklepaj", "hitrost",
    # geometry
    "trikotnik", "štirikotn", "večkotn", "pravokotn", "ploščin", "prostornin", "obseg", "dolžin",
    "krožnic", "polmer", "premic", "presečišč", "vzporedn",
)
# Only with the right letters: without them these are Croatian or Serbian words
# ("visina", "povecaj" for "povećaj").
_SL_CLEAR_EXACT_STEMS = ("višin", "poveča")

# --- Unsupported languages close to Slovenian (Croatian, Serbian, Bosnian) ---------

_UNSUPPORTED_LETTERS = ("ć", "đ")
_UNSUPPORTED_WORDS = _word_set("""
    što šta zašto ili jer ako nije nema nisam jesam bih trebam molim mogu sada gdje gde
    koji koja koje koju kolika ovo ovaj ovu dobijem dobiješ dobijam posto razumijem saberi
""")
_UNSUPPORTED_STEMS = (
    "jednadžb", "jednačin", "jednak", "riješ", "rješ", "nepoznanic", "oduzm", "podijel", "dijel",
    "zadatak", "zadatk", "nacrtaj", "pojednostav", "rastav", "korijen", "postot", "razlomak",
    "razlomk", "razlomc", "nultočk", "nazivnik", "imenilac", "imenioc", "broj", "zbroj", "sabir",
    "trokut", "trougao", "trougl", "pravokutn", "pravougaon", "pravougl", "duljin", "dužin",
    "vrijednost", "vjerojatn", "verovatn", "opseg", "polumjer", "poluprečnik", "cijen", "smanj",
)

_WITHOUT_CARON = str.maketrans("čšž", "csz")


def _plain(text: str) -> str:
    """The text as typed on a keyboard without č, š, ž."""
    return text.translate(_WITHOUT_CARON)


_SL_SHARED_STEMS_PLAIN = tuple(map(_plain, _SL_SHARED_STEMS))
_SL_CLEAR_STEMS_PLAIN = tuple(map(_plain, _SL_CLEAR_STEMS))
_UNSUPPORTED_STEMS_PLAIN = tuple(map(_plain, _UNSUPPORTED_STEMS))


def strip_math(text: str) -> str:
    """Remove LaTeX math ($$...$$ and $...$), which says nothing about the language."""
    return re.sub(r"\$\$.*?\$\$|\$[^$]*\$", " ", text, flags=re.S)


def _words(text: str) -> list[str]:
    # Letters only: numbers, symbols and formulas without $ (e.g. "5x = 20") give no words
    # except single letters like "x", which are in no word list. LaTeX commands outside
    # $...$ (e.g. "\sum") are removed, because some look like English words.
    without_commands = re.sub(r"\\[A-Za-z]+", " ", strip_math(text))
    return re.findall(r"[^\W\d_]+", without_commands.lower())


def _is_unsupported(words: list[str]) -> bool:
    return any(
        word in _UNSUPPORTED_WORDS
        or any(letter in word for letter in _UNSUPPORTED_LETTERS)
        or _plain(word).startswith(_UNSUPPORTED_STEMS_PLAIN)
        for word in words
    )


def _english_points(word: str) -> int:
    if word in _EN_CLEAR:
        return CLEAR_POINTS
    return SHARED_POINTS if word in _EN_SHARED else 0


def _slovenian_points(word: str) -> int:
    plain = _plain(word)
    if (
        word in _SL_CLEAR
        or word.startswith(_SL_CLEAR_EXACT_STEMS)
        or plain.startswith(_SL_CLEAR_STEMS_PLAIN)
    ):
        return CLEAR_POINTS
    if word in _SL_SHARED or plain.startswith(_SL_SHARED_STEMS_PLAIN):
        return SHARED_POINTS
    return 0


def detect_language(text: str) -> str:
    """Return "en", "sl" or "unknown" (see the module description)."""
    # NFC: some devices send "č" as "c" + a separate accent.
    words = _words(unicodedata.normalize("NFC", text))
    if _is_unsupported(words):
        return "unknown"
    english = [_english_points(w) for w in words]
    slovenian = [_slovenian_points(w) for w in words]
    en_score, sl_score = sum(english), sum(slovenian)
    if en_score >= MIN_SCORE and en_score > sl_score and CLEAR_POINTS in english:
        return "en"
    if sl_score >= MIN_SCORE and sl_score > en_score and CLEAR_POINTS in slovenian:
        return "sl"
    return "unknown"


def choose_reply_language(latest_message: str, ui_language: str) -> str:
    """The language of the latest message if it is clear, otherwise the interface language."""
    detected = detect_language(latest_message)
    return ui_language if detected == "unknown" else detected

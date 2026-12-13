"""Tests for language.py: detecting the language of a student message and
choosing the reply language (message language first, interface language as fallback).

Pure text logic: no AI provider, no network.
"""

import unicodedata

import pytest

import language
from language import choose_reply_language, detect_language, strip_math

# --- Clear English and Slovenian ---------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "Solve 4x - 7 = 9",
        "I add 2 to both sides and get 3x = 12.",
        "I don't know",
        "What is the next step?",
        "Help",
    ],
)
def test_clear_english_is_detected(text):
    assert detect_language(text) == "en"


@pytest.mark.parametrize(
    "text",
    [
        "Reši enačbo 2x = 7",
        "Prištejem 2 na obeh straneh.",
        "Prištejem 3 in dobim 4x = 16.",
        "ne vem",  # short, but "vem" is clearly Slovenian
        "Ne vem, kako naprej.",
        "Kaj naj naredim?",
        "Pomagaj mi prosim",
        "Ne znam rešiti te enačbe.",  # "znam" is Slovenian too, not a Croatian marker
    ],
)
def test_clear_slovenian_is_detected(text):
    assert detect_language(text) == "sl"


# --- Ambiguous: formulas, numbers and single short words --------------------------


@pytest.mark.parametrize(
    "text",
    ["5x = 20", "x^2 - 9 = 0", "3x + 4 = 19", "$x = 4$", "42", "", "   "],
)
def test_formulas_and_numbers_are_unknown(text):
    assert detect_language(text) == "unknown"


@pytest.mark.parametrize(
    "text",
    ["ja", "ne", "ok", "no", "yes", "kako?", "x je 5", "Koliko je 2 + 2?", "Hvala"],
)
def test_short_or_shared_words_alone_are_not_enough(text):
    # Words that Croatian (or English) shares with Slovenian, or a single short
    # word, do not show the language clearly: the interface language decides.
    assert detect_language(text) == "unknown"


# --- Unsupported languages ------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "Riješi jednadžbu 2x + 3 = 7",  # Croatian
        "Što je x?",  # Croatian, contains š
        "Ne znam kako riješiti ovaj zadatak.",  # Croatian
        "Koliko je rješenje? Hvala",  # Croatian with words shared with Slovenian
        "Treba mi pomoć",  # Croatian letter ć
        "Ne znam kako",  # Croatian / Serbian: only shared words, no clear Slovenian word
        "Reši jednačinu 2x = 4",  # Serbian
        "Kako da rešim ovo?",  # Serbian, close to Slovenian ("rešim") but "ovo" is not Slovenian
        "Реши једначину 2x = 4",  # Serbian, Cyrillic
        "Löse die Gleichung 2x = 4",  # German
        "Resuelve 2x = 4",  # Spanish
    ],
)
def test_unsupported_languages_are_unknown(text):
    assert detect_language(text) == "unknown"


def test_croatian_letters_c_s_z_alone_do_not_make_slovenian():
    # č, š, ž are used in Croatian too, so they are not evidence on their own.
    assert detect_language("čšž čšž čšž") == "unknown"


# --- Math is ignored -----------------------------------------------------------------------


def test_math_between_dollars_is_ignored():
    assert strip_math("Delimo z $2$: $$x = \\frac{7}{2}$$") == "Delimo z  :  "
    assert detect_language("$the and is what$") == "unknown"


def test_longer_tutor_replies_are_detected():
    assert detect_language("Pravilno. Kaj moraš sedaj storiti z obema stranema enačbe, da osamiš neznanko $x$?") == "sl"
    assert detect_language("Correct. What operation do you need to apply to both sides to isolate $x$?") == "en"


# --- Choosing the reply language -----------------------------------------------------------


@pytest.mark.parametrize(
    ("ui_language", "student_text", "expected"),
    [
        ("en", "5x = 20", "en"),  # UI English + formula -> English
        ("sl", "5x = 20", "sl"),  # UI Slovenian + formula -> Slovenian
        ("sl", "I add 2 to both sides and get 3x = 12.", "en"),  # UI SL + clear English -> English
        ("en", "Prištejem 2 na obeh straneh.", "sl"),  # UI EN + clear Slovenian -> Slovenian
    ],
)
def test_message_language_first_interface_language_as_fallback(ui_language, student_text, expected):
    assert choose_reply_language(student_text, ui_language) == expected


@pytest.mark.parametrize("ui_language", ["en", "sl"])
@pytest.mark.parametrize("text", ["Riješi jednadžbu 2x + 3 = 7", "Löse die Gleichung 2x = 4", "ja", "ne"])
def test_unsupported_or_ambiguous_messages_use_the_interface_language(ui_language, text):
    assert choose_reply_language(text, ui_language) == ui_language


def test_repeated_toggling_in_both_directions():
    toggles = ["en", "sl", "en", "sl", "sl", "en"]
    # Formula only: follows every toggle.
    assert [choose_reply_language("5x = 20", ui) for ui in toggles] == toggles
    # Clear messages: the message language wins every time.
    assert {choose_reply_language("I add 2 to both sides and get 3x = 12.", ui) for ui in toggles} == {"en"}
    assert {choose_reply_language("Prištejem 2 na obeh straneh.", ui) for ui in toggles} == {"sl"}


def test_language_toggle_regression_messages():
    # The latest student messages of the two regression cases in problems.json.
    assert choose_reply_language("5x = 20", "sl") == "sl"
    assert choose_reply_language("I add 2 to both sides and get 3x = 12.", "sl") == "en"


# --- Math instructions, whatever the interface language -------------------------------------
# Regression: "Določi ničle ..." or "Simplify ..." was not recognized, so the reply
# came in the interface language instead of the student's.


@pytest.mark.parametrize("ui_language", ["en", "sl"])
@pytest.mark.parametrize(
    "text",
    [
        # Short instructions
        "Poenostavi izraz 2(x + 3) - x",
        "Določi ničle funkcije f(x) = x^2 - 4",
        "Nariši graf funkcije y = 2x + 1",
        "Razstavi x^2 - 9",
        "Poišči x: 2x = 8",
        "Seštej 1/2 in 1/3",
        "Okrajšaj ulomek 12/18",
        "Zaokroži število 3,14159",
        # Full questions, decimal commas
        "Cena majice je 40 evrov. Znižali so jo za 15 %. Kolikšna je nova cena?",
        "Izračunaj ploščino kvadrata s stranico 2,5 cm.",
        "Izračunaj 2/3 + 3/4 in rezultat zapiši kot okrajšan ulomek.",
        "Kolikšna je dolžina krožnice s polmerom 3 cm?",
        "Vlak vozi s hitrostjo 80 km/h. Koliko prevozi v 3 urah?",
        "Marko ima 5 jabolk, Ana pa 3 več. Koliko jih imata skupaj?",
        "Odpravi oklepaje: 2(x + 3)",
        # Mostly notation: one clear word is enough
        "x^2 - 7x + 12 = 0, x > 0, ničle?",
        "a) 3x + 5 = 20\nb) enačba 0,5x = 1,75\nc) 2/3 + 3/4",
        # A photo transcription with an unreadable symbol
        "Reši enačbo x^2 - [?]x + 12 = 0",
    ],
)
def test_slovenian_math_is_answered_in_slovenian(text, ui_language):
    assert choose_reply_language(text, ui_language) == "sl"


@pytest.mark.parametrize("ui_language", ["en", "sl"])
@pytest.mark.parametrize(
    "text",
    [
        "Simplify 2(x + 3) - x",
        "Factor x^2 - 9",
        "Evaluate 3/4 + 5/6",
        "Find x: 2x = 8",
        "Determine the zeros of f(x) = x^2 - 4",
        "Graph y = 2x + 1",
        "Expand (x + 2)^2",
        "What is 12.5% of 240?",
        "The price of a 40 euro shirt is reduced by 15%. What is the new price?",
        "a) 3x + 5 = 20\nb) the equation 0.5x = 1.75\nc) 2/3 + 3/4",
        "Steve has 3 apples and gives 1 to Ana. How many are left?",  # not "števec"
    ],
)
def test_english_math_is_answered_in_english(text, ui_language):
    assert choose_reply_language(text, ui_language) == "en"


@pytest.mark.parametrize(
    "text",
    ["Resi enacbo 2x = 7", "Doloci nicle", "Poisci x", "Narisi graf", "Izracunaj ploscino kvadrata"],
)
def test_slovenian_typed_without_carons_is_detected(text):
    assert detect_language(text) == "sl"


def test_letters_sent_as_letter_plus_accent_are_detected():
    decomposed = unicodedata.normalize("NFD", "Določi ničle")
    assert decomposed != "Določi ničle"
    assert detect_language(decomposed) == "sl"


# --- Never guess between Slovenian, Croatian and Serbian -------------------------------------


@pytest.mark.parametrize("ui_language", ["en", "sl"])
@pytest.mark.parametrize(
    "text",
    [
        "Izračunaj 3/4 + 5/6",  # the same in all three languages
        "Koliko je 12,5 % od 240?",  # the same in all three languages
        "Pomnoži 3/4 i 5/6",
        "Reši 2x + 3 = 7",  # Serbian too
        "Izračunaj vrednost izraza 2x za x = 3",  # Serbian too
        "Ne razumem",  # Serbian too
        "Pravilno",
        "Moram li da delim?",
    ],
)
def test_words_shared_with_croatian_or_serbian_use_the_interface_language(text, ui_language):
    assert detect_language(text) == "unknown"
    assert choose_reply_language(text, ui_language) == ui_language


@pytest.mark.parametrize(
    "text",
    [
        # Croatian
        "Nacrtaj graf funkcije y = 2x",
        "Pojednostavi izraz 2(x + 3)",
        "Odredi nultočke funkcije",
        "Rastavi na faktore x^2 - 9",
        "Izračunaj površinu trokuta",
        "Izracunaj visinu trokuta",  # without carons
        "Povecaj 80 za 15 %",  # "povećaj" without the accent, not Slovenian "povečaj"
        "Cijena majice je 40 eura. Kolika je nova cijena?",
        "Skrati razlomak 12/18",
        "Marko ima 5 jabuka, a Ana 3 više. Koliko imaju zajedno?",
        "Vlak vozi brzinom 80 km/h. Koliko prijeđe za 3 sata?",
        "Odredi koordinate tjemena parabole",
        "Pretvori u decimalni broj",
        "Objasni mi zadatak",
        # Serbian
        "Izračunaj dužinu stranice",
        "Reši sistem jednačina",
        "Resi jednacinu 2x = 4",
        "Šta je kvadratna funkcija?",
        "Od obe strane oduzmem 3",
        "Podeli obe strane sa 2",
        "Uprosti izraz",
        "Kako se racuna visina trougla?",
        "Cena je snižena za 15%. Kolika je nova cena?",
        "Da li je tačno x = 3?",
    ],
)
def test_croatian_and_serbian_math_is_never_taken_for_slovenian(text):
    assert detect_language(text) == "unknown"


# --- Mixed languages ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Solve enačbo 2x = 4", "unknown"),  # as much of one as of the other
        ("Can you solve the equation 2x = 4, prosim?", "en"),  # mostly English
        ("Ne vem, zakaj je to enako. Help", "sl"),  # mostly Slovenian
        ("Reši enačbu i jednačinu 2x = 4", "unknown"),  # a clear Serbian word
    ],
)
def test_mixed_messages_follow_the_clearly_stronger_language(text, expected):
    assert detect_language(text) == expected


@pytest.mark.parametrize("text", [r"3 \times 4 \div 2", r"\sum x", r"\text{}\frac{1}{2}", "sin(x) + log(x)"])
def test_latex_commands_and_function_names_are_not_words(text):
    assert detect_language(text) == "unknown"


@pytest.mark.parametrize(
    "text", ["Résous 2x = 4", "Calcule l'aire du triangle", "Risolvi 2x = 4", "Determine x", "Berechne 2 + 2"]
)
def test_other_languages_stay_unknown(text):
    assert detect_language(text) == "unknown"


# --- The word lists themselves -------------------------------------------------------------------


def test_word_lists_do_not_contradict_each_other():
    english = language._EN_CLEAR
    assert not {w for w in english if language._slovenian_points(w)}
    assert not {w for w in english if language._is_unsupported([w])}
    slovenian = language._SL_CLEAR | language._SL_SHARED | set(language._SL_CLEAR_STEMS)
    assert not {w for w in slovenian if language._is_unsupported([w])}

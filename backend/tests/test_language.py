"""Tests for language.py: detecting the language of a student message and
choosing the reply language (message language first, interface language as fallback).

Pure text logic: no AI provider, no network.
"""

import pytest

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

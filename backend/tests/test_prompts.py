"""Tests for the system prompt logic in prompts.py.

These tests only build text: no AI provider, no network, no API key.
"""

import pytest

from prompts import (
    FINAL_ANSWER_LABELS,
    FORMATTING_RULES,
    MODE_RULES,
    ROLE_RULES,
    build_language_rules,
    build_system_prompt,
)

ALL_COMBINATIONS = [
    ("direct", "en"),
    ("direct", "sl"),
    ("socratic", "en"),
    ("socratic", "sl"),
]


# --- Structure -------------------------------------------------------------


@pytest.mark.parametrize(("mode", "ui_language"), ALL_COMBINATIONS)
def test_prompt_contains_all_four_sections_in_order(mode, ui_language):
    prompt = build_system_prompt(mode, ui_language)
    sections = [ROLE_RULES, MODE_RULES[mode], build_language_rules(ui_language), FORMATTING_RULES]
    positions = [prompt.index(section) for section in sections]
    assert positions == sorted(positions)


@pytest.mark.parametrize(("mode", "ui_language"), ALL_COMBINATIONS)
def test_prompt_has_no_unfilled_placeholders(mode, ui_language):
    prompt = build_system_prompt(mode, ui_language)
    assert "{fallback}" not in prompt
    assert "{FINAL_ANSWER_LABELS" not in prompt


def test_all_four_combinations_produce_different_prompts():
    prompts = {build_system_prompt(mode, lang) for mode, lang in ALL_COMBINATIONS}
    assert len(prompts) == 4


def test_prompt_is_the_same_every_time():
    assert build_system_prompt("direct", "en") == build_system_prompt("direct", "en")


# --- Modes -----------------------------------------------------------------


def test_direct_mode_uses_only_direct_rules():
    prompt = build_system_prompt("direct", "en")
    assert "MODE: DIRECT SOLUTION" in prompt
    assert "MODE: SOCRATIC TUTORING" not in prompt


def test_direct_mode_asks_for_numbered_steps_and_final_answer():
    rules = MODE_RULES["direct"]
    assert "numbered steps" in rules
    assert "final-answer label" in rules


def test_socratic_mode_uses_only_socratic_rules():
    prompt = build_system_prompt("socratic", "en")
    assert "MODE: SOCRATIC TUTORING" in prompt
    assert "MODE: DIRECT SOLUTION" not in prompt


def test_socratic_mode_asks_exactly_one_question_per_reply():
    assert "exactly ONE short guiding question per reply" in MODE_RULES["socratic"]


def test_socratic_mode_does_not_reveal_the_final_answer():
    rules = MODE_RULES["socratic"]
    assert "Do NOT reveal the final answer" in rules
    assert "even if the student asks for it directly" in rules


# --- Language --------------------------------------------------------------


@pytest.mark.parametrize("ui_language", ["en", "sl"])
def test_latest_message_language_has_priority(ui_language):
    rules = build_language_rules(ui_language)
    assert "language of the student's LATEST message" in rules


def test_english_ui_falls_back_to_english_when_ambiguous():
    rules = build_language_rules("en")
    assert 'such as "2x + 3 = 7"), reply in English.' in rules
    assert "any other language, reply in English." in rules


def test_slovenian_ui_falls_back_to_slovenian_when_ambiguous():
    rules = build_language_rules("sl")
    assert 'such as "2x + 3 = 7"), reply in Slovenian.' in rules
    assert "any other language, reply in Slovenian." in rules


@pytest.mark.parametrize("ui_language", ["en", "sl"])
def test_only_english_and_slovenian_are_supported(ui_language):
    assert "only two languages: English and Slovenian" in build_language_rules(ui_language)


@pytest.mark.parametrize("ui_language", ["en", "sl"])
def test_both_final_answer_labels_are_listed(ui_language):
    rules = build_language_rules(ui_language)
    assert FINAL_ANSWER_LABELS["en"] in rules
    assert FINAL_ANSWER_LABELS["sl"] in rules
    assert FINAL_ANSWER_LABELS["sl"] == "Končni odgovor:"


# --- Level and formatting --------------------------------------------------


def test_explanations_are_at_high_school_level():
    assert "high-school students" in ROLE_RULES
    assert "high-school level" in ROLE_RULES


def test_formulas_use_latex_with_dollar_delimiters():
    assert "LaTeX" in FORMATTING_RULES
    assert "single dollar signs" in FORMATTING_RULES
    assert "double dollar signs" in FORMATTING_RULES
    # The example LaTeX must keep its backslashes (e.g. \frac, \sqrt).
    assert r"\frac{-b \pm \sqrt{b^2 - 4ac}}{2a}" in FORMATTING_RULES
    assert r"Do not use \( \) or \[ \] delimiters" in FORMATTING_RULES


# --- Invalid input ---------------------------------------------------------


@pytest.mark.parametrize("mode", ["", "magic", "Direct", None])
def test_unsupported_mode_raises_value_error(mode):
    with pytest.raises(ValueError, match="Unsupported mode"):
        build_system_prompt(mode, "en")


@pytest.mark.parametrize("ui_language", ["", "de", "SL", "hr", None])
def test_unsupported_language_raises_value_error(ui_language):
    with pytest.raises(ValueError, match="Unsupported ui_language"):
        build_system_prompt("direct", ui_language)

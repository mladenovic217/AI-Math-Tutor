"""Tests for the system prompt logic in prompts.py.

These tests only build text: no AI provider, no network, no API key.
"""

import pytest

from prompts import (
    FINAL_ANSWER_LABELS,
    FORMATTING_RULES,
    MODE_RULES,
    ROLE_RULES,
    SLOVENIAN_TERMS,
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
    rules = MODE_RULES["socratic"]
    assert "End every reply with exactly ONE question" in rules
    assert "It must be the only question in the reply" in rules


# --- Day 3: Socratic questions guide to the next mathematical step ------------


def test_socratic_question_is_about_the_next_mathematical_step():
    rules = MODE_RULES["socratic"]
    assert "single next mathematical step" in rules
    assert "Do not give the result of the step you are asking about" in rules


def test_socratic_mode_never_asks_about_preferences():
    rules = MODE_RULES["socratic"]
    assert "Never ask which method the student prefers" in rules
    assert "Choose the most suitable method yourself" in rules


def test_socratic_mode_has_good_and_bad_question_examples():
    rules = MODE_RULES["socratic"]
    assert "Example of a good question" in rules
    assert "product of $6$ and a sum of $-5$" in rules
    assert "Example of a bad question" in rules


def test_socratic_final_reply_is_the_only_one_without_a_question():
    assert "Only this last reply has no question" in MODE_RULES["socratic"]


def test_socratic_short_confirmation_in_both_languages():
    rules = MODE_RULES["socratic"]
    assert '"Correct."' in rules
    assert '"Pravilno."' in rules


# --- Day 3: Direct mode final answer in LaTeX ---------------------------------


def test_direct_mode_final_answer_is_written_in_latex():
    rules = MODE_RULES["direct"]
    assert "followed by the result in LaTeX" in rules
    assert "**Final answer:** $x = 3$" in rules


def test_direct_mode_shows_format_for_several_solutions():
    assert r"$x_1 = 2,\ x_2 = 3$" in MODE_RULES["direct"]


def test_direct_mode_check_is_the_last_step():
    assert "make the check" in MODE_RULES["direct"]
    assert "the last numbered step" in MODE_RULES["direct"]


def test_formatting_requires_latex_for_numbers_and_final_answer():
    assert "single numbers and variables inside sentences, and the final answer" in FORMATTING_RULES


# --- Day 3: no praise, no trivial steps -----------------------------------------


def test_no_praise_or_filler_phrases():
    assert "Do not use praise or filler phrases" in ROLE_RULES
    assert '"Great question!"' in ROLE_RULES
    assert "encouraging" not in ROLE_RULES


def test_no_steps_that_only_rewrite_the_problem():
    assert "Do not add steps that only copy or rewrite the given problem" in ROLE_RULES


# --- Day 3: Slovenian wording and terminology ---------------------------------


@pytest.mark.parametrize("ui_language", ["en", "sl"])
def test_slovenian_rules_are_present_for_both_interface_languages(ui_language):
    # A Slovenian question can arrive with the English interface, so the
    # Slovenian rules must always be part of the prompt.
    rules = build_language_rules(ui_language)
    assert 'informally with "ti"' in rules
    assert "decimal comma" in rules
    assert "Do not invent words" in rules


def test_slovenian_decimal_comma_example_is_valid_latex():
    # {,} keeps LaTeX from adding a space after the comma.
    assert "$3{,}5$" in build_language_rules("sl")


@pytest.mark.parametrize(
    ("english", "slovenian"),
    [
        ("equation", "enačba"),
        ("unknown", "neznanka"),
        ("completing the square", "dopolnitev do popolnega kvadrata"),
        ("check (by substitution)", "preizkus"),
        ("Pythagorean theorem", "Pitagorov izrek"),
    ],
)
def test_glossary_terms_are_in_the_prompt(english, slovenian):
    assert f"{english} -> {slovenian}" in build_system_prompt("direct", "en")


def test_every_glossary_term_is_listed_once():
    rules = build_language_rules("sl")
    for english, slovenian in SLOVENIAN_TERMS:
        assert rules.count(f"- {english} -> {slovenian}") == 1


# --- Day 3 round 2: the three issues from the smoke run --------------------------


def test_direct_step_one_must_change_the_problem():
    rules = MODE_RULES["direct"]
    assert "Step 1 must already change the problem" in rules
    assert 'Bad step 1: "The equation is $2x = 7$." / "Enačba se glasi $2x = 7$."' in rules
    assert r'Good step 1: "Divide both sides by $2$: $x = \frac{7}{2}$."' in rules


def test_slovenian_direct_uses_first_person_plural():
    rules = build_language_rules("sl")
    assert "In a direct solution, describe the steps in the first-person plural" in rules
    assert '"delimo", "dobimo", "naredimo preizkus"' in rules


def test_slovenian_socratic_keeps_informal_ti():
    rules = build_language_rules("sl")
    assert '"Kaj dobiš?"' in rules
    assert "every question and hint in Socratic tutoring" in rules


@pytest.mark.parametrize("ui_language", ["en", "sl"])
def test_slovenian_dual_forms_are_forbidden_with_replacements(ui_language):
    rules = build_language_rules(ui_language)
    assert "Never use the dual" in rules
    for dual in ("morava", "narediva", "osamiva", "vstaviva", "midva", "nama", "naju"):
        assert f'"{dual}"' in rules
    assert '"moramo", "naredimo", "osamimo", "vstavimo"' in rules


def test_operations_on_both_sides_are_described_precisely():
    assert 'say "both sides" (for example "Add $9$ to both sides"), never only one side' in ROLE_RULES


@pytest.mark.parametrize("ui_language", ["en", "sl"])
def test_slovenian_operations_on_both_sides_with_wrong_and_right_examples(ui_language):
    rules = build_language_rules(ui_language)
    assert '"Obema stranema enačbe prištejemo $9$"' in rules
    assert '"Od obeh strani enačbe odštejemo $2$"' in rules
    assert '"Obe strani enačbe delimo s $3$"' in rules
    assert 'Never write "Na desno stran enačbe prištejemo $9$"' in rules


def test_dual_rule_still_allows_the_dual_of_both_sides():
    # "obema stranema" is grammatically dual but correct: the ban is only for "we two" forms.
    assert '"obe strani" and "obema stranema", are correct and required' in build_language_rules("sl")


def test_delimiters_must_not_switch_within_a_reply():
    assert "Never switch delimiters in the middle of a reply" in FORMATTING_RULES
    assert r"Wrong: for $x = 3$ we get $3^2 - 9 = 0$, and for $x = -3$ we get \((-3)^2 - 9 = 0\)." in FORMATTING_RULES
    assert "Right: for $x = 3$ we get $3^2 - 9 = 0$, and for $x = -3$ we get $(-3)^2 - 9 = 0$." in FORMATTING_RULES


@pytest.mark.parametrize(("mode", "ui_language"), ALL_COMBINATIONS)
def test_prompt_ends_with_the_delimiter_self_check(mode, ui_language):
    # Models follow the last instruction most closely, so the delimiter rule is repeated last.
    last_line = build_system_prompt(mode, ui_language).splitlines()[-1]
    assert last_line == r"- Before you finish, check that every piece of math is between $ $ or $$ $$ and that there is no \( \) or \[ \]."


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
    assert r"Do not use \( \) or \[ \] delimiters anywhere in the reply" in FORMATTING_RULES


# --- Invalid input ---------------------------------------------------------


@pytest.mark.parametrize("mode", ["", "magic", "Direct", None])
def test_unsupported_mode_raises_value_error(mode):
    with pytest.raises(ValueError, match="Unsupported mode"):
        build_system_prompt(mode, "en")


@pytest.mark.parametrize("ui_language", ["", "de", "SL", "hr", None])
def test_unsupported_language_raises_value_error(ui_language):
    with pytest.raises(ValueError, match="Unsupported ui_language"):
        build_system_prompt("direct", ui_language)

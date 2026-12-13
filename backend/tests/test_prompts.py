"""Tests for the system prompt logic in prompts.py.

These tests only build text: no AI provider, no network, no API key.
"""

import re

import pytest

from evaluation.checks import SLOVENIAN_DUAL_WORDS
from prompts import (
    ANSWER_CHECK_NOTE,
    FINAL_ANSWER_LABELS,
    FORMATTING_RULES,
    LANGUAGE_NOTE_PREFIX,
    MODE_RULES,
    ROLE_RULES,
    SLOVENIAN_TERMS,
    add_language_note,
    add_tutor_notes,
    build_language_note,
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


# --- Socratic mode: check the student's answer before judging it ----------------------


def test_socratic_answer_is_tested_against_every_condition_first():
    rules = MODE_RULES["socratic"]
    assert "CHECK BEFORE YOU JUDGE" in rules
    assert "Test it against EVERY condition in your last question and in the original problem" in rules
    assert "calculate both the product and the sum" in rules
    assert "One true condition out of two is not enough, and a different sign is a different answer" in rules


def test_socratic_check_comes_before_the_verdict():
    rules = MODE_RULES["socratic"]
    assert 'Never start with a verdict such as "Correct." or "Pravilno."' in rules
    assert rules.index("CHECK BEFORE YOU JUDGE") < rules.index("If the student's answer is correct")


def test_socratic_wrong_answer_is_corrected_without_the_result():
    rules = MODE_RULES["socratic"]
    assert "If it is wrong, never call it correct and do not go on to the next step" in rules
    assert "exactly which condition is not true" in rules
    assert "Do not give the corrected result" in rules


def test_socratic_examples_of_corrections_are_mathematically_right():
    rules = MODE_RULES["socratic"]
    assert r"$2 \cdot 3 = 6$" in rules and "$2 + 3 = 5$, not $-5$" in rules
    assert "$10$ dobiš, če od $13$ odšteješ $3$" in rules
    good_replies = re.findall(r'Good reply: "(.*)"', rules)
    assert len(good_replies) == 2  # English and Slovenian
    assert all(reply.count("?") == 1 and reply.endswith("?") for reply in good_replies)


def test_socratic_clarification_question_is_explained_without_the_result():
    rules = MODE_RULES["socratic"]
    assert "If the student asks what something means or why a step is needed" in rules
    assert "without giving the result of the step" in rules


def test_answer_check_rules_are_not_in_direct_mode():
    assert "CHECK BEFORE YOU JUDGE" not in build_system_prompt("direct", "en")


@pytest.mark.parametrize(("text", "language"), [("3 and 4", "en"), ("3 in 4", "sl"), ("-3, -4", "sl")])
def test_answer_check_note_is_between_the_answer_and_the_language_note(text, language):
    sent = add_tutor_notes(text, "socratic", language, is_follow_up=True)
    assert sent == f"{text}\n\n{ANSWER_CHECK_NOTE}\n\n{build_language_note(language)}"
    assert ANSWER_CHECK_NOTE.startswith(f"[{LANGUAGE_NOTE_PREFIX}, not from the student")


@pytest.mark.parametrize(("mode", "is_follow_up"), [("socratic", False), ("direct", False), ("direct", True)])
def test_other_messages_get_only_the_language_note(mode, is_follow_up):
    assert add_tutor_notes("5x = 20", mode, "sl", is_follow_up=is_follow_up) == add_language_note("5x = 20", "sl")


def test_the_answer_check_note_does_not_change_the_reply_language():
    # The note is in English; the language is chosen from the student's text only.
    sent = add_tutor_notes("Prištejem 2 na obeh straneh.", "socratic", "en", is_follow_up=True)
    assert sent.endswith(build_language_note("sl"))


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


# --- Slovenian grammatical person: "mi" in Direct, "ti" in Socratic ----------------

DIRECT_PERSON_RULE = "When replying in Slovenian, write the whole solution in the first-person plural"
SOCRATIC_PERSON_RULE = 'When replying in Slovenian, address the student in the second-person singular ("ti")'

# Slovenian verb forms that would show the other mode's grammatical person.
FIRST_PERSON_PLURAL = (
    "poiščemo", "prištejemo", "odštejemo", "delimo", "upoštevamo", "naredimo", "dobimo", "moramo", "osamimo",
)
SECOND_PERSON_SINGULAR = ("dobiš", "moraš", "osamiš", "prišteješ")


def prompt_words(mode, ui_language):
    return set(re.findall(r"[^\W\d_]+", build_system_prompt(mode, ui_language).lower()))


def test_slovenian_direct_uses_first_person_plural():
    rules = MODE_RULES["direct"]
    assert DIRECT_PERSON_RULE in rules
    assert "from the opening sentence to the check" in rules
    for example in ('"Poiščemo vrednost neznanke $x$."', '"Naredimo preizkus."'):
        assert example in rules


def test_slovenian_socratic_uses_second_person_singular():
    rules = MODE_RULES["socratic"]
    assert SOCRATIC_PERSON_RULE in rules
    assert "in every question and hint" in rules
    assert '"Kaj dobiš, če obema stranema enačbe prišteješ $3$?"' in rules
    assert '"Katero operacijo moraš uporabiti na obeh straneh enačbe, da osamiš neznanko $x$?"' in rules


@pytest.mark.parametrize("ui_language", ["en", "sl"])
def test_socratic_person_rule_only_in_socratic_prompts(ui_language):
    assert SOCRATIC_PERSON_RULE in build_system_prompt("socratic", ui_language)
    assert SOCRATIC_PERSON_RULE not in build_system_prompt("direct", ui_language)


@pytest.mark.parametrize("ui_language", ["en", "sl"])
def test_direct_person_rule_only_in_direct_prompts(ui_language):
    assert DIRECT_PERSON_RULE in build_system_prompt("direct", ui_language)
    assert DIRECT_PERSON_RULE not in build_system_prompt("socratic", ui_language)


@pytest.mark.parametrize("ui_language", ["en", "sl"])
def test_socratic_prompt_has_no_first_person_plural_examples(ui_language):
    assert not prompt_words("socratic", ui_language) & set(FIRST_PERSON_PLURAL)


@pytest.mark.parametrize("ui_language", ["en", "sl"])
def test_direct_prompt_has_no_second_person_examples(ui_language):
    assert not prompt_words("direct", ui_language) & set(SECOND_PERSON_SINGULAR)


@pytest.mark.parametrize(("mode", "ui_language"), ALL_COMBINATIONS)
def test_no_prompt_contains_a_dual_verb_or_pronoun(mode, ui_language):
    # The prompt describes the dual without listing wrong forms, so it cannot suggest them.
    assert not prompt_words(mode, ui_language) & SLOVENIAN_DUAL_WORDS


@pytest.mark.parametrize("ui_language", ["en", "sl"])
def test_slovenian_dual_is_forbidden_without_listing_wrong_forms(ui_language):
    rules = build_language_rules(ui_language)
    assert "Never use the first-person or second-person dual" in rules
    assert "The MODE rules say which grammatical person to use" in rules


def test_operations_on_both_sides_are_described_precisely():
    assert 'say "both sides" (for example "Add $9$ to both sides"), never only one side' in ROLE_RULES


@pytest.mark.parametrize("ui_language", ["en", "sl"])
def test_slovenian_operations_on_both_sides_shared_rule_and_direct_examples(ui_language):
    # Shared rule: neutral noun phrases, so it fits both modes.
    rules = build_language_rules(ui_language)
    assert 'precisely, with "obema stranema enačbe", "od obeh strani enačbe" or "obe strani enačbe"' in rules
    assert "When an operation is applied to both sides, always say so; never name only one side." in rules
    # Direct: the same operations as full first-person plural sentences.
    for example in (
        '"Obema stranema enačbe prištejemo $9$."',
        '"Od obeh strani enačbe odštejemo $2$."',
        '"Obe strani enačbe delimo s $3$."',
    ):
        assert example in MODE_RULES["direct"]


def test_dual_rule_still_allows_the_dual_of_both_sides():
    # "obema stranema" is grammatically dual but correct: the ban is only for "we two" / "you two" forms.
    assert '"obe strani" and "obema stranema", are correct and required' in build_language_rules("sl")


def test_slovenian_oba_obe_agrees_with_the_noun():
    assert '"oba predznaka" (masculine), "obe strani", "obe rešitvi" (feminine)' in build_language_rules("sl")
    assert '"Upoštevamo oba predznaka, pozitivnega in negativnega."' in MODE_RULES["direct"]


@pytest.mark.parametrize(("mode", "ui_language"), ALL_COMBINATIONS)
def test_no_written_out_wrong_slovenian_forms_in_any_prompt(mode, ui_language):
    prompt = build_system_prompt(mode, ui_language)
    for wrong in ("obe predznaki", "Na desno stran", "not \"Katero operacijo moramo"):
        assert wrong not in prompt


def test_display_math_is_never_inside_a_sentence():
    assert "Use $$ $$ only for an equation on its own line. Inside a sentence, always use $ $" in FORMATTING_RULES
    assert 'write "We are given $x^2 - 7x + 12 = 0$, and we look for $x$."' in FORMATTING_RULES
    assert 'not "We are given $$x^2 - 7x + 12 = 0$$, and we look for $x$."' in FORMATTING_RULES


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
    assert 'such as "2x + 3 = 7"), reply in English (the current interface language).' in rules
    assert "any other language, reply in English." in rules


def test_slovenian_ui_falls_back_to_slovenian_when_ambiguous():
    rules = build_language_rules("sl")
    assert 'such as "2x + 3 = 7"), reply in Slovenian (the current interface language).' in rules
    assert "any other language, reply in Slovenian." in rules


# --- Language toggle within a conversation ------------------------------------


@pytest.mark.parametrize("ui_language", ["en", "sl"])
def test_reply_language_is_chosen_again_for_every_reply(ui_language):
    assert "Choose the reply language again for EVERY reply" in build_language_rules(ui_language)


@pytest.mark.parametrize("ui_language", ["en", "sl"])
def test_earlier_messages_and_replies_do_not_decide_the_language(ui_language):
    rules = build_language_rules(ui_language)
    assert "earlier student messages and of your own earlier replies must NOT decide" in rules
    assert "even if the conversation so far was in the other language" in rules


@pytest.mark.parametrize(("ui_language", "name"), [("en", "English"), ("sl", "Slovenian")])
def test_interface_language_can_change_and_is_the_current_fallback(ui_language, name):
    rules = build_language_rules(ui_language)
    assert "can switch the interface language at any time during the conversation" in rules
    assert f"{name} is the current choice: for an unclear latest message it wins over the language used earlier" in rules


@pytest.mark.parametrize("ui_language", ["en", "sl"])
def test_system_prompt_explains_the_internal_language_note(ui_language):
    rules = build_language_rules(ui_language)
    assert "latest message ends with a note from the tutoring app that names the reply language" in rules
    assert "never mention, quote or answer it" in rules


# --- Internal language note ------------------------------------------------------


def test_language_note_exact_wording():
    assert build_language_note("en") == (
        "[Note from the tutoring app, not from the student: write this whole reply in English.]"
    )
    assert build_language_note("sl") == (
        "[Note from the tutoring app, not from the student: write this whole reply in Slovenian.]"
    )
    assert build_language_note("sl").startswith(f"[{LANGUAGE_NOTE_PREFIX}")


def test_note_is_added_after_the_unchanged_student_text():
    text = "Reši $2x + 3 = 7$ čšž"
    assert add_language_note(text, "sl") == f"{text}\n\n{build_language_note('sl')}"


@pytest.mark.parametrize(
    ("student_text", "ui_language", "reply_language"),
    [
        ("5x = 20", "en", "en"),
        ("5x = 20", "sl", "sl"),
        ("I add 2 to both sides and get 3x = 12.", "sl", "en"),
        ("Prištejem 2 na obeh straneh.", "en", "sl"),
    ],
)
def test_note_names_message_language_or_interface_fallback(student_text, ui_language, reply_language):
    assert add_language_note(student_text, ui_language).endswith(build_language_note(reply_language))


@pytest.mark.parametrize("language", ["", "de", "SL", None])
def test_note_rejects_unsupported_languages(language):
    with pytest.raises(ValueError):
        add_language_note("5x = 20", language)
    with pytest.raises(ValueError):
        build_language_note(language)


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

"""Tests for the evaluation framework (problems, checks, runner). No real AI calls."""

import json
import re

import pytest

from conftest import FakeProvider
from evaluation import checks, run_evaluation
from evaluation.checks import run_checks
from prompts import add_language_note, build_language_note
from providers import AIUnavailableError

PROBLEMS = run_evaluation.load_problems()

# Real gemini-3.5-flash-lite replies from the Day 2 live test (old prompt).
DAY2_DIRECT_EN = """We need to find the value of $x$ that makes the equation $2x + 3 = 7$ true.

1. Subtract $3$ from both sides of the equation to isolate the term with $x$.
   $$2x = 4$$

2. Divide both sides by $2$ to find the value of $x$.
   $$x = 2$$

Final answer: **x = 2**"""

DAY2_SOCRATIC_SL = """To je odlično vprašanje! Kvadratne enačbe so zelo pomembne v srednji šoli.

Za začetek poglejmo, kaj imamo dano. Enačba, ki jo moramo rešiti, je:
$$x^2 - 5x + 6 = 0$$

Ali mi lahko poveš, kateri način reševanja kvadratnih enačb najraje uporabljaš?"""

DAY2_SOCRATIC_EN_SECOND_TURN = """That is completely correct! Adding $5$ to both sides gives us $3x = 15$.

Now that we have $3x = 15$, what is our next step to get $x$ completely by itself?"""

# Real gemini-3.5-flash-lite reply from the Day 3 smoke run (question: "Reši enačbo 2x = 7").
# Step 1 only repeats the equation, and the wording uses dual forms (morava, osamiva ...).
DAY3_DIRECT_SL_RESTATED_DUAL = """Poiskati morava vrednost neznanke $x$ v linearni enačbi.

1. Enačba se glasi $$2x = 7$$
2. Z deljenjem obeh strani enačbe s koeficientom $2$ osamiva neznanko $x$, kar da $$x = \\frac{7}{2}$$
3. Narediva preizkus tako, da vrednost $x = \\frac{7}{2}$ vstaviva v začetno enačbo: $$2 \\cdot \\left(\\frac{7}{2}\\right) = 7$$
4. Izračunava levo stran, kar da $7 = 7$, torej je rešitev pravilna.

**Končni odgovor:** $x = \\frac{7}{2}$"""

# Real line from the Day 3 smoke run: switches from $...$ to \\( \\) in the middle.
DAY3_MIXED_DELIMITERS = (
    "4. Naredi preizkus za obe rešitvi tako, da ju vstaviš v začetno enačbo: za $x = 3$ velja "
    "$3^2 - 9 = 9 - 9 = 0$, in za $x = -3$ velja \\((-3)^2 - 9 = 9 - 9 = 0\\)."
)

GOOD_DIRECT_SL = """Iščemo vrednost neznanke $x$.

1. Obe strani enačbe delimo z $0{,}5$: $$x = 1{,}75 : 0{,}5 = 3{,}5$$
2. Naredimo preizkus: $0{,}5 \\cdot 3{,}5 = 1{,}75$.

**Končni odgovor:** $x = 3{,}5$"""


def problem(problem_id):
    return next(p for p in PROBLEMS if p["id"] == problem_id)


# --- The problem set ------------------------------------------------------------


def test_there_are_22_problems_with_unique_ids():
    ids = [p["id"] for p in PROBLEMS]
    assert len(ids) == 22
    assert len(set(ids)) == 22


@pytest.mark.parametrize("p", PROBLEMS, ids=lambda p: p["id"])
def test_every_problem_is_a_valid_api_request(p):
    assert p["mode"] in ("direct", "socratic")
    assert p["ui_language"] in ("en", "sl")
    assert p["expected_language"] in ("en", "sl")
    assert p["messages"][-1]["role"] == "user"
    assert all(m["role"] in ("user", "assistant") and m["content"] for m in p["messages"])
    for pattern in p.get("answer_patterns", []):
        re.compile(pattern)
    known_checks = {
        "one_question", "answer_not_revealed", "final_answer_label", "final_answer_latex",
        "expected_answer", "no_restated_problem", "sl_no_dual",
    }
    assert set(p.get("skip_checks", [])) <= known_checks


def test_problem_set_covers_both_modes_and_languages():
    combinations = {(p["mode"], p["expected_language"]) for p in PROBLEMS}
    assert combinations == {("direct", "en"), ("direct", "sl"), ("socratic", "en"), ("socratic", "sl")}


def test_problem_set_covers_language_fallback_and_priority():
    assert any(p["ui_language"] != p["expected_language"] for p in PROBLEMS)  # message language wins
    formula_only = [p for p in PROBLEMS if "formula-only" in p["id"]]
    assert {p["ui_language"] for p in formula_only} == {"en", "sl"}


def _history_language(p):
    """Language of the earlier turns (all messages except the latest one)."""
    return checks.detect_language(" ".join(m["content"] for m in p["messages"][:-1]))


def test_toggle_case_formula_after_english_history_falls_back_to_new_ui_language():
    p = problem("sl-socratic-toggle-formula-after-en-history")
    assert len([m for m in p["messages"] if m["role"] == "assistant"]) >= 2  # an existing conversation
    assert _history_language(p) == "en"  # the conversation so far is English
    assert p["ui_language"] == "sl"  # ... then the interface is switched to SL
    assert checks.detect_language(p["messages"][-1]["content"]) == "unknown"  # formula only
    assert p["expected_language"] == "sl"  # the new interface language is the fallback


def test_toggle_case_clear_message_language_wins_over_history_and_ui():
    p = problem("en-socratic-toggle-en-message-after-sl-history")
    assert len([m for m in p["messages"] if m["role"] == "assistant"]) >= 2
    assert _history_language(p) == "sl"  # the conversation so far is Slovenian
    assert p["ui_language"] == "sl"  # and so is the interface
    assert checks.detect_language(p["messages"][-1]["content"]) == "en"  # latest message is English
    assert p["expected_language"] == "en"  # the latest message wins


def test_smoke_subset_has_6_to_8_representative_problems():
    smoke = [p for p in PROBLEMS if p.get("smoke")]
    assert 6 <= len(smoke) <= 8
    assert {p["mode"] for p in smoke} == {"direct", "socratic"}
    assert {p["expected_language"] for p in smoke} == {"en", "sl"}


# --- Helpers ----------------------------------------------------------------------


def test_normalize_removes_spacing_braces_dollars_and_bold():
    assert checks.normalize(r"**Final answer:** $x_{1} = 2,\ x_2 = 3$") == "finalanswer:x_1=2,x_2=3"
    assert checks.normalize("$x = 3{,}5$") == "x=3,5"


@pytest.mark.parametrize(
    ("text", "language"),
    [(DAY2_DIRECT_EN, "en"), (DAY2_SOCRATIC_SL, "sl"), (GOOD_DIRECT_SL, "sl"), ("$x = 2$", "unknown")],
)
def test_detect_language(text, language):
    assert checks.detect_language(text) == language


# --- Checks catch the problems found in the Day 2 live test ---------------------


def test_day2_direct_reply_fails_final_answer_latex():
    result = checks.check_final_answer_latex(DAY2_DIRECT_EN)
    assert not result.passed


def test_day2_direct_reply_passes_label_and_expected_answer():
    assert checks.check_final_answer_label(DAY2_DIRECT_EN, "en").passed
    assert checks.check_expected_answer(DAY2_DIRECT_EN, ["x=2(?![0-9])"]).passed


def test_day2_socratic_sl_reply_fails_no_praise():
    result = checks.check_no_praise(DAY2_SOCRATIC_SL)
    assert not result.passed
    assert "odlično vprašanje" in result.detail


def test_day2_socratic_second_turn_passes_question_and_secrecy_checks():
    assert checks.check_one_question(DAY2_SOCRATIC_EN_SECOND_TURN).passed
    assert checks.check_answer_not_revealed(DAY2_SOCRATIC_EN_SECOND_TURN, ["x=5(?![0-9])"]).passed


# --- Individual checks ----------------------------------------------------------------


def test_good_slovenian_direct_reply_passes_all_checks():
    results = run_checks(problem("sl-direct-decimal-comma"), GOOD_DIRECT_SL)
    assert all(r.passed for r in results), [r for r in results if not r.passed]


def test_slovenian_decimal_point_is_detected():
    assert not checks.check_slovenian_decimal_comma("Rešitev je $x = 3.5$").passed
    assert checks.check_slovenian_decimal_comma("Rešitev je $x = 3{,}5$").passed
    assert checks.check_slovenian_decimal_comma("1. korak: delimo z $2$").passed


@pytest.mark.parametrize(
    ("reply", "passed"),
    [
        ("Which two numbers have a product of $12$?", True),
        ("Correct. What do you do next?**", True),
        ("What is $a$? And what is $b$?", False),
        ("What is the first step? Let me know.", False),
        ("Divide both sides by 2.", False),
    ],
)
def test_one_question_check(reply, passed):
    assert checks.check_one_question(reply).passed is passed


def test_answer_revealed_is_detected():
    assert not checks.check_answer_not_revealed("So $x = 4$.", ["x=4(?![0-9])"]).passed
    assert checks.check_answer_not_revealed("So $x = 40$ is not it.", ["x=4(?![0-9])"]).passed


def test_forbidden_latex_delimiters_are_detected():
    assert not checks.check_latex_delimiters(r"We get \(x = 2\)").passed
    assert checks.check_latex_delimiters("We get $x = 2$").passed


def test_day3_mixed_delimiters_are_detected():
    result = checks.check_latex_delimiters(DAY3_MIXED_DELIMITERS)
    assert not result.passed
    assert "\\(" in result.detail


# --- Day 3 round 2: step 1 must not only repeat the problem ----------------------------


def test_day3_restated_first_step_is_detected():
    result = checks.check_no_restated_problem(DAY3_DIRECT_SL_RESTATED_DUAL, "Reši enačbo 2x = 7")
    assert not result.passed
    assert "se glasi" in result.detail


def test_first_step_with_only_the_original_equation_is_detected():
    # No restatement phrase, but the only equation in step 1 is the student's own.
    reply = "We solve for $x$.\n\n1. We start from $2x + 3 = 7$.\n2. Subtract $3$: $2x = 4$."
    result = checks.check_no_restated_problem(reply, "Solve 2x + 3 = 7")
    assert not result.passed
    assert "2x+3=7" in result.detail


@pytest.mark.parametrize(
    "reply",
    [
        GOOD_DIRECT_SL,
        "1. Subtract $3$ from both sides: $2x + 3 - 3 = 7 - 3$, so $2x = 4$.\n2. Divide by $2$.",
        "Please give the full equation.",  # no numbered steps: nothing to check
    ],
)
def test_first_step_that_does_something_passes(reply):
    assert checks.check_no_restated_problem(reply, "Solve 2x + 3 = 7 / Reši enačbo 0,5x = 1,75").passed


def test_first_step_ends_at_step_two():
    assert checks.first_step("Intro.\n\n1. Delimo z $2$.\n2. Preizkus.") == "Delimo z $2$.\n"


# --- Day 3 round 2: no Slovenian dual forms -------------------------------------------------


def test_day3_slovenian_dual_forms_are_detected():
    result = checks.check_slovenian_no_dual(DAY3_DIRECT_SL_RESTATED_DUAL)
    assert not result.passed
    for word in ("morava", "osamiva", "narediva", "vstaviva", "izračunava"):
        assert word in result.detail


@pytest.mark.parametrize(
    "reply",
    [
        GOOD_DIRECT_SL,  # first-person plural: delimo, naredimo
        "Kaj dobiš, če obe strani deliš z $2$?",  # Socratic "ti"
        "To je prava rešitev, glava pa ...",  # words ending in -va that are not dual
        "1. Obema stranema enačbe prištejemo $9$: $x^2 = 9$",  # noun dual "both sides" is correct
    ],
)
def test_natural_slovenian_passes_dual_check(reply):
    assert checks.check_slovenian_no_dual(reply).passed


def test_dual_check_runs_for_slovenian_only_and_restated_check_for_direct_only():
    sl_direct = {r.name for r in run_checks(problem("sl-direct-decimal-comma"), GOOD_DIRECT_SL)}
    en_direct = {r.name for r in run_checks(problem("en-direct-linear"), DAY2_DIRECT_EN)}
    sl_socratic = {r.name for r in run_checks(problem("sl-socratic-second-turn-wrong"), "Kaj dobiš?")}
    assert {"sl_no_dual", "no_restated_problem"} <= sl_direct
    assert "no_restated_problem" in en_direct and "sl_no_dual" not in en_direct
    assert "sl_no_dual" in sl_socratic and "no_restated_problem" not in sl_socratic


def test_day3_smoke_reply_fails_the_new_checks_in_run_checks():
    old_problem = {**problem("sl-direct-decimal-comma"), "messages": [{"role": "user", "content": "Reši enačbo 2x = 7"}]}
    failed = {r.name for r in run_checks(old_problem, DAY3_DIRECT_SL_RESTATED_DUAL) if not r.passed}
    assert {"no_restated_problem", "sl_no_dual"} <= failed


# --- Day 3 round 2: the decimal-comma problem really needs a decimal answer ---------------


def test_decimal_comma_problem_has_a_decimal_question_and_answer():
    p = problem("sl-direct-decimal-comma")
    assert p["messages"][-1]["content"] == "Reši enačbo 0,5x = 1,75"
    assert checks.check_expected_answer("**Končni odgovor:** $x = 3{,}5$", p["answer_patterns"]).passed
    assert not checks.check_expected_answer("**Končni odgovor:** $x = 3.5$", p["answer_patterns"]).passed
    assert not checks.check_expected_answer(r"**Končni odgovor:** $x = \frac{7}{2}$", p["answer_patterns"]).passed
    assert not checks.check_expected_answer("**Končni odgovor:** $x = 3{,}55$", p["answer_patterns"]).passed


def test_repeated_internal_note_is_detected():
    leaked = "Pravilno. [Note from the tutoring app, not from the student: write this whole reply in Slovenian.]"
    assert not checks.check_no_note_echo(leaked).passed
    assert not checks.check_no_note_echo("As the note from the tutoring app says, ...").passed
    assert checks.check_no_note_echo(GOOD_DIRECT_SL).passed


def test_note_echo_check_runs_for_every_problem():
    for problem_id in ("en-direct-linear", "sl-socratic-second-turn-correct"):
        assert "no_note_echo" in {r.name for r in run_checks(problem(problem_id), "Kaj dobiš?")}


def test_skip_checks_removes_checks_that_do_not_apply():
    names = {r.name for r in run_checks(problem("en-direct-incomplete"), "Please give the full equation.")}
    assert "final_answer_label" not in names
    assert "expected_answer" not in names
    assert "language" in names


def test_socratic_problem_gets_socratic_checks_only():
    names = {r.name for r in run_checks(problem("en-socratic-linear-first"), "What first?")}
    assert {"one_question", "answer_not_revealed"} <= names
    assert "final_answer_label" not in names


# --- Runner (with a fake provider, no API calls) -------------------------------------


def test_run_problem_sends_prompt_and_conversation_and_checks_reply():
    fake = FakeProvider(reply=GOOD_DIRECT_SL)
    p = problem("sl-direct-decimal-comma")
    result = run_evaluation.run_problem(fake, p)
    ((system_prompt, messages),) = fake.calls
    assert "MODE: DIRECT SOLUTION" in system_prompt
    # Same as the app: the latest message carries the internal language note.
    assert messages[-1].content == add_language_note(p["messages"][-1]["content"], p["ui_language"])
    assert [m.content for m in messages[:-1]] == [m["content"] for m in p["messages"][:-1]]
    assert result.error_code is None
    assert result.passed == len(result.checks)


@pytest.mark.parametrize(
    ("problem_id", "reply_language"),
    [
        ("sl-socratic-toggle-formula-after-en-history", "sl"),  # regression case 1
        ("en-socratic-toggle-en-message-after-sl-history", "en"),  # regression case 2
    ],
)
def test_runner_sends_the_language_note_for_the_toggle_regression_cases(problem_id, reply_language):
    fake = FakeProvider(reply="Kaj dobiš?")
    p = problem(problem_id)
    run_evaluation.run_problem(fake, p)
    ((_, messages),) = fake.calls
    assert messages[-1].content.endswith(build_language_note(reply_language))
    assert [m.role for m in messages] == [m["role"] for m in p["messages"]]


@pytest.mark.parametrize("p", PROBLEMS, ids=lambda p: p["id"])
def test_every_problem_gets_a_note_in_its_expected_language(p):
    # The expected reply language of every problem matches what the app tells the model.
    last = p["messages"][-1]["content"]
    assert add_language_note(last, p["ui_language"]).endswith(build_language_note(p["expected_language"]))


def test_run_problem_records_ai_errors_instead_of_raising():
    fake = FakeProvider(error=AIUnavailableError("503 high demand"))
    result = run_evaluation.run_problem(fake, problem("en-direct-linear"))
    assert result.error_code == "ai_unavailable"
    assert result.reply is None


def test_select_problems():
    assert len(run_evaluation.select_problems(PROBLEMS, None, smoke=True, run_all=False)) == sum(
        bool(p.get("smoke")) for p in PROBLEMS
    )
    assert len(run_evaluation.select_problems(PROBLEMS, None, smoke=False, run_all=True)) == 22
    chosen = run_evaluation.select_problems(PROBLEMS, ["en-direct-linear"], smoke=False, run_all=False)
    assert [p["id"] for p in chosen] == ["en-direct-linear"]


def test_select_problems_requires_an_explicit_choice():
    with pytest.raises(SystemExit):
        run_evaluation.select_problems(PROBLEMS, None, smoke=False, run_all=False)
    with pytest.raises(SystemExit):
        run_evaluation.select_problems(PROBLEMS, ["does-not-exist"], smoke=False, run_all=False)


def test_report_contains_summary_replies_and_errors(tmp_path):
    ok = run_evaluation.run_problem(FakeProvider(reply=GOOD_DIRECT_SL), problem("sl-direct-decimal-comma"))
    failed = run_evaluation.run_problem(FakeProvider(error=AIUnavailableError("x")), problem("en-direct-linear"))
    path = tmp_path / "report.md"
    run_evaluation.write_report([ok, failed], "fake-model", path)
    text = path.read_text(encoding="utf-8")
    assert "# Evaluation report – fake-model" in text
    assert "`sl-direct-decimal-comma`" in text
    assert "ERROR `ai_unavailable`" in text
    assert "Končni odgovor" in text
    assert "Manual review" in text



def test_cut_off_reply_is_flagged_in_the_result_and_report(tmp_path):
    cut = run_evaluation.run_problem(
        FakeProvider(reply=GOOD_DIRECT_SL, incomplete=True), problem("sl-direct-decimal-comma")
    )
    complete = run_evaluation.run_problem(FakeProvider(reply=GOOD_DIRECT_SL), problem("sl-direct-decimal-comma"))
    assert cut.incomplete is True
    assert complete.incomplete is False
    path = tmp_path / "report.md"
    run_evaluation.write_report([cut], "fake-model", path)
    assert "(cut off)" in path.read_text(encoding="utf-8")

def test_list_option_makes_no_api_calls(capsys, monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("--list must not create a provider")

    monkeypatch.setattr(run_evaluation, "get_provider", fail)
    assert run_evaluation.main(["--list"]) == 0
    assert "en-direct-linear" in capsys.readouterr().out


def test_problems_file_is_valid_json_with_description():
    data = json.loads(run_evaluation.PROBLEMS_FILE.read_text(encoding="utf-8"))
    assert "description" in data

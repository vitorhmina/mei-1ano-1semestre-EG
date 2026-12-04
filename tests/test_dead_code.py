"""Dead code analysis (liftplan/analysis/dead_code.py)."""
from pathlib import Path

import pytest

from liftplan import check, parser
from liftplan.analysis.dead_code import dead_code

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def program(sessions, decls=""):
    """A program with one routine; `sessions` maps a day to a session body.
    The first session's body starts on line 5, one statement per line."""
    days = "".join(f'{day} {{ session "S" {{\n{body}\n}} }}\n' for day, body in sessions.items())
    src = (f'program P {{ exercise Squat {{ category: "legs" }}\n{decls}\n'
           f'routine R {{ week 1 {{\n{days}}} }} }}')
    assert check(src)[0] == []
    return src


def dead(src):
    return dead_code(parser.parse(src))


@pytest.mark.parametrize("name", ["gym_split.lp", "home_workout.lp", "leg_day.lp", "all_features.lp"])
def test_the_examples_have_no_dead_code(name):
    assert dead((EXAMPLES / name).read_text(encoding="utf-8")) == []


def test_a_condition_that_can_never_be_true():
    src = program({"monday": "if (fatigue > 10) {\ndo Squat sets 1 reps 1;\n}"})
    assert dead(src) == ["line 5: warning: the condition is always false, so this if never runs"]


def test_a_condition_that_depends_on_the_athlete_is_fine():
    src = program({"monday": "if (fatigue > 7) {\ndo Squat sets 1 reps 1;\n}"})
    assert dead(src) == []


def test_a_constant_condition_leaves_one_branch_dead():
    src = program({"monday": "if (k > 2) {\nrest 1;\n} else {\nrest 2;\n}"},
                  "const k : int = 3;")
    assert dead(src) == ["line 5: warning: the condition is always true, so the else part never runs"]
    src = program({"monday": "if (k > 5) {\nrest 1;\n} else {\nrest 2;\n}"},
                  "const k : int = 3;")
    assert dead(src) == ["line 5: warning: the condition is always false, so only the else part runs"]


def test_always_true_without_else_is_not_dead_code():
    src = program({"monday": "if (k > 2) {\nrest 1;\n}"}, "const k : int = 3;")
    assert dead(src) == []


def test_a_condition_true_only_in_some_rounds_is_fine():
    src = program({"monday": "repeat 2 times {\nif (heavy) {\nrest 1;\n}\nheavy = true;\n}"},
                  "var heavy : bool = false;")
    assert dead(src) == []


def test_a_condition_checked_before_the_variable_changes_is_reported():
    # Monday's if runs before heavy is ever set, so it can't be true there
    src = program({"monday": "if (heavy) {\nrest 1;\n}\nheavy = true;",
                   "friday": "if (heavy) {\nrest 1;\n}"},
                  "var heavy : bool = false;")
    assert dead(src) == ["line 5: warning: the condition is always false, so this if never runs"]


def test_loops_that_run_zero_times():
    src = program({"monday": "repeat 0 times {\ndo Squat sets 1 reps 1;\n}"})
    assert dead(src) == ["line 5: warning: this repeat runs 0 times, so its body never runs"]
    src = program({"monday": "circuit rounds n - 2 {\nrest 1;\n}"}, "const n : int = 2;")
    assert dead(src) == ["line 5: warning: this circuit runs 0 times, so its body never runs"]


def test_dead_code_inside_dead_code_is_reported_once():
    src = program({"monday": "repeat 0 times {\nif (fatigue > 10) {\nrest 1;\n}\n}"})
    assert dead(src) == ["line 5: warning: this repeat runs 0 times, so its body never runs"]


def test_the_dead_code_example():
    # the same output as in the report (section 7.2)
    assert dead((EXAMPLES / "dead_code.lp").read_text(encoding="utf-8")) == [
        "line 8: warning: the condition is always false, so this if never runs",
        "line 11: warning: the condition is always false, so only the else part runs",
        "line 16: warning: this repeat runs 0 times, so its body never runs",
    ]

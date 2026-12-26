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


# ---- removing it (remove_dead_code) ------------------------------------------------
# The key property: the program that's left is valid, has no dead code, and has
# the same volume ranges, because only code that never runs was taken out.

from liftplan import volume_ranges
from liftplan.analysis.dead_code import remove_dead_code


def removed(src):
    text, count, left = remove_dead_code(src)
    assert check(text)[0] == []
    assert volume_ranges(text) == volume_ranges(src)
    return text, count, left


def body(text):
    """The lines of the first session, without their indentation (`program`
    puts the session's `} }` and then `} } }` on the last two lines)."""
    lines = [line.strip() for line in text.splitlines()]
    start = next(i for i, line in enumerate(lines) if line.startswith("monday"))
    return lines[start + 1:-2]


def test_the_dead_code_example_loses_its_dead_code():
    text, count, left = removed((EXAMPLES / "dead_code.lp").read_text(encoding="utf-8"))
    assert (count, left, dead(text)) == (3, [], [])
    assert "                    do Squat sets 5 reps 5 load 100 kg;" in text.splitlines()


@pytest.mark.parametrize("name", ["gym_split.lp", "home_workout.lp", "leg_day.lp", "all_features.lp"])
def test_a_program_without_dead_code_is_left_as_it_is(name):
    src = (EXAMPLES / name).read_text(encoding="utf-8")
    assert removed(src) == (src, 0, [])


def test_the_branch_that_runs_keeps_its_comments():
    src = program({"monday": "if (fatigue > 10) {\nrest 1;\n} else {   // the usual\nrest 2; // short\n}"})
    text, count, _ = removed(src)
    assert count == 1 and body(text) == ["// the usual", "rest 2; // short"]


def test_dead_code_inside_the_branch_that_runs_goes_too():
    src = program({"monday": "if (fatigue > 10) {\nrest 1;\n} else {\nrepeat 0 times {\nrest 3;\n}\nrest 2;\n}"})
    text, count, _ = removed(src)
    assert count == 2 and body(text) == ["rest 2;"]


def test_a_one_line_block():
    src = program({"monday": "if (k > 2) { rest 1; } else { rest 2; }"}, "const k : int = 3;")
    text, _, _ = removed(src)
    assert body(text) == ["rest 1;"]


def test_a_branch_that_declares_a_variable_is_left_in_place():
    src = program({"monday": "if (fatigue > 10) {\nrest 1;\n} else {\nvar w : float = 1.0;\ndo Squat sets 1 reps 1 load w kg;\n}"})
    text, count, left = removed(src)
    assert (text, count) == (src, 0)
    assert left == ["line 5: warning: the condition is always false, so only the else part runs (left in place)"]


def test_code_that_shares_a_line_is_left_in_place():
    src = program({"monday": "rest 1; repeat 0 times { rest 2; }"})
    text, count, left = removed(src)
    assert (text, count, len(left)) == (src, 0, 1)


def test_windows_line_ends():
    src = (EXAMPLES / "dead_code.lp").read_text(encoding="utf-8").replace("\n", "\r\n")
    text, count, _ = removed(src)
    assert count == 3 and dead(text) == []


def test_the_command(tmp_path, capsys):
    from liftplan.cli import main
    out = tmp_path / "clean.lp"
    assert main(["remove-dead-code", str(EXAMPLES / "dead_code.lp"), "-o", str(out)]) == 0
    assert "3 pieces of dead code removed" in capsys.readouterr().out
    assert dead(out.read_text(encoding="utf-8")) == []

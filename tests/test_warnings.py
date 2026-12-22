"""The two coach warnings: values nobody reads (analysis/unused_values.py) and
weekly volume rises over 10% (volume_rises in analysis/volume_range.py), plus
the column the command line now prints next to each semantic error."""
from pathlib import Path

import pytest

from liftplan import check, parser, volume_ranges
from liftplan.analysis.unused_values import unused_values
from liftplan.analysis.volume_range import volume_rises
from liftplan.cli import main
from liftplan.editor import analyze

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def program(body, decls="", week2=None):
    """One routine; the body of week 1's session starts on line 5."""
    weeks = f'week 1 {{ monday {{ session "S" {{\n{body}\n}} }} }}\n'
    if week2 is not None:
        weeks += f'week 2 {{ monday {{ session "S" {{\n{week2}\n}} }} }}\n'
    src = (f'program P {{ exercise Squat {{ category: "legs" }}\n{decls}\n'
           f'routine R {{\n{weeks}}} }}')
    assert check(src)[0] == []
    return src


def unused(src):
    return unused_values(parser.parse(src))


def rises(src):
    return [(r.week, round(r.rise, 2)) for r in volume_rises(volume_ranges(src))]


# ---- unused values -----------------------------------------------------------

@pytest.mark.parametrize("name", ["home_workout.lp", "leg_day.lp", "all_features.lp",
                                  "editor_demo.lp", "dead_code.lp"])
def test_the_examples_use_every_value(name):
    assert unused((EXAMPLES / name).read_text(encoding="utf-8")) == []


def test_the_last_progression_of_gym_split_is_never_used():
    # week 2 raises the bench weight for a week 3 that doesn't exist
    found = unused((EXAMPLES / "gym_split.lp").read_text(encoding="utf-8"))
    assert found == ["line 64: warning: this value of 'bench_weight' is never used "
                     "(nothing reads it before it changes again or the plan ends)"]


def test_a_variable_never_read():
    src = program("do Squat sets 1 reps 1;", "var w : float = 60.0;")
    assert unused(src) == ["line 2: warning: variable 'w' is never used"]


def test_a_value_replaced_before_it_is_read():
    src = program("w = 70.0;\nw = 80.0;\ndo Squat sets 1 reps 1 load w kg;",
                  "var w : float = 60.0;")
    assert [line.split(":")[0] for line in unused(src)] == ["line 2", "line 5"]


def test_a_value_read_on_one_path_only_is_used():
    src = program("w = 70.0;\nif (fatigue > 5) {\ndo Squat sets 1 reps 1 load w kg;\n}",
                  "var w : float = 60.0;")
    assert unused(src) == ["line 2: warning: this value of 'w' is never used "
                           "(nothing reads it before it changes again or the plan ends)"]


def test_a_change_read_in_the_next_round_of_a_loop_is_used():
    src = program("repeat 3 times {\ndo Squat sets 1 reps 1 load w kg;\nw = w + 5.0;\n}",
                  "var w : float = 60.0;")
    # the change in the last round isn't read either, but the same statement is
    # read in the rounds before, and the graph has one node per statement
    assert unused(src) == []


def test_a_constant_read_by_an_exercise_is_used():
    src = ('program P { const c : string = "legs"; exercise Squat { category: c }\n'
           'routine R { week 1 { monday { session "S" { do Squat sets 1 reps 1; } } } } }')
    assert check(src)[0] == []
    assert unused(src) == []


# ---- weekly volume rises -------------------------------------------------------

def test_a_rise_over_ten_percent_is_reported():
    src = program("do Squat sets 1 reps 10 load 100 kg;", week2="do Squat sets 1 reps 10 load 111 kg;")
    assert rises(src) == [(2, 0.11)]


def test_a_rise_of_exactly_ten_percent_is_fine():
    src = program("do Squat sets 1 reps 10 load 100 kg;", week2="do Squat sets 1 reps 10 load 110 kg;")
    assert rises(src) == []


def test_a_drop_is_fine():
    src = program("do Squat sets 1 reps 10 load 100 kg;", week2="do Squat sets 1 reps 10 load 50 kg;")
    assert rises(src) == []


def test_ranges_compare_min_with_min_and_max_with_max():
    # week 1: [1000, 1000]; week 2: [1000, 1500] -> the maximum rises 50%
    src = program("do Squat sets 1 reps 10 load 100 kg;",
                  week2="do Squat sets 1 reps 10 load 100 kg;\n"
                        "if (fatigue < 5) {\ndo Squat sets 1 reps 10 load 50 kg;\n}")
    assert rises(src) == [(2, 0.5)]


def test_a_week_after_an_empty_week_has_no_ratio():
    src = program("rest 2 min;", week2="do Squat sets 1 reps 10 load 100 kg;")
    assert rises(src) == []


@pytest.mark.parametrize("name", ["gym_split.lp", "all_features.lp", "leg_day.lp"])
def test_the_examples_rise_gently(name):
    assert rises((EXAMPLES / name).read_text(encoding="utf-8")) == []


# ---- the warnings example, on the command line and in the editor -----------------

def test_the_warnings_example(capsys):
    assert main(["analyze", str(EXAMPLES / "warnings.lp")]) == 0
    out = capsys.readouterr().out
    assert "line 18: warning: routine Block: week 2 has 81% more volume than week 1" in out
    assert "line 6: warning: constant 'warmup' is never used" in out
    assert "line 13: warning: this value of 'bench' is never used" in out


def test_the_editor_shows_the_same_warnings():
    found = analyze((EXAMPLES / "warnings.lp").read_text(encoding="utf-8"))["diagnostics"]
    assert [(d["line"], d["phase"], d["severity"]) for d in found] == [
        (6, "unused value", "warning"), (13, "unused value", "warning"), (18, "volume", "warning")]


# ---- the column on the command line ---------------------------------------------

def test_semantic_errors_on_the_command_line_have_a_column(capsys):
    path = EXAMPLES / "semantic_errors.lp"
    assert main(["check", str(path)]) == 1
    first = capsys.readouterr().out.splitlines()[0]
    assert first == f"{path}:4:11: 'zero' already declared in this scope"

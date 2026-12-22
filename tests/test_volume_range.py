"""Volume range analysis (liftplan/analysis/volume_range.py)."""
import math
import random
from pathlib import Path

import pytest

from liftplan import check, parser, volume_ranges
from liftplan.analysis.volume_range import LIMIT, Interval, VolumeAnalysis

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
VALID = ["gym_split.lp", "home_workout.lp", "leg_day.lp", "all_features.lp"]


def example(name):
    return (EXAMPLES / name).read_text(encoding="utf-8")


def analyse(src):
    assert check(src)[0] == []
    return volume_ranges(parser.parse(src))


def session(body, decls=""):
    """Volume range of a one-session program."""
    return analyse(f'program P {{ exercise Squat {{ category: "legs" }} {decls} '
                   f'routine R {{ week 1 {{ monday {{ session "S" {{ {body} }} }} }} }} }}'
                   ).sessions[0].volume


def bounds(v):
    return (v.lo, v.hi)


# ---- the examples ----------------------------------------------------------
def test_valid_example_ranges():
    r = analyse(example("gym_split.lp"))
    assert [bounds(s.volume) for s in r.sessions] == [
        (3420, 3420), (3782, 3782), (7136, 7136),
        (3480, 3560),        # bench is 60 or, if week 1 felt easy, 62.5: 4*8*[60, 62.5]
        (3957, 3957),
        (7496, 7656)]        # squat is 70 or 75: 4*8*[70, 75]
    assert {k: bounds(v) for k, v in r.weeks().items()} == {
        ("Gym", 1): (14338, 14338), ("Gym", 2): (14933, 15173)}
    assert bounds(r.total) == (29271, 29511)


def test_control_example_range_is_exact():
    (s,) = analyse(example("leg_day.lp")).sessions
    # min: tired (weight 80) and the weight drops 5 after every set
    # max: not tired, weight rises 2.5 after every set, plus the circuit (2 * 1300)
    assert s.volume.lo == 8 * (80 + 75 + 70)
    assert s.volume.hi == 8 * (100 + 102.5 + 105) + 2 * (10 * 10 + 2 * 15 * 40)


@pytest.mark.parametrize("name", VALID)
def test_min_is_at_least_the_guaranteed_volume(name):
    src = example(name)
    _, total, _ = check(src)
    assert analyse(src).total.lo >= total


# ---- soundness: concrete runs fall inside the range ------------------------
# The key property of the analysis is that it is *sound*: no real run can have
# a volume outside the interval. We can't run every possible workout, so we
# sample: run the program 300 times with random (but fixed-seed, so the test
# is repeatable) values for last_rpe and fatigue, each run following one single
# path, and check every result lands inside the abstract interval. The values
# 1, 9 and 10 are picked often on purpose: the edges of the scale are where an
# off-by-one in a comparison would show up.
class ConcreteRun(VolumeAnalysis):
    """The same interpreter, but every read of a builtin gets one concrete
    value, so all values are single points and every if is decided."""

    def __init__(self, rng):
        self.rng = rng

    def e_Name(self, name, env):
        if name.name == "last_rpe":
            return Interval.point(self.rng.choice([1.0, 9.0, 10.0, self.rng.uniform(1, 10)]))
        if name.name == "fatigue":
            return Interval.point(self.rng.randint(0, 10), integer=True)
        return super().e_Name(name, env)


@pytest.mark.parametrize("name", VALID)
def test_every_concrete_run_is_inside_the_range(name):
    tree = parser.parse(example(name))
    abstract = volume_ranges(tree)
    rng = random.Random(42)
    for _ in range(300):
        concrete = ConcreteRun(rng).run(tree)
        for a, c in zip(abstract.sessions, concrete.sessions):
            assert c.volume.lo == c.volume.hi                    # a single path
            assert a.volume.lo - 1e-9 <= c.volume.lo <= a.volume.hi + 1e-9


# ---- individual constructs -------------------------------------------------
def test_straight_line_volume_is_exact():
    assert bounds(session("do Squat sets 3 reps 5 load 100 kg; do Squat sets 2 reps 10;")) == (1520, 1520)


def test_pounds_count_in_kg():
    assert session("do Squat sets 1 reps 1 load 100 lb;").lo == pytest.approx(45.359237)


def test_if_without_else_may_add_nothing():
    assert bounds(session("if (fatigue > 5) { do Squat sets 1 reps 10 load 50; }")) == (0, 500)


def test_variable_ranges_join_after_an_if():
    body = ("var l : float = 100.0; if (last_rpe > 8.0) { l = 90.0; } else { l = 110.0; } "
            "do Squat sets 1 reps 1 load l;")
    assert bounds(session(body)) == (90, 110)


def test_a_known_condition_only_runs_its_branch():
    body = "if (top > 50.0) { do Squat sets 1 reps 1 load 10; } else { do Squat sets 1 reps 1 load 20; }"
    assert bounds(session(body, "const top : float = 100.0;")) == (10, 10)
    assert bounds(session("if (not light) { do Squat sets 1 reps 1 load 10; }",
                          "var light : bool = true;")) == (0, 0)


def test_builtin_ranges_decide_impossible_conditions():
    assert bounds(session("if (last_rpe > 10.0) { do Squat sets 1 reps 1 load 10; }")) == (0, 0)
    assert bounds(session("if (fatigue >= 0) { do Squat sets 1 reps 1 load 10; }")) == (10, 10)


def test_loops_are_unrolled_and_follow_the_changing_load():
    body = "var l : float = 100.0; repeat 3 times { do Squat sets 1 reps 1 load l; l = l + 10.0; }"
    assert bounds(session(body)) == (330, 330)


def test_loop_count_given_as_a_range():
    body = ("var n : int = 2; if (fatigue > 5) { n = 4; } "
            "repeat n times { do Squat sets 1 reps 1 load 10; }")
    assert bounds(session(body)) == (20, 40)


def test_long_loops_are_widened_not_unrolled():
    body = (f"var l : float = 10.0; repeat {LIMIT + 1} times {{ do Squat sets 1 reps 1 load 5; l = l + 1.0; }} "
            "do Squat sets 1 reps 1 load l;")
    v = session(body)
    assert v.lo == -math.inf and v.hi == math.inf         # l may be anything
    assert bounds(session(f"repeat {LIMIT + 1} times {{ do Squat sets 1 reps 1 load 5; }}")) == \
        (5 * (LIMIT + 1), 5 * (LIMIT + 1))


def test_dividing_by_a_range_that_contains_zero_is_unbounded():
    v = session("var d : float = fatigue - 5; do Squat sets 1 reps 1 load 100.0 / d;")
    assert v.lo == -math.inf and v.hi == math.inf


def test_integer_division_floors():
    assert bounds(session("do Squat sets 7 / 2 reps 1 load 10;")) == (30, 30)


def test_global_variables_flow_between_sessions_in_calendar_order():
    src = ('program P { exercise Squat { category: "legs" } var light : bool = false; '
           'routine R { week 1 { '
           'thursday { session "B" { if (light) { do Squat sets 1 reps 1 load 10; } '
           '                         else { do Squat sets 1 reps 1 load 20; } } } '
           'monday { session "A" { if (fatigue > 8) { light = true; } } } } } }')
    a, b = analyse(src).sessions                         # monday runs first
    assert (a.name, b.name) == ("A", "B")
    assert bounds(b.volume) == (10, 20)

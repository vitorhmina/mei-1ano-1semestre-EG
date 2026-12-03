"""Units on load (kg, lb) and rest (s, min)."""
import pytest
from lark.exceptions import UnexpectedInput

from liftplan import check, parser


def session(body, decls=""):
    """Check a one-session program; return (errors, total volume)."""
    errors, total, _ = check(
        f'program P {{ exercise Squat {{ category: "legs" }} {decls} '
        f'routine R {{ week 1 {{ monday {{ session "S" {{ {body} }} }} }} }} }}')
    return errors, total


def volume(body, decls=""):
    errors, total = session(body, decls)
    assert errors == []
    return total


def test_kg_is_the_default_mass_unit():
    assert volume("do Squat sets 3 reps 5 load 100;") == \
        volume("do Squat sets 3 reps 5 load 100 kg;") == 1500


def test_pounds_are_converted_to_kg():
    assert volume("do Squat sets 1 reps 1 load 100 lb;") == pytest.approx(45.359237)


def test_unit_applies_to_the_whole_load_expression():
    assert volume("do Squat sets 1 reps 1 load base * 0.5 + 10 lb rpe 8;",
                  "const base : float = 100.0;") == pytest.approx(60 * 0.45359237)


@pytest.mark.parametrize("rest", ["rest 90;", "rest 90 s;", "rest 2 min;", "rest 1.5 min;"])
def test_time_units_are_accepted(rest):
    assert session(rest)[0] == []


@pytest.mark.parametrize("body, error", [
    ("rest 90 kg;", "rest needs a time unit (s, min), not kg"),
    ("rest 3 lb;", "rest needs a time unit (s, min), not lb"),
    ("do Squat sets 3 reps 5 load 100 s;", "load needs a mass unit (kg, lb), not s"),
    ("do Squat sets 3 reps 5 load 2 min rpe 7;", "load needs a mass unit (kg, lb), not min"),
])
def test_wrong_unit_is_a_semantic_error(body, error):
    errors, _ = session(body)
    assert errors == [f"line 1: {error}"]


def test_wrong_unit_is_reported_but_the_value_still_counts_as_kg():
    errors, total = session("do Squat sets 3 reps 5 load 100 s;")
    assert errors and total == 1500       # value still known, unit reported


def test_unit_names_are_not_reserved():
    # kg, lb, s and min are only units right after a load/rest value
    assert session("var s : int = 30; var min : int = 1; var kg : float = 80.0; "
                   "var lb : float = 1.0; "
                   "do Squat sets min reps 5 load kg kg; rest s s; rest min min;")[0] == []


def test_a_unit_without_a_value_is_read_as_a_variable():
    assert session("rest kg;")[0] == ["line 1: 'kg' is not declared"]


@pytest.mark.parametrize("bad", ["rest 90 kg kg;", "rest 90 s s;", "do Squat sets 3 reps 5 kg;"])
def test_unit_in_the_wrong_place_is_a_syntax_error(bad):
    with pytest.raises(UnexpectedInput):
        parser.parse(f'program P {{ exercise Squat {{ category: "legs" }} routine R {{ '
                     f'week 1 {{ monday {{ session "S" {{ {bad} }} }} }} }} }}')

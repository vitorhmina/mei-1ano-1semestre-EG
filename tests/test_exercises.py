"""Keys and values of exercise attributes."""
import pytest

from liftplan import check


def errors(attrs, decls=""):
    return check(f'program P {{ {decls} exercise Squat {{ {attrs} }} '
                 f'routine R {{ week 1 {{ monday {{ session "S" {{ do Squat sets 1 reps 1; }} }} }} }} }}')[0]


@pytest.mark.parametrize("attrs", [
    'category: "legs"',
    'category: "full body"',
    'category: "legs", muscle: "quads", equipment: "barbell"',
    'equipment: "door bar"',                 # equipment takes any text
    'equipment: "resistance band"',
])
def test_known_keys_and_values_are_accepted(attrs):
    assert errors(attrs) == []


def test_an_unknown_key_suggests_the_closest_one():
    assert errors('catgory: "legs"') == [
        "line 1: unknown attribute 'catgory' (did you mean 'category'?)"]


def test_an_unknown_key_with_nothing_close_gets_no_suggestion():
    assert errors('colour: "red"') == ["line 1: unknown attribute 'colour'"]


def test_a_value_outside_the_list_is_an_error():
    assert errors('category: "legz"') == [
        "line 1: 'legz' is not a valid category (did you mean 'legs'?)"]
    assert errors('muscle: "pizza"') == ["line 1: 'pizza' is not a valid muscle"]


def test_a_key_given_twice_is_an_error():
    assert errors('category: "legs", category: "back"') == [
        "line 1: attribute 'category' given twice"]


def test_a_value_must_still_be_a_string():
    assert errors('category: 3') == ["line 1: attribute 'category' must be a string"]


def test_a_constant_is_checked_like_the_text_it_holds():
    assert errors('category: kind', 'const kind : string = "legs";') == []
    assert errors('category: kind', 'const kind : string = "leg";') == [
        "line 1: 'leg' is not a valid category (did you mean 'legs'?)"]


def test_a_variable_is_only_known_at_run_time():
    assert errors('category: kind', 'var kind : string = "anything";') == []

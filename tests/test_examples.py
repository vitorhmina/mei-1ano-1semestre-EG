from pathlib import Path

import pytest

from liftplan import check

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


@pytest.mark.parametrize("name", ["gym_split.lp", "home_workout.lp"])
def test_valid_examples_have_no_errors(name):
    errors, total, _ = check((EXAMPLES / name).read_text(encoding="utf-8"))
    assert errors == []
    assert total > 0


def test_valid_volume():
    _, total, _ = check((EXAMPLES / "gym_split.lp").read_text(encoding="utf-8"))
    assert total == 20951.0


def test_invalid_example_reports_every_error():
    errors, _, _ = check((EXAMPLES / "first_draft.lp").read_text(encoding="utf-8"))
    assert errors == [
        "line 2: unknown attribute 'equpment' (did you mean 'equipment'?)",
        "line 7: 'Deadlift' is not a declared exercise",
        "line 8: rpe 15 out of range [1, 10]",
        "line 9: cannot initialise int 'goal' with string",
        "line 10: 'last_rpe' is a builtin and cannot be assigned",
        "line 13: duplicate day monday in week 1",
        "line 13: rest needs a time unit (s, min), not kg",
        "line 15: week 3 out of sequence (expected 2)",
    ]

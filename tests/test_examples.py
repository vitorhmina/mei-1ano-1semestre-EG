"""The example programs in examples/: the valid ones have no errors, and
semantic_errors.lp gives exactly one error on every line marked with a comment,
so each semantic rule of the report (table of properties, chapter 3) has an
example that breaks it."""
from pathlib import Path

import pytest
from lark.exceptions import UnexpectedInput

from liftplan import check

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


@pytest.mark.parametrize("name", ["gym_split.lp", "home_workout.lp", "all_features.lp"])
def test_valid_examples_have_no_errors(name):
    errors, total, _ = check((EXAMPLES / name).read_text(encoding="utf-8"))
    assert errors == []
    assert total > 0


def test_valid_volume():
    _, total, _ = check((EXAMPLES / "gym_split.lp").read_text(encoding="utf-8"))
    assert total == 20951.0


def test_every_commented_line_has_one_error():
    source = (EXAMPLES / "semantic_errors.lp").read_text(encoding="utf-8")
    lines = source.splitlines()
    # the first line is the comment that explains the file
    expected = [number for number, line in enumerate(lines, 1) if "//" in line and number > 1]
    errors, _, _ = check(source)
    assert [int(error.split(":")[0].split()[1]) for error in errors] == expected


def test_the_syntax_error_is_found():
    with pytest.raises(UnexpectedInput) as error:
        check((EXAMPLES / "syntax_error.lp").read_text(encoding="utf-8"))
    assert error.value.line == 9                # the ';' is missing just before this line

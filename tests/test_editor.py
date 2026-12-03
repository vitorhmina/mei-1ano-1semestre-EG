"""What the VS Code extension gets from `python -m liftplan editor`."""
import json
import subprocess
import sys
from pathlib import Path

from liftplan.editor import analyze

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"


def read(name):
    return (EXAMPLES / name).read_text(encoding="utf-8")


def test_syntax_error_says_where_and_what_was_expected():
    src = 'program P {\n  var x : int = 3\n}'
    (d,) = analyze(src)["diagnostics"]
    assert d["phase"] == "syntax" and d["severity"] == "error"
    assert (d["line"], d["column"], d["end_column"]) == (3, 1, 2)     # the '}'
    assert "expected" in d["message"] and "';'" in d["message"]


def test_missing_end_of_program():
    (d,) = analyze("program P {")["diagnostics"]
    assert d["line"] == 1 and "ends too early" in d["message"]


def test_semantic_errors_underline_the_name():
    result = analyze(read("first_draft.lp"))
    by_line = {d["line"]: d for d in result["diagnostics"]}
    typo = by_line[2]
    line = read("first_draft.lp").split("\n")[1]
    assert line[typo["column"] - 1:typo["end_column"] - 1] == "equpment"
    assert "did you mean 'equipment'" in typo["message"]
    assert all(d["phase"] == "semantic" for d in result["diagnostics"])
    assert result["volumes"] == []                  # no analyses on a broken program
    assert result["symbols"]                        # but the outline is still there


def test_dead_code_comes_as_warnings_on_one_line():
    found = analyze(read("dead_code.lp"))["diagnostics"]
    assert [(d["line"], d["severity"], d["phase"]) for d in found] == [
        (8, "warning", "dead code"), (11, "warning", "dead code"), (16, "warning", "dead code")]
    assert all(d["end_line"] == d["line"] for d in found)


def test_volume_above_each_session():
    (volume,) = analyze(read("leg_day.lp"))["volumes"]
    assert volume["text"] == "Volume: 1800 to 5060 kg"
    assert read("leg_day.lp").split("\n")[volume["line"] - 1].strip().startswith('session "Leg Day"')


def test_outline_goes_program_routine_week_day_session():
    (program,) = analyze(read("leg_day.lp"))["symbols"]
    assert program["name"] == "LegDay"
    names = [child["name"] for child in program["children"]]
    assert names == ["normal_weight", "Squat", "WalkingLunge", "CalfRaise", "Saturdays"]
    (week,) = program["children"][-1]["children"]
    (day,) = week["children"]
    (session,) = day["children"]
    assert (week["name"], day["name"], session["name"]) == ("week 1", "saturday", "Leg Day")


def test_the_command_reads_stdin_and_writes_json():
    out = subprocess.run([sys.executable, "-m", "liftplan", "editor"], cwd=ROOT,
                         input=read("dead_code.lp").encode("utf-8"), capture_output=True, check=True)
    assert len(json.loads(out.stdout)["diagnostics"]) == 3


def test_the_demo_file_has_one_warning_and_a_volume_per_session():
    result = analyze(read("editor_demo.lp"))
    assert [(d["line"], d["severity"]) for d in result["diagnostics"]] == [(23, "warning")]
    assert [v["line"] for v in result["volumes"]] == [15, 29]

"""What the editor shows besides the diagnostics (liftplan/editor/__init__.py):
the names under the cursor, the quick fixes and the week lenses. These test
`analyze` directly; test_language_server.py checks the same over LSP."""
from pathlib import Path

from liftplan import check
from liftplan.editor import analyze

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def session(body, decls=""):
    """One session. The declarations start on line 2 and the body on line 4."""
    return (f'program P {{ exercise Squat {{ category: "legs" }}\n{decls}\n'
            f'routine R {{ week 1 {{ monday {{ session "S" {{\n{body}\n}} }} }} }} }}')


def names_on(result, line):
    return [n for n in result["names"] if n["line"] == line]


def fixes(result):
    return [(d["line"], fix["title"]) for d in result["diagnostics"] for fix in d.get("fixes", [])]


# ---- names ---------------------------------------------------------------------

def test_every_use_points_at_its_declaration():
    result = analyze(session("w = w + 5.0;\ndo Squat sets 1 reps 1 load w kg;", "var w : float = 60.0;"))
    assert {n["target"] for n in result["names"] if n["role"] != "definition" and "Squat" not in n["hover"]} == {"2:5"}
    assert [n["role"] for n in names_on(result, 4)] == ["write", "read"]


def test_a_local_variable_is_not_the_global_one():
    # the session's own `w` hides the global `w`: two different targets
    result = analyze(session("var w : int = 1;\ndo Squat sets w reps 1;", "var w : float = 60.0;"))
    [read] = [n for n in names_on(result, 5) if n["role"] == "read" and "var w" in n["hover"]]
    assert read["target"] == "4:5"


def test_hover_shows_the_value_at_that_point():
    result = analyze(session("w = w + 5.0;\ndo Squat sets 1 reps 1 load w kg;", "var w : float = 60.0;"))
    [write, read] = names_on(result, 4)
    assert "After this line: 65.0" in write["hover"]
    assert "Value here: 60.0" in read["hover"]
    [squat, w] = names_on(result, 5)
    assert "This line: 65 kg" in squat["hover"] and "Value here: 65.0" in w["hover"]


def test_hover_on_a_builtin_gives_the_assumed_range():
    result = analyze(session("if (fatigue > 7) { rest 1 min; }"))
    [builtin] = names_on(result, 4)
    assert builtin["target"] is None
    assert "The analyses assume 0 to 10." in builtin["hover"]


def test_names_still_work_when_the_program_has_errors():
    # no analysis runs, so no values, but the links the checker made are there
    src = session("do Squat sets 1 reps 1 load w kg;\nx = 1;", "var w : float = 60.0;")
    assert check(src)[0] != []
    result = analyze(src)
    [squat, w] = names_on(result, 4)
    assert w["target"] == "2:5" and "Value here" not in w["hover"]


# ---- quick fixes ---------------------------------------------------------------

def test_did_you_mean_replaces_only_the_wrong_word():
    src = session("do Squat sets 1 reps 1;").replace('category: "legs"', 'category: "legz"')
    [error] = analyze(src)["diagnostics"]
    [fix] = error["fixes"]
    [edit] = fix["edits"]
    assert fix["title"] == "Change 'legz' to 'legs'"
    assert (edit["line"], edit["column"], edit["end_column"], edit["new_text"]) == (1, 41, 45, "legs")


def test_did_you_mean_for_names():
    src = session("w = 70.0;\ndo Squat sets 1 reps 1 load ww kg;", "var w : float = 60.0;")
    result = analyze(src)
    assert fixes(result) == [(5, "Change 'ww' to 'w'")]


def test_no_fix_without_a_suggestion():
    result = analyze(session("do Deadlift sets 1 reps 1;"))
    assert result["diagnostics"] and fixes(result) == []


def test_remove_an_unused_value():
    src = session("w = 70.0;\ndo Squat sets 1 reps 1 load w kg;\nw = 80.0;", "var w : float = 60.0;\nvar k : int = 3;")
    result = analyze(src)
    # line 2: `var w = 60` is replaced before it's read, but w is read later
    # (no fix, see the next test); line 3: k is never used; line 7: `w = 80`
    # comes after the last read
    assert fixes(result) == [(3, "Remove 'k'"), (7, "Remove this assignment")]


def test_a_declaration_whose_later_values_are_read_is_not_removed():
    # `var w = 60` is never read (w = 70 replaces it), but removing the
    # declaration would leave the reads below without one
    src = session("w = 70.0;\ndo Squat sets 1 reps 1 load w kg;", "var w : float = 60.0;")
    result = analyze(src)
    [warning] = result["diagnostics"]
    assert warning["line"] == 2 and "fixes" not in warning


def test_no_removal_when_the_line_has_more_on_it():
    src = session("do Squat sets 1 reps 1 load w kg; w = 70.0;", "var w : float = 60.0;")
    [warning] = analyze(src)["diagnostics"]
    assert warning["line"] == 4 and "fixes" not in warning


# ---- week lenses ---------------------------------------------------------------

def test_week_lenses_give_the_change_on_the_week_before():
    result = analyze((EXAMPLES / "gym_split.lp").read_text(encoding="utf-8"))
    weeks = [v["text"] for v in result["volumes"] if v["text"].startswith("Week")]
    assert weeks == ["Week volume: 14338 kg", "Week volume: 14933 to 15173 kg (+5.8% on week 1)"]


def test_dead_code_has_the_same_fix_as_the_command():
    result = analyze((EXAMPLES / "dead_code.lp").read_text(encoding="utf-8"))
    assert fixes(result) == [(8, "Remove the code that never runs"),
                             (11, "Keep only the part that runs"),
                             (16, "Remove the code that never runs")]
    [keep] = [d for d in result["diagnostics"] if d["line"] == 11][0]["fixes"]
    assert keep["edits"][0]["new_text"] == "                    do Squat sets 5 reps 5 load 100 kg;\n"

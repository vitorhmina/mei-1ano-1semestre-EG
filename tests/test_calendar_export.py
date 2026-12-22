"""Transformation to iCalendar (liftplan/calendar_export) and evidence that it keeps
the meaning of the program."""
from datetime import date, datetime, time, timezone
from pathlib import Path

import pytest

from liftplan import ast, check, parser, volume_ranges
from liftplan.calendar_export.ics import escape, fold, from_ics, read_ics, to_ics, unescape

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
VALID = ["gym_split.lp", "home_workout.lp", "leg_day.lp", "all_features.lp"]
WED = date(2026, 12, 2)                              # week 1 then starts on monday 7
STAMP = datetime(2026, 11, 26, tzinfo=timezone.utc)


def example(name):
    return (EXAMPLES / name).read_text(encoding="utf-8")


def export(src, **kw):
    assert check(src)[0] == []
    return to_ics(src, parser.parse(src), kw.pop("start", WED), stamp=STAMP, **kw)


def events(ics):
    return [{name: value for name, _, value in e} for e in read_ics(ics)[1]]


def one_session(body, decls=""):
    return (f'program P {{ exercise Squat {{ category: "legs" }} {decls} '
            f'routine R {{ week 1 {{ monday {{ session "S" {{ {body} }} }} }} }} }}')


def description(src):
    (e,) = events(export(src))
    return e["DESCRIPTION"].split("\n\n")[0]         # without the total


# ---- evidence: the calendar holds the same program -------------------------
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def normal(src):
    """What a program means, whatever its layout: the global declarations and
    the sessions in the order they run, plus the exercises. Parts of the AST
    are compared as values (positions don't count).

    Written here on purpose instead of reusing the export's own code, so the
    round trip is checked by something independent."""
    steps = []
    exercises = []
    for decl in ast.parse(src).decls:
        if isinstance(decl, ast.Exercise):
            exercises.append(decl)
        elif isinstance(decl, ast.VarDecl):
            steps.append(("decl", decl))
        else:
            for week in sorted(decl.weeks, key=lambda w: w.number):
                for day in sorted(week.days, key=lambda d: WEEKDAYS.index(d.name)):
                    for session in day.sessions:
                        steps.append((decl.name, week.number, day.name, session.name, session.body))
    return steps, exercises


# The main evidence that the transformation keeps the meaning: export, read
# back, and the program is still valid, has the same AST (in execution order)
# and the same volume ranges. Done for every example, with all-day and timed events.
@pytest.mark.parametrize("name", VALID)
@pytest.mark.parametrize("at", [None, time(18, 0)])
def test_round_trip_gives_the_same_program(name, at):
    src = example(name)
    back = from_ics(export(src, at=at))
    assert check(back)[0] == []
    assert normal(src) == normal(back)
    assert volume_ranges(src) == volume_ranges(back)


def test_round_trip_keeps_several_routines_and_declarations_in_place():
    src = ('program P { exercise Squat { category: "legs" } var heavy : bool = false; '
           'routine A { week 1 { friday { session "a" { heavy = true; } } } '
           '            week 2 { monday { session "b" { rest 1; } } } } '
           'const k : int = 3; '
           'routine B { week 1 { monday { session "c" { if (heavy) { do Squat sets k reps 1; } } } } } }')
    back = from_ics(export(src))
    assert normal(src) == normal(back)


# ---- dates ---------------------------------------------------------------------
def test_sessions_land_on_their_week_and_weekday():
    got = [(e["SUMMARY"], e["DTSTART"]) for e in events(export(example("gym_split.lp")))]
    assert got == [("Chest & Triceps (week 1)", "20261207"),
                   ("Back & Biceps (week 1)", "20261209"),
                   ("Legs & Shoulders (week 1)", "20261211"),
                   ("Chest & Triceps (week 2)", "20261214"),
                   ("Back & Biceps (week 2)", "20261216"),
                   ("Legs & Shoulders (week 2)", "20261218")]


def test_the_routine_is_named_only_when_there_are_several():
    src = ('program P { exercise Squat { category: "legs" } '
           'routine Base { week 1 { monday { session "Legs" { } } } } '
           'routine Peak { week 1 { monday { session "Legs" { } } } } }')
    assert [e["SUMMARY"] for e in events(export(src))] == [
        "Legs (Base, week 1)", "Legs (Peak, week 1)"]


def test_all_day_events_end_the_next_day():
    (e, *_) = events(export(example("gym_split.lp")))
    assert (e["DTSTART"], e["DTEND"]) == ("20261207", "20261208")


def test_a_monday_start_is_kept():
    (e, *_) = events(export(example("gym_split.lp"), start=date(2026, 12, 14)))
    assert e["DTSTART"] == "20261214"


def test_timed_sessions_on_the_same_day_follow_each_other():
    got = [(e["DTSTART"], e["DTEND"])
           for e in events(export(example("home_workout.lp"), at=time(7, 30), duration=45))]
    assert got == [("20261207T073000", "20261207T081500"), ("20261207T081500", "20261207T090000")]


def test_a_routine_starts_after_the_previous_one():
    src = ('program P { exercise Squat { category: "legs" } '
           'routine A { week 1 { monday { session "a" { } } } week 2 { monday { session "b" { } } } } '
           'routine B { week 1 { wednesday { session "c" { } } } } }')
    assert [e["DTSTART"] for e in events(export(src))] == ["20261207", "20261214", "20261223"]


# ---- the training sheet -----------------------------------------------------
def test_a_session_with_no_decisions_is_a_plain_list():
    sheet = events(export(example("gym_split.lp")))[1]["DESCRIPTION"]
    assert sheet.splitlines() == [
        "Lat Pulldown: 4 × 10 @ 50 kg",
        "Rest 90 s",
        "Seated Row: 3 × 10 @ 45 kg",
        "Rest 90 s",
        "Bicep Curl: 3 × 12 @ 12 kg",
        "",
        "Total volume: 3,782 kg",
    ]


def test_rpe_is_explained_and_a_rule_is_a_note():
    sheet = events(export(example("gym_split.lp")))[0]["DESCRIPTION"]
    assert sheet.splitlines() == [
        "Bench Press: 4 × 8 @ 60 kg (leave about 2 reps in the tank)",
        "If the last set felt easy (3 or more reps left): add 2.5 kg to your bench weight",
        "Rest 2 min",
        "Incline Dumbbell Press: 3 × 10 @ 20 kg",
        "Rest 90 s",
        "Tricep Pushdown: 3 × 12 @ 25 kg",
        "",
        "Total volume: 3,420 kg",
    ]


def test_a_weight_that_may_have_gone_up_says_so():
    sheet = events(export(example("gym_split.lp")))[3]["DESCRIPTION"].splitlines()
    assert sheet[0] == ("Bench Press: 4 × 8 @ 60 kg "
                        "(62.5 kg if you went up last time; leave about 2 reps in the tank)")
    assert sheet[-1] == "Total volume: 3,480 kg"     # on an ordinary day


def test_decisions_on_the_day_read_like_a_coach():
    assert description(example("leg_day.lp")).splitlines() == [
        "If you're feeling tired today (more than 7 out of 10): "
        "use 80 kg as your squat weight instead",
        "Squat: 3 × 8 @ 100, 102.5 and 105 kg, 2 min rest between sets "
        "(leave about 2 reps in the tank)",
        "   If a set was too hard (you couldn't have done another rep), "
        "take 5 kg off your squat weight for the next set instead",
        "If you're feeling tired today (more than 7 out of 10), skip these:",
        "   2 rounds of:",
        "      Walking Lunge: 10 reps @ 10 kg",
        "      Calf Raise: 2 × 15 @ 40 kg, 30 s rest between sets",
    ]


def test_a_circuit_is_written_once_with_its_rounds():
    body = "circuit rounds 3 { do Squat sets 1 reps 5; rest 1 min; do Squat sets 1 reps 3; }"
    assert description(one_session(body)) == \
        "3 rounds of:\n   Squat: 5 reps\n   Rest 1 min\n   Squat: 3 reps"


def test_a_circuit_whose_rounds_differ_is_written_round_by_round():
    body = ("var w : float = 50.0; circuit rounds 2 { do Squat sets 1 reps 5 load w; "
            "rest 1 min; w = w + 10.0; }")
    assert description(one_session(body)) == \
        "Squat: 5 reps @ 50 kg\nRest 1 min\nSquat: 5 reps @ 60 kg\nRest 1 min"


def test_a_repeat_is_written_out_round_by_round():
    body = "repeat 2 times { do Squat sets 1 reps 5; rest 1 min; do Squat sets 1 reps 3; }"
    assert description(one_session(body)) == \
        "Squat: 5 reps\nRest 1 min\nSquat: 3 reps\nSquat: 5 reps\nRest 1 min\nSquat: 3 reps"


def test_identical_sets_in_a_row_are_written_once():
    body = "circuit rounds 2 { do Squat sets 1 reps 5 load 100 lb; rest 1 min; }"
    assert description(one_session(body)) == "Squat: 2 × 5 @ 100 lb, 1 min rest between sets"


def test_each_round_shows_its_own_weight():
    body = "var w : float = 50.0; repeat 2 times { do Squat sets 1 reps 5 load w; w = w + 10.0; }"
    assert description(one_session(body)) == "Squat: 5 reps @ 50 kg\nSquat: 5 reps @ 60 kg"


def test_two_different_workouts_on_the_day():
    body = "if (fatigue > 7) { do Squat sets 3 reps 5; } else { do Squat sets 5 reps 5; }"
    assert description(one_session(body)) == (
        "If you're not feeling tired today (7 or less out of 10):\n   Squat: 5 × 5\n"
        "Otherwise:\n   Squat: 3 × 5")


def test_branches_that_never_run_are_left_out():
    body = "if (top > 50.0) { do Squat sets 2 reps 1 load 10; } else { do Squat sets 9 reps 9; }"
    assert description(one_session(body, "const top : float = 100.0;")) == "Squat: 2 × 1 @ 10 kg"
    assert description(one_session("repeat 0 times { do Squat sets 1 reps 1; } rest 5;")) == "Rest 5 s"


def test_a_bodyweight_session_counts_reps():
    (e, _) = events(export(example("home_workout.lp")))
    assert e["DESCRIPTION"].splitlines()[-1] == "Total: 105 reps"


def test_an_empty_session_still_gets_an_event():
    assert description(one_session("")) == "No exercises"


# ---- the file format (RFC 5545) ---------------------------------------------
@pytest.mark.parametrize("name", VALID)
def test_file_is_well_formed(name):
    ics = export(example(name))
    assert ics.endswith("\r\n") and "\n" not in ics.replace("\r\n", "")
    lines = ics.split("\r\n")[:-1]
    assert all(len(l.encode("utf-8")) <= 75 for l in lines)
    assert lines[0] == "BEGIN:VCALENDAR" and lines[-1] == "END:VCALENDAR"
    assert ics.count("BEGIN:VEVENT") == ics.count("END:VEVENT") == len(check(example(name))[2])
    evs = events(ics)
    assert all({"UID", "DTSTAMP", "DTSTART", "SUMMARY"} <= e.keys() for e in evs)
    assert len({e["UID"] for e in evs}) == len(evs)


def test_text_escaping_round_trips():
    text = 'a, b; c\\d\nline "two"'
    assert unescape(escape(text)) == text
    assert escape("a,b;c\\") == r"a\,b\;c\\"


def test_folding_never_splits_a_character():
    line = "DESCRIPTION:" + "é" * 100
    folded = fold(line).split("\r\n")
    assert all(len(l.encode("utf-8")) <= 75 for l in folded)
    assert "".join(l[1:] if i else l for i, l in enumerate(folded)) == line

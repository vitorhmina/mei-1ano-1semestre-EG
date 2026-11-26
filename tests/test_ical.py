"""Transformation to iCalendar (liftplan/ical.py) and evidence that it keeps
the meaning of the program."""
from datetime import date, datetime, time, timezone
from pathlib import Path

import pytest

from liftplan import check, parser, volume_ranges
from liftplan.calendar import Decl, execution_order
from liftplan.ical import escape, fold, from_ics, read_ics, to_ics, unescape

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
VALID = ["gym_split.lp", "home_workout.lp", "leg_day.lp"]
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
    return (f'program P {{ exercise Squat {{ category: "lower" }} {decls} '
            f'routine R {{ week 1 {{ monday {{ session "S" {{ {body} }} }} }} }} }}')


def description(src):
    (e,) = events(export(src))
    return e["DESCRIPTION"].split("\n\n", 1)[1]      # without the header


# ---- evidence: the calendar holds the same program -------------------------
def normal(tree):
    """What a program means, independent of layout: the executed parts in
    calendar order plus the exercise catalogue."""
    steps = [("decl", s.tree) if isinstance(s, Decl) else
             (s.routine, s.week, s.day, s.name, s.block) for s in execution_order(tree)]
    exercises = [d for d in tree.children[1:] if d.data == "exercise_decl"]
    return steps, exercises


@pytest.mark.parametrize("name", VALID)
@pytest.mark.parametrize("at", [None, time(18, 0)])
def test_round_trip_gives_the_same_program(name, at):
    src = example(name)
    back = from_ics(export(src, at=at))
    assert check(back)[0] == []
    t1, t2 = parser.parse(src), parser.parse(back)
    assert normal(t1) == normal(t2)
    assert volume_ranges(t1) == volume_ranges(t2)


def test_round_trip_keeps_several_routines_and_declarations_in_place():
    src = ('program P { exercise Squat { category: "lower" } var heavy : bool = false; '
           'routine A { week 1 { friday { session "a" { heavy = true; } } } '
           '            week 2 { monday { session "b" { rest 1; } } } } '
           'const k : int = 3; '
           'routine B { week 1 { monday { session "c" { if (heavy) { do Squat sets k reps 1; } } } } } }')
    back = from_ics(export(src))
    assert normal(parser.parse(src)) == normal(parser.parse(back))


# ---- dates ---------------------------------------------------------------------
def test_sessions_land_on_their_week_and_weekday():
    got = [(e["SUMMARY"], e["DTSTART"]) for e in events(export(example("gym_split.lp")))]
    assert got == [("Chest & Triceps (Gym - week 1)", "20261207"),
                   ("Back & Biceps (Gym - week 1)", "20261209"),
                   ("Legs & Shoulders (Gym - week 1)", "20261211"),
                   ("Chest & Triceps (Gym - week 2)", "20261214"),
                   ("Back & Biceps (Gym - week 2)", "20261216"),
                   ("Legs & Shoulders (Gym - week 2)", "20261218")]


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
    src = ('program P { exercise Squat { category: "lower" } '
           'routine A { week 1 { monday { session "a" { } } } week 2 { monday { session "b" { } } } } '
           'routine B { week 1 { wednesday { session "c" { } } } } }')
    assert [e["DTSTART"] for e in events(export(src))] == ["20261207", "20261214", "20261223"]


# ---- the training sheet -----------------------------------------------------
def test_every_prescription_is_on_the_sheet_with_known_values():
    sheet = events(export(example("gym_split.lp")))[0]["DESCRIPTION"]
    assert sheet.splitlines() == [
        "MyGymPlan: Gym, week 1, Monday",
        "Volume: 3420 kg",
        "",
        "BenchPress: 4 x 8 @ 60 kg, RPE 8",
        "If last_rpe <= 7.0:",
        "    bench = bench + 2.5  [62.5]",
        "Rest 2 min",
        "InclineDbPress: 3 x 10 @ 20 kg",
        "Rest 90 s",
        "TricepPushdown: 3 x 12 @ 25 kg",
    ]


def test_a_weight_that_may_have_gone_up_shows_its_range():
    sheet = events(export(example("gym_split.lp")))[3]["DESCRIPTION"]
    assert "BenchPress: 4 x 8 @ bench (60-62.5 kg), RPE 8" in sheet.splitlines()


def test_loops_are_kept_as_rounds():
    assert description(one_session("circuit rounds 2 { do Squat sets 1 reps 5 load 100 lb; rest 1 min; }")) == \
        "Circuit, 2 rounds:\n    Squat: 1 x 5 @ 100 lb\n    Rest 1 min"


def test_branches_that_never_run_are_left_out():
    body = "if (top > 50.0) { do Squat sets 1 reps 1 load 10; } else { do Squat sets 9 reps 9; }"
    assert description(one_session(body, "const top : float = 100.0;")) == "Squat: 1 x 1 @ 10 kg"
    assert description(one_session("repeat 0 times { do Squat sets 1 reps 1; } rest 5;")) == "Rest 5 s"


def test_an_empty_session_still_gets_an_event():
    assert description(one_session("")) == "(no exercises)"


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

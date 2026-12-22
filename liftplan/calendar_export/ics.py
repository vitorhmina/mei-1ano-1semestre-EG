"""Exports a program to a calendar file (.ics) for Google Calendar, Apple
Calendar or Outlook, and reads it back.

Each session becomes an event on its date, starting from a given Monday;
a second routine starts the Monday after the first one ends. The event
text is the training sheet (training_sheet.py).

The program itself is also stored in X-LIFTPLAN-* lines, which calendar
apps ignore. from_ics() rebuilds the program from them, and the tests
check it comes back the same.

This is the "meaning-preserving transformation" of the project (report,
chapter 8). The argument that it preserves meaning is the round trip:
program -> .ics -> program gives the same (checked) AST and the same volume
ranges, for every example. RFC 5545 allows any property that starts with
"X-" and says clients must ignore the ones they don't know, so storing the
code there doesn't disturb Google Calendar or Outlook.
"""
import re
from collections import namedtuple
from datetime import datetime, timedelta, timezone

from .. import ast
from ..checker import elaborate
from .training_sheet import TrainingSheet, thousands, words

PRODID = "-//LiftPlan//LiftPlan export//EN"

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

Session = namedtuple("Session", "routine week day name block")


# --- the text format ---

def escape(text):
    """Escape a TEXT value (RFC 5545 3.3.11)."""
    # backslash first, otherwise the backslashes we add next would be doubled
    text = text.replace("\\", "\\\\")
    text = text.replace(";", "\\;").replace(",", "\\,")
    return text.replace("\n", "\\n")


def unescape(text):
    """Undo escape()."""
    def replace(match):
        char = match.group(1)
        return "\n" if char in "nN" else char
    return re.sub(r"\\(.)", replace, text)


def fold(line):
    """Split lines longer than 75 bytes; the rest goes on the next line,
    after a space. Never cuts a character like "é" in half."""
    # the limit is in *bytes* (RFC 5545 3.1), so we measure the UTF-8 encoding,
    # not len(line): "é" is one character but two bytes
    pieces = []
    current = ""
    for char in line:
        limit = 75 if not pieces else 74        # the leading space takes one byte
        if len((current + char).encode("utf-8")) > limit:
            pieces.append(current)
            current = ""
        current += char
    pieces.append(current)
    return "\r\n ".join(pieces)


# --- dates ---

def first_monday(day):
    """The day itself if it's a Monday, otherwise the next Monday."""
    days_to_monday = -day.weekday() % 7
    return day + timedelta(days=days_to_monday)


def sessions_in_order(routine):
    """The sessions of a routine in calendar order, as Session tuples."""
    for week, day, session in ast.sessions_in_order(routine):
        yield Session(routine.name, week, day, session.name, session.body)


def session_dates(program, start):
    """(routine index, Session, date) for every session, in calendar order."""
    monday = first_monday(start)
    result = []
    routines = [decl for decl in program.decls if isinstance(decl, ast.Routine)]
    for index, routine in enumerate(routines):
        weeks_used = 0
        for session in sessions_in_order(routine):
            date = monday + timedelta(weeks=session.week - 1,
                                      days=WEEKDAYS.index(session.day))
            result.append((index, session, date))
            weeks_used = max(weeks_used, session.week)
        # the next routine starts the Monday after this one ends
        monday += timedelta(weeks=weeks_used)
    return result


# --- export ---

def raw(source, node):
    """The exact source of a node, comments and line breaks included."""
    # we keep the original text instead of pretty(), so the coach's comments
    # survive the round trip (pretty() would drop them)
    return node.pos.text(source)


def slug(text):
    """"Chest & Triceps" -> "chest-triceps", for building UIDs."""
    return re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower() or "x"


def describe(lines, session, volume):
    """The event description: the training sheet plus the session's total."""
    text = "\n".join(lines) or "No exercises"
    performs = ast.find_all(session.block, ast.Perform)
    if any(perform.load is not None for perform in performs):
        text += f"\n\nTotal volume: {thousands(volume, ' kg')}"
    elif performs:
        # bodyweight only: each rep counts as 1, so the "volume" is reps
        text += f"\n\nTotal: {thousands(volume, ' reps')}"
    return text


def to_ics(source, program, start, at=None, duration=60, stamp=None):
    """The program (its checked AST) as the text of an .ics file, with CRLF
    line ends. The source is kept in the file, so it's needed too.

    start     first day of week 1 (moved to the next Monday if needed)
    at        start time of the sessions (a datetime.time), or None for all-day events
    duration  length of a timed session, in minutes
    stamp     the DTSTAMP, a UTC datetime; defaults to now
    """
    program = elaborate(program)
    name = program.name
    start = first_monday(start)
    stamp = (stamp or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")

    sheet = TrainingSheet(program)
    report = sheet.run()
    # only mention the routine in the title when there's more than one
    several_routines = len({s.routine for s in report.sessions}) > 1

    lines = ["BEGIN:VCALENDAR",
             "VERSION:2.0",
             f"PRODID:{PRODID}",
             "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH",
             f"X-WR-CALNAME:{escape(words(name))}",
             f"X-LIFTPLAN-PROGRAM:{escape(name)}",
             f"X-LIFTPLAN-START:{start:%Y%m%d}"]

    # Everything that isn't a routine (vars, consts, exercises), with the
    # number of routines that come before it, so from_ics can put it back
    # in the same place.
    routines_so_far = 0
    for decl in program.decls:
        if isinstance(decl, ast.Routine):
            routines_so_far += 1
        else:
            lines.append(f"X-LIFTPLAN-DECL;AFTER={routines_so_far}:{escape(raw(source, decl))}")

    next_free_time = {}         # date -> when the next session that day can start
    dates = session_dates(program, start)
    for (index, session, date), result, sheet_lines in zip(dates, report.sessions, sheet.sessions):
        # the same session always gets the same UID, so importing again
        # updates the event instead of adding a copy
        uid = (f"{slug(name)}-r{index}-{slug(session.routine)}-w{session.week}"
               f"-{session.day}-{slug(session.name)}@liftplan")
        if several_routines:
            title = f"{session.name} ({session.routine}, week {session.week})"
        else:
            title = f"{session.name} (week {session.week})"

        lines += ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{stamp}"]
        # all-day events use VALUE=DATE and end the next day (DTEND is exclusive);
        # timed ones are "floating" (no Z, no time zone), so they show at that
        # hour in whatever time zone the calendar is in
        if at is None:
            lines.append(f"DTSTART;VALUE=DATE:{date:%Y%m%d}")
            lines.append(f"DTEND;VALUE=DATE:{date + timedelta(days=1):%Y%m%d}")
        else:
            # two sessions on the same day go one after the other
            begin = next_free_time.get(date, datetime.combine(date, at))
            end = begin + timedelta(minutes=duration)
            next_free_time[date] = end
            lines.append(f"DTSTART:{begin:%Y%m%dT%H%M%S}")
            lines.append(f"DTEND:{end:%Y%m%dT%H%M%S}")

        lines += [f"SUMMARY:{escape(title)}",
                  f"DESCRIPTION:{escape(describe(sheet_lines, session, result.volume))}",
                  "CATEGORIES:LiftPlan",
                  f"X-LIFTPLAN-ROUTINE;INDEX={index}:{escape(session.routine)}",
                  f"X-LIFTPLAN-SESSION:{escape(session.name)}",
                  f"X-LIFTPLAN-BLOCK:{escape(raw(source, session.block))}",
                  "END:VEVENT"]

    lines.append("END:VCALENDAR")
    return "".join(fold(line) + "\r\n" for line in lines)


# --- reading it back ---

def read_ics(text):
    """A small .ics reader, just enough for our own files.
    Returns (calendar properties, events); each is a list of
    (name, params, value) with the value already unescaped."""
    text = re.sub(r"\r?\n[ \t]", "", text)      # undo the folding
    calendar = []
    events = []
    event = None                # the event we're inside, if any
    for line in text.splitlines():
        if not line:
            continue
        head, _, value = line.partition(":")
        name, *param_list = head.split(";")
        params = dict(param.split("=", 1) for param in param_list)

        if name == "BEGIN" and value == "VEVENT":
            event = []
        elif name == "END" and value == "VEVENT":
            events.append(event)
            event = None
        elif event is None:
            calendar.append((name, params, unescape(value)))
        else:
            event.append((name, params, unescape(value)))
    return calendar, events


def _date(value):
    """"20261207" as a date."""
    return datetime.strptime(value[:8], "%Y%m%d").date()


def from_ics(text):
    """Rebuild the LiftPlan program from a calendar made by to_ics().

    The week and day of each session are worked out from the event's date,
    not copied, so a round trip also checks that the dates are right."""
    calendar, events = read_ics(text)
    props = {name: value for name, _, value in calendar}
    start = _date(props["X-LIFTPLAN-START"])
    decls = []
    for name, params, value in calendar:
        if name == "X-LIFTPLAN-DECL":
            decls.append((int(params["AFTER"]), value))

    # routine index -> (routine name, [(week, day, session name, block)])
    routines = {}
    for event in events:
        props_of = {name: (params, value) for name, params, value in event}
        routine_params, routine_name = props_of["X-LIFTPLAN-ROUTINE"]
        index = int(routine_params["INDEX"])
        date = _date(props_of["DTSTART"][1])
        week = (date - start).days // 7 + 1     # counted from the start of the calendar
        day = WEEKDAYS[date.weekday()]
        session_name = props_of["X-LIFTPLAN-SESSION"][1]
        block = props_of["X-LIFTPLAN-BLOCK"][1]

        if index not in routines:
            routines[index] = (routine_name, [])
        routines[index][1].append((week, day, session_name, block))

    out = [f"program {props['X-LIFTPLAN-PROGRAM']} {{"]
    out += [f"    {decl}" for after, decl in decls if after == 0]

    for index in sorted(routines):
        routine_name, sessions = routines[index]
        # weeks were counted over the whole calendar; make them start at 1 again
        first_week = min(week for week, _, _, _ in sessions)
        out.append(f"    routine {routine_name} {{")

        for week in sorted({week for week, _, _, _ in sessions}):
            out.append(f"        week {week - first_week + 1} {{")
            days = {day for w, day, _, _ in sessions if w == week}
            for day in sorted(days, key=WEEKDAYS.index):
                out.append(f"            {day} {{")
                for w, d, session_name, block in sessions:
                    if w == week and d == day:
                        out.append(f'                session "{session_name}" {block}')
                out.append("            }")
            out.append("        }")

        out.append("    }")
        out += [f"    {decl}" for after, decl in decls if after == index + 1]

    out.append("}")
    return "\n".join(out) + "\n"

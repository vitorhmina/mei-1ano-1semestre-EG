"""Transformation: LiftPlan program -> iCalendar (.ics, RFC 5545), the format
that Google Calendar, Apple Calendar and Outlook import.

Every session becomes one event on its date: week 1 starts on the Monday given
by `start`, week w on the Monday w - 1 weeks later, and the routines follow one
another (the calendar order of calendar.py). The events are all-day, or timed
when a start time is given (sessions of the same day are then placed one after
the other).

The event description is a training sheet for the athlete: every statement is
written in words, with the values the volume analysis knows filled in
(`Squat: 4 x 5 @ 105 kg, RPE 7`), conditions kept as instructions
(`If last_rpe > 9.0:` / `Otherwise:`) and branches that can never run left out.

To show that the transformation keeps the meaning of the program, the calendar
also carries the program itself in X-LIFTPLAN-* properties (calendar apps ignore
them). from_ics() rebuilds a LiftPlan program from a calendar, taking each
session's week and day from the event's DATE; the tests check that the rebuilt
program has the same syntax tree and the same volume ranges as the original.
"""
import re
from datetime import date, datetime, time, timedelta, timezone

from .calendar import WEEKDAYS, sessions as routine_sessions
from .cfg import source_text
from .volume import Interval, VolumeAnalysis, join

PRODID = "-//LiftPlan//LiftPlan export//EN"


# ---- the training sheet ----------------------------------------------------
class Recorder(VolumeAnalysis):
    """The volume analysis, also remembering the values seen at each statement
    (joined over every time the statement runs, e.g. in every loop round)."""

    def __init__(self):
        self.seen = {}

    def note(self, tree, **values):
        old = self.seen.get(id(tree))
        self.seen[id(tree)] = values if old is None else {
            k: join(old[k], v) for k, v in values.items()}

    def perform(self, tree, env):
        _, sets_e, reps_e, *opts = tree.children
        values = {"sets": self.value(sets_e, env), "reps": self.value(reps_e, env)}
        for opt in opts:                            # load in its written unit, rpe
            values[opt.data] = self.value(opt.children[0], env)
        self.note(tree, **values)
        return super().perform(tree, env)

    def var_decl(self, tree, env):
        self.note(tree, value=self.value(tree.children[2], env))
        return super().var_decl(tree, env)

    const_decl = var_decl

    def assign(self, tree, env):
        self.note(tree, value=self.value(tree.children[1], env))
        return super().assign(tree, env)

    def rest(self, tree, env):
        self.note(tree, value=self.value(tree.children[0], env))
        return super().rest(tree, env)

    def if_stmt(self, tree, env):
        self.note(tree, cond=self.value(tree.children[0], env))
        return super().if_stmt(tree, env)

    def repeat(self, tree, env):
        self.note(tree, count=self.value(tree.children[0], env))
        return super().repeat(tree, env)

    circuit = repeat


def num(x):
    """A number as a person writes it: 105.0 -> 105, 77.5 -> 77.5."""
    if x in (float("inf"), float("-inf")):
        return "?"
    return f"{round(x, 2):g}"


def show_range(v, unit=""):
    return num(v.lo) + unit if v.lo == v.hi else f"{num(v.lo)}-{num(v.hi)}{unit}"


class Sheet:
    """Writes the statements of a session as lines of a training sheet."""

    def __init__(self, source, seen):
        self.source, self.seen = source, seen

    def text(self, tree):
        return source_text(self.source, tree)

    def show(self, expr, value, unit=""):
        """A value: the number when it is known, else the expression and its range."""
        if isinstance(value, Interval):
            if value.lo == value.hi:
                return num(value.lo) + unit
            return f"{self.text(expr)} ({show_range(value, unit)})"
        return self.text(expr)

    def lines(self, stmts, depth=0):
        out = []
        for s in stmts:
            out += getattr(self, s.data)(s, depth)
        return out

    @staticmethod
    def pad(depth):
        return "    " * depth

    def var_decl(self, s, depth):
        name, _, expr = s.children
        return self._set(name, expr, self.seen.get(id(s), {}).get("value"), depth)

    const_decl = var_decl

    def assign(self, s, depth):
        name, expr = s.children
        return self._set(name, expr, self.seen.get(id(s), {}).get("value"), depth)

    def _set(self, name, expr, value, depth):
        line = f"{self.pad(depth)}{name} = {self.text(expr)}"
        if isinstance(value, Interval) and show_range(value) != self.text(expr):
            line += f"  [{show_range(value)}]"
        return [line]

    def perform(self, s, depth):
        name, sets_e, reps_e, *opts = s.children
        v = self.seen.get(id(s), {})
        line = (f"{self.pad(depth)}{name}: {self.show(sets_e, v.get('sets'))}"
                f" x {self.show(reps_e, v.get('reps'))}")
        for opt in opts:
            expr = opt.children[0]
            if opt.data == "load":
                unit = " " + (str(opt.children[1]) if len(opt.children) > 1 else "kg")
                line += f" @ {self.show(expr, v.get('load'), unit)}"
            else:
                line += f", RPE {self.show(expr, v.get('rpe'))}"
        return [line]

    def rest(self, s, depth):
        expr, *unit = s.children
        unit = " " + (str(unit[0]) if unit else "s")
        return [f"{self.pad(depth)}Rest {self.show(expr, self.seen.get(id(s), {}).get('value'), unit)}"]

    def if_stmt(self, s, depth):
        cond, then_b, *else_b = s.children
        truth = self.seen.get(id(s), {}).get("cond")
        if truth == {True}:                         # the else branch never runs
            return self.lines(then_b.children, depth)
        if truth == {False}:                        # the then branch never runs
            return self.lines(else_b[0].children, depth) if else_b else []
        out = [f"{self.pad(depth)}If {self.text(cond)}:"]
        out += self.lines(then_b.children, depth + 1) or [self.pad(depth + 1) + "(nothing)"]
        if else_b:
            out.append(f"{self.pad(depth)}Otherwise:")
            out += self.lines(else_b[0].children, depth + 1) or [self.pad(depth + 1) + "(nothing)"]
        return out

    def repeat(self, s, depth):
        count, body = s.children
        c = self.seen.get(id(s), {}).get("count")
        if c is not None and c.hi <= 0:            # the body never runs
            return []
        n = self.show(count, c)
        head = f"Repeat {n} times:" if s.data == "repeat" else f"Circuit, {n} rounds:"
        return [self.pad(depth) + head] + self.lines(body.children, depth + 1)

    circuit = repeat


# ---- iCalendar text ----------------------------------------------------------
def escape(text):
    return (text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\n", "\\n"))


def unescape(text):
    return re.sub(r"\\(.)", lambda m: "\n" if m.group(1) in "nN" else m.group(1), text)


def fold(line):
    """RFC 5545 3.1: lines longer than 75 octets continue on the next line,
    which starts with a space. Never splits a UTF-8 character."""
    out, current = [], ""
    for ch in line:
        limit = 75 if not out else 74              # continuation lines start with " "
        if len((current + ch).encode("utf-8")) > limit:
            out.append(current)
            current = ""
        current += ch
    out.append(current)
    return "\r\n ".join(out)


def first_monday(day):
    """The given day if it is a monday, else the next monday."""
    return day + timedelta(days=-day.weekday() % 7)


def session_dates(tree, start):
    """(routine index, SessionRef, date) for every session, in calendar order.
    Routines follow one another: a routine starts on the monday after the last
    week of the previous one."""
    monday = first_monday(start)
    out = []
    routines = [d for d in tree.children[1:] if d.data == "routine_decl"]
    for index, routine in enumerate(routines):
        weeks = 0
        for ref in routine_sessions(routine):
            day = monday + timedelta(weeks=ref.week - 1, days=WEEKDAYS.index(ref.day))
            out.append((index, ref, day))
            weeks = max(weeks, ref.week)
        monday += timedelta(weeks=weeks)
    return out


def raw(source, tree):
    """The exact source text of a node (comments and line breaks included)."""
    return source[tree.meta.start_pos:tree.meta.end_pos]


def slug(text):
    return re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower() or "x"


def to_ics(source, tree, start, at=None, duration=60, stamp=None):
    """The program as an iCalendar file (str, CRLF line ends).

    start     the date of week 1 (moved to the next monday if needed)
    at        start time of the sessions (datetime.time); None: all-day events
    duration  length of a timed session in minutes
    stamp     DTSTAMP (UTC datetime); default: now
    """
    program = str(tree.children[0])
    recorder = Recorder()
    report = recorder.run(tree)
    sheet = Sheet(source, recorder.seen)
    stamp = (stamp or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    start = first_monday(start)

    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{PRODID}", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", f"X-WR-CALNAME:{escape('LiftPlan: ' + program)}",
             f"X-LIFTPLAN-PROGRAM:{escape(program)}", f"X-LIFTPLAN-START:{start:%Y%m%d}"]
    routines = 0
    for d in tree.children[1:]:                     # the declarations, where they are
        if d.data == "routine_decl":
            routines += 1
        else:
            lines.append(f"X-LIFTPLAN-DECL;AFTER={routines}:{escape(raw(source, d))}")

    used = {}                                       # next free start time per day
    for (index, ref, day), vol in zip(session_dates(tree, start), report.sessions):
        uid = (f"{slug(program)}-r{index}-{slug(ref.routine)}-w{ref.week}-{ref.day}"
               f"-{slug(ref.name)}@liftplan")
        header = (f"{program}: {ref.routine}, week {ref.week}, {ref.day.capitalize()}\n"
                  f"Volume: {show_range(vol.volume, ' kg')}\n\n")
        body = "\n".join(sheet.lines(ref.block.children)) or "(no exercises)"
        lines += ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{stamp}"]
        if at is None:
            lines += [f"DTSTART;VALUE=DATE:{day:%Y%m%d}",
                      f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}"]
        else:
            begin = used.get(day, datetime.combine(day, at))
            end = begin + timedelta(minutes=duration)
            used[day] = end
            lines += [f"DTSTART:{begin:%Y%m%dT%H%M%S}", f"DTEND:{end:%Y%m%dT%H%M%S}"]
        lines += [f"SUMMARY:{escape(f'{ref.name} ({ref.routine} - week {ref.week})')}",
                  f"DESCRIPTION:{escape(header + body)}",
                  "CATEGORIES:LiftPlan",
                  f"X-LIFTPLAN-ROUTINE;INDEX={index}:{escape(ref.routine)}",
                  f"X-LIFTPLAN-SESSION:{escape(ref.name)}",
                  f"X-LIFTPLAN-BLOCK:{escape(raw(source, ref.block))}",
                  "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "".join(fold(l) + "\r\n" for l in lines)


# ---- back from a calendar --------------------------------------------------
def read_ics(text):
    """A minimal iCalendar reader: (calendar properties, events), each a list of
    (name, params, value) with the value unescaped."""
    text = re.sub(r"\r?\n[ \t]", "", text)           # unfold
    calendar, events, event = [], [], None
    for line in text.splitlines():
        if not line:
            continue
        head, _, value = line.partition(":")
        name, *params = head.split(";")
        params = dict(p.split("=", 1) for p in params)
        if (name, value) == ("BEGIN", "VEVENT"):
            event = []
        elif (name, value) == ("END", "VEVENT"):
            events.append(event)
            event = None
        else:
            (calendar if event is None else event).append((name, params, unescape(value)))
    return calendar, events


def _date(value):
    return datetime.strptime(value[:8], "%Y%m%d").date()


def from_ics(text):
    """Rebuild a LiftPlan program from a calendar made by to_ics(). Each
    session's week and day come from the event's date, not from a copy of them."""
    calendar, events = read_ics(text)
    props = {name: value for name, _, value in calendar}
    start = _date(props["X-LIFTPLAN-START"])
    decls = [(int(params["AFTER"]), value) for name, params, value in calendar
             if name == "X-LIFTPLAN-DECL"]

    routines = {}                                   # index -> (name, [(week, day, session, block)])
    for event in events:
        p = {name: (params, value) for name, params, value in event}
        params, rname = p["X-LIFTPLAN-ROUTINE"]
        day = _date(p["DTSTART"][1])
        week = (day - start).days // 7 + 1          # counted over the whole calendar
        routines.setdefault(int(params["INDEX"]), (rname, []))[1].append(
            (week, WEEKDAYS[day.weekday()], p["X-LIFTPLAN-SESSION"][1], p["X-LIFTPLAN-BLOCK"][1]))

    out = [f"program {props['X-LIFTPLAN-PROGRAM']} {{"]
    out += [f"    {d}" for after, d in decls if after == 0]
    for index in sorted(routines):
        rname, sess = routines[index]
        first = min(w for w, *_ in sess)            # the routine's week 1
        out.append(f"    routine {rname} {{")
        for week in sorted({w for w, *_ in sess}):
            out.append(f"        week {week - first + 1} {{")
            days = sorted({d for w, d, *_ in sess if w == week}, key=WEEKDAYS.index)
            for day in days:
                out.append(f"            {day} {{")
                out += [f'                session "{name}" {block}'
                        for w, d, name, block in sess if (w, d) == (week, day)]
                out.append("            }")
            out.append("        }")
        out.append("    }")
        out += [f"    {d}" for after, d in decls if after == index + 1]
    out.append("}")
    return "\n".join(out) + "\n"

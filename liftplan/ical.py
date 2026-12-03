"""Transformation: LiftPlan program -> iCalendar (.ics, RFC 5545), the format
that Google Calendar, Apple Calendar and Outlook import.

Every session becomes one event on its date: week 1 starts on the Monday given
by `start`, week w on the Monday w - 1 weeks later, and the routines follow one
another (the calendar order of calendar.py). The events are all-day, or timed
when a start time is given (sessions of the same day are then placed one after
the other).

The event title is the session and its week ("Chest & Triceps (week 1)"); the
description is a training sheet in plain words, with the values the volume
analysis knows filled in ("Bench Press: 4 × 8 @ 60 kg (RPE 8)"), the program's
rules as directions ("If the last set was RPE 7 or less: add 2.5 kg to your
bench weight"), branches that can never run left out, and the session volume.

To show that the transformation keeps the meaning of the program, the calendar
also carries the program itself in X-LIFTPLAN-* properties (calendar apps ignore
them). from_ics() rebuilds a LiftPlan program from a calendar, taking each
session's week and day from the event's DATE; the tests check that the rebuilt
program has the same syntax tree and the same volume ranges as the original.
"""
import math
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
    return num(v.lo) + unit if v.lo == v.hi else f"{num(v.lo)}–{num(v.hi)}{unit}"


def thousands(v, unit=""):
    """A volume for the athlete: 3420.0 -> 3,420 kg; a range as 3,480-3,560 kg."""
    def one(x):
        if x in (float("inf"), float("-inf")) or x != round(x):
            return num(x)
        return f"{int(x):,}"
    return one(v.lo) + unit if v.lo == v.hi else f"{one(v.lo)}–{one(v.hi)}{unit}"


def words(name):
    """An identifier in words: InclineDbPress -> Incline Db Press, back_off -> back off."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(name)).replace("_", " ")


def sentence(text):
    return text[:1].upper() + text[1:]


# how a comparison reads, with the number on the right (last_rpe <= 7, ...)
RPE_WORDS = {"<": "less than RPE {}", "<=": "RPE {} or less", ">": "more than RPE {}",
             ">=": "RPE {} or more", "==": "RPE {}", "!=": "not RPE {}"}
CMP_WORDS = {"<": "below {}", "<=": "{} or less", ">": "above {}", ">=": "{} or more",
             "==": "exactly {}", "!=": "not {}"}
FLIP = {"<": ">", "<=": ">=", ">": "<", ">=": "<=", "==": "==", "!=": "!="}
SYMBOL = {"+": "+", "-": "−", "*": "×", "/": "÷"}
INDENT = "   "


class Sheet:
    """Writes the statements of a session as workout directions: exercises,
    rests, rounds and the program's rules in plain words, with the values the
    volume analysis knows filled in."""

    def __init__(self, source, seen, tree):
        self.source, self.seen = source, seen
        # variables used as a load are "weights" for the athlete
        self.weights = {str(v.children[0]) for load in tree.find_data("load")
                        for v in load.find_data("var")}

    def lines(self, stmts):
        out = []
        for s in stmts:
            out += getattr(self, s.data)(s)
        return out

    def nested(self, stmts):
        return [INDENT + line for line in self.lines(stmts)] or [INDENT + "(nothing)"]

    # ---- values and expressions in words ---------------------------------
    def label(self, name):
        """How the athlete calls a variable: bench -> bench weight."""
        text = words(name).lower()
        if str(name) in self.weights and not re.search(r"weight|load", text):
            text += " weight"
        return text

    def show(self, expr, value, unit=""):
        """The number (or range) when it is known, else the expression in words."""
        if isinstance(value, Interval) and math.isfinite(value.lo) and math.isfinite(value.hi):
            return show_range(value, unit)
        return self.say(expr) + unit

    def say(self, e):
        d = e.data
        if d in ("int_lit", "float_lit"):
            return num(float(e.children[0]))
        if d == "str_lit":
            return str(e.children[0]).strip('"')
        if d in ("true", "false"):
            return "yes" if d == "true" else "no"
        if d == "var":
            name = str(e.children[0])
            return "the last set's RPE" if name == "last_rpe" else self.label(name)
        if d in ("plus", "minus", "times", "divide"):
            a, op, b = e.children
            return f"{self.say(a)} {SYMBOL[str(op)]} {self.say(b)}"
        if d == "neg":
            return "-" + self.say(e.children[1])
        if d == "not_":
            return "not " + self.say(e.children[0])
        if d in ("and_", "or_"):
            return f" {d[:-1]} ".join(self.say(c) for c in e.children)
        if d == "rel":
            return self.compare(*e.children)
        return source_text(self.source, e)

    def compare(self, a, op, b):
        op = str(op)
        if a.data in ("int_lit", "float_lit") and b.data == "var":   # 7 >= last_rpe
            a, b, op = b, a, FLIP[op]
        if a.data == "var" and str(a.children[0]) == "last_rpe":
            return "the last set was " + RPE_WORDS[op].format(self.say(b))
        return f"{self.say(a)} is " + CMP_WORDS[op].format(self.say(b))

    # ---- statements --------------------------------------------------------
    def var_decl(self, s):
        name, _, expr = s.children
        return self._set(name, expr, self.seen.get(id(s), {}).get("value"))

    const_decl = var_decl

    def assign(self, s):
        name, expr = s.children
        return self._set(name, expr, self.seen.get(id(s), {}).get("value"))

    def _set(self, name, expr, value):
        label = self.label(name)
        if str(name) in self.weights:
            after = f" (now {show_range(value, ' kg')})" if isinstance(value, Interval) else ""
            if (expr.data in ("plus", "minus") and expr.children[0].data == "var"
                    and str(expr.children[0].children[0]) == str(name)
                    and expr.children[2].data in ("int_lit", "float_lit")):
                step = num(float(expr.children[2].children[0]))
                if expr.data == "plus":
                    return [f"Add {step} kg to your {label}{after}"]
                return [f"Take {step} kg off your {label}{after}"]
            return [f"{sentence(label)}: {self.show(expr, value, ' kg')}"]
        if isinstance(value, frozenset) and len(value) == 1:
            return [f"{sentence(label)}: {'yes' if True in value else 'no'}"]
        return [f"{sentence(label)}: {self.show(expr, value)}"]

    def perform(self, s):
        name, sets_e, reps_e, *opts = s.children
        v = self.seen.get(id(s), {})
        sets = v.get("sets")
        if isinstance(sets, Interval) and sets.lo == sets.hi == 1:
            line = f"{words(name)}: {self.show(reps_e, v.get('reps'))} reps"
        else:
            line = (f"{words(name)}: {self.show(sets_e, sets)} × "
                    f"{self.show(reps_e, v.get('reps'))}")
        for opt in opts:
            expr = opt.children[0]
            if opt.data == "load":
                unit = " " + (str(opt.children[1]) if len(opt.children) > 1 else "kg")
                line += f" @ {self.show(expr, v.get('load'), unit)}"
            else:
                line += f" (RPE {self.show(expr, v.get('rpe'))})"
        return [line]

    def rest(self, s):
        expr, *unit = s.children
        unit = " " + (str(unit[0]) if unit else "s")
        return [f"Rest {self.show(expr, self.seen.get(id(s), {}).get('value'), unit)}"]

    def if_stmt(self, s):
        cond, then_b, *else_b = s.children
        truth = self.seen.get(id(s), {}).get("cond")
        if truth == {True}:                         # the else branch never runs
            return self.lines(then_b.children)
        if truth == {False}:                        # the then branch never runs
            return self.lines(else_b[0].children) if else_b else []
        head = f"If {self.say(cond)}"
        then = self.lines(then_b.children)
        if not else_b and len(then) == 1:           # a one-line rule
            return [f"{head}: {then[0][:1].lower()}{then[0][1:]}"]
        out = [head + ":"] + self.nested(then_b.children)
        if else_b:
            out += ["Otherwise:"] + self.nested(else_b[0].children)
        return out

    def repeat(self, s):
        count, body = s.children
        c = self.seen.get(id(s), {}).get("count")
        if c is not None and c.hi <= 0:            # the body never runs
            return []
        n = self.show(count, c)
        head = f"Repeat {n} times:" if s.data == "repeat" else f"Circuit, {n} rounds:"
        return [head] + self.nested(body.children)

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
    sheet = Sheet(source, recorder.seen, tree)
    several = len({s.routine for s in report.sessions}) > 1
    stamp = (stamp or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    start = first_monday(start)

    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{PRODID}", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", f"X-WR-CALNAME:{escape(words(program))}",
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
        body = "\n".join(sheet.lines(ref.block.children)) or "No exercises"
        if any(ref.block.find_data("load")):
            body += f"\n\nTotal volume: {thousands(vol.volume, ' kg')}"
        elif any(ref.block.find_data("perform")):  # bodyweight only: the volume is reps
            body += f"\n\nTotal: {thousands(vol.volume, ' reps')}"
        week = f"{ref.routine}, week {ref.week}" if several else f"week {ref.week}"
        lines += ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{stamp}"]
        if at is None:
            lines += [f"DTSTART;VALUE=DATE:{day:%Y%m%d}",
                      f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}"]
        else:
            begin = used.get(day, datetime.combine(day, at))
            end = begin + timedelta(minutes=duration)
            used[day] = end
            lines += [f"DTSTART:{begin:%Y%m%dT%H%M%S}", f"DTEND:{end:%Y%m%dT%H%M%S}"]
        lines += [f"SUMMARY:{escape(f'{ref.name} ({week})')}",
                  f"DESCRIPTION:{escape(body)}",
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

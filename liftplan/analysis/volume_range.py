"""Volume range analysis.

For every session, week and the whole program we want an interval [min, max]
that the real training volume is guaranteed to fall in, whatever happens on
the day (how hard the sets feel, how tired the athlete is).

The idea is abstract interpretation: we run the program once, in calendar
order, but with intervals instead of numbers. A number becomes [lo, hi], a
bool becomes the set of values it can take ({True}, {False} or both). The
run itself goes over the control-flow graph (dataflow.py); this module has
the abstract values and the rules:

- an `if` whose condition we can decide only runs that branch; otherwise we
  run both and join the results
- a loop is unrolled; if the count is a range [a, b], every count from a to
  b is a way out of the loop, so we join those
- the builtins are unknown but bounded: last_rpe in [1, 10], fatigue in [0, 10]

The answer is always safe (no real run falls outside it) but can be wider
than the true range, because each variable is tracked on its own.
"""
import math
from dataclasses import dataclass

from ..language.checker import MASS_UNITS

INF = math.inf

# Loops with more iterations than this aren't unrolled (see widened_loop).
LIMIT = 1000

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def sessions_in_order(routine):
    """(routine, week, day, name, block) for each session of a routine, in
    calendar order: weeks by number, days Monday to Sunday, and the sessions
    of a day as they're written."""
    routine_name, *weeks = routine.children
    for week in sorted(weeks, key=lambda week: int(week.children[0])):
        week_number, *days = week.children
        for day in sorted(days, key=lambda day: WEEKDAYS.index(str(day.children[0]))):
            day_name, *sessions = day.children
            for session in sessions:
                session_name, block = session.children
                yield (str(routine_name), int(week_number), str(day_name),
                       str(session_name).strip('"'), block)


def _mul(a, b):
    # 0 * inf would be nan in Python; for us zero sets of anything is zero
    if a == 0 or b == 0:
        return 0
    return a * b


@dataclass(frozen=True)
class Interval:
    lo: float
    hi: float
    integer: bool = False       # does it come from an int expression?

    @staticmethod
    def point(value, integer=False):
        return Interval(value, value, integer)

    def __add__(self, other):
        return Interval(self.lo + other.lo, self.hi + other.hi, self.integer and other.integer)

    def __sub__(self, other):
        return Interval(self.lo - other.hi, self.hi - other.lo, self.integer and other.integer)

    def __neg__(self):
        return Interval(-self.hi, -self.lo, self.integer)

    def __mul__(self, other):
        # with negative numbers any corner can be the smallest or the biggest
        corners = [_mul(x, y) for x in (self.lo, self.hi) for y in (other.lo, other.hi)]
        return Interval(min(corners), max(corners), self.integer and other.integer)

    def __truediv__(self, other):
        integer = self.integer and other.integer
        if other.lo <= 0 <= other.hi:
            # we might be dividing by zero: the result could be anything
            return Interval(-INF, INF, integer)

        corners = [x / y for x in (self.lo, self.hi) for y in (other.lo, other.hi)]
        if any(math.isnan(c) for c in corners):     # inf / inf
            return Interval(-INF, INF, integer)

        lo, hi = min(corners), max(corners)
        if integer:                                 # int division rounds down
            if math.isfinite(lo):
                lo = math.floor(lo)
            if math.isfinite(hi):
                hi = math.floor(hi)
        return Interval(lo, hi, integer)

    def join(self, other):
        """The smallest interval that contains both."""
        return Interval(min(self.lo, other.lo), max(self.hi, other.hi),
                        self.integer and other.integer)

    def __str__(self):
        return f"[{fmt(self.lo, self.integer)}, {fmt(self.hi, self.integer)}]"


def fmt(x, integer=False):
    if math.isinf(x):
        return "inf" if x > 0 else "-inf"
    if integer:
        return f"{x:.0f}"
    return f"{x:.1f}"


ZERO = Interval.point(0)
BOTH = frozenset({True, False})

# "could be anything" for each type; strings aren't tracked at all
TOP = {"int": Interval(-INF, INF, True), "float": Interval(-INF, INF),
       "bool": BOTH, "string": None}

BUILTINS = {"last_rpe": ("float", Interval(1.0, 10.0)),
            "fatigue": ("int", Interval(0, 10, True))}


def join(a, b):
    """Join two abstract values of the same type."""
    if isinstance(a, Interval):
        return a.join(b)
    if isinstance(a, frozenset):
        return a | b
    return None


def coerce(typ, value):
    """A value stored in a variable takes the variable's type (an int stored
    in a float variable becomes a float)."""
    if isinstance(value, Interval):
        return Interval(value.lo, value.hi, typ == "int")
    return value


class Env:
    """The abstract state: a stack of scopes, each mapping a name to
    (type, abstract value)."""

    def __init__(self, scopes):
        self.scopes = scopes

    def copy(self):
        return Env([dict(scope) for scope in self.scopes])

    def join(self, other):
        """Merge two states that have the same variables (e.g. after the two
        branches of an if)."""
        scopes = []
        for mine, theirs in zip(self.scopes, other.scopes):
            merged = {}
            for name, (typ, value) in mine.items():
                merged[name] = (typ, join(value, theirs[name][1]))
            scopes.append(merged)
        return Env(scopes)

    def lookup(self, name):
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        raise KeyError(name)        # can't happen, the checker already caught it

    def declare(self, name, typ, value):
        self.scopes[-1][name] = (typ, coerce(typ, value))

    def assign(self, name, value):
        for scope in reversed(self.scopes):
            if name in scope:
                typ = scope[name][0]
                scope[name] = (typ, coerce(typ, value))
                return


@dataclass
class SessionVolume:
    routine: str
    week: int
    day: str
    name: str
    volume: Interval

    @property
    def title(self):
        return f'{self.routine} / week {self.week} / {self.day} / "{self.name}"'


@dataclass
class VolumeReport:
    sessions: list              # SessionVolume, in calendar order

    def weeks(self):
        """{(routine, week): volume of that week}"""
        totals = {}
        for session in self.sessions:
            key = (session.routine, session.week)
            totals[key] = totals.get(key, ZERO) + session.volume
        return totals

    @property
    def total(self):
        return sum((session.volume for session in self.sessions), ZERO)


class VolumeAnalysis:
    """The same rules, applied by walking the syntax tree instead of the
    graph. The training sheet uses this one: it rewrites every if and loop
    as text, so it needs to know which statements make up each branch and
    each loop body, and the tree gives that directly. The tests check that
    both give the same volumes.

    Statement methods update the Env in place and return the volume they add.
    Expression methods are prefixed with e_ (so `true`, `var`, ... don't
    clash with statement names) and return an abstract value.
    """

    def run(self, tree):
        """Run the whole program: the global declarations as they come, and the
        sessions in calendar order, so a global variable changed on Monday is
        seen on Thursday."""
        env = Env([dict(BUILTINS), {}])
        sessions = []
        for decl in tree.children[1:]:          # children[0] is the program name
            if decl.data in ("var_decl", "const_decl"):
                self.stmt(decl, env)
            elif decl.data == "routine_decl":
                for routine, week, day, name, block in sessions_in_order(decl):
                    volume = self.block(block, env)
                    sessions.append(SessionVolume(routine, week, day, name, volume))
        return VolumeReport(sessions)

    # --- statements ---

    def stmt(self, tree, env):
        method = getattr(self, tree.data)
        return method(tree, env)

    def block(self, tree, env):
        env.scopes.append({})
        volume = ZERO
        for stmt in tree.children:
            volume = volume + self.stmt(stmt, env)
        env.scopes.pop()
        return volume

    def var_decl(self, tree, env):
        name, typ, expr = tree.children
        env.declare(str(name), str(typ), self.value(expr, env))
        return ZERO

    const_decl = var_decl

    def assign(self, tree, env):
        name, expr = tree.children
        env.assign(str(name), self.value(expr, env))
        return ZERO

    def perform(self, tree, env):
        _exercise, sets_expr, reps_expr, *options = tree.children
        load = Interval.point(1)                # bodyweight counts as 1
        for option in options:
            if option.data == "load":
                expr, *unit = option.children
                load = self.value(expr, env)
                if unit and str(unit[0]) in MASS_UNITS:
                    load = load * Interval.point(MASS_UNITS[str(unit[0])])
        sets = self.value(sets_expr, env)
        reps = self.value(reps_expr, env)
        return sets * reps * load

    def rest(self, tree, env):
        return ZERO

    def if_stmt(self, tree, env):
        cond, then_block, *else_block = tree.children
        truth = self.value(cond, env)

        if truth == {True}:
            return self.block(then_block, env)
        if truth == {False}:
            if else_block:
                return self.block(else_block[0], env)
            return ZERO

        # Could go either way: run each branch on its own copy of the state,
        # then merge the two states and the two volumes.
        other_env = env.copy()
        then_volume = self.block(then_block, env)
        if else_block:
            else_volume = self.block(else_block[0], other_env)
        else:
            else_volume = ZERO
        env.scopes = env.join(other_env).scopes
        return then_volume.join(else_volume)

    def repeat(self, tree, env):
        count_expr, body = tree.children
        count = self.value(count_expr, env)

        # a count of zero or less just means the body never runs
        fewest = max(0, math.ceil(count.lo))
        most = max(0, count.hi)
        if most > LIMIT:
            return self.widened_loop(body, env, Interval(fewest, most, True))
        most = int(most)
        fewest = min(fewest, most)

        # Run the body `most` times. The loop can stop after any number of
        # rounds between `fewest` and `most`, so the state and volume at the
        # end are the join over all of those stopping points.
        end_env = None
        end_volume = None
        if fewest == 0:
            end_env = env.copy()
            end_volume = ZERO

        volume_so_far = ZERO
        for round_number in range(1, most + 1):
            volume_so_far = volume_so_far + self.block(body, env)
            if round_number < fewest:
                continue
            if end_env is None:
                end_env = env.copy()
                end_volume = volume_so_far
            else:
                end_env = end_env.join(env)
                end_volume = end_volume.join(volume_so_far)

        env.scopes = end_env.scopes
        return end_volume

    circuit = repeat

    def widened_loop(self, body, env, count):
        """Too many rounds to unroll. Anything the body assigns could end up
        with any value, so we forget what we knew about it, before and after
        running the body once."""
        assigned = {str(a.children[0]) for a in body.find_data("assign")}

        def forget_assigned():
            for name in assigned:
                typ = env.lookup(name)[0]
                env.assign(name, TOP[typ])

        forget_assigned()
        one_round = self.block(body, env)
        forget_assigned()
        return count * one_round

    # --- expressions ---

    def value(self, tree, env):
        method = getattr(self, "e_" + tree.data)
        return method(tree, env)

    def e_int_lit(self, tree, env):
        return Interval.point(int(tree.children[0]), integer=True)

    def e_float_lit(self, tree, env):
        return Interval.point(float(tree.children[0]))

    def e_str_lit(self, tree, env):
        return None

    def e_true(self, tree, env):
        return frozenset({True})

    def e_false(self, tree, env):
        return frozenset({False})

    def e_var(self, tree, env):
        _typ, value = env.lookup(str(tree.children[0]))
        return value

    def _operands(self, tree, env):
        left, _operator, right = tree.children
        return self.value(left, env), self.value(right, env)

    def e_plus(self, tree, env):
        a, b = self._operands(tree, env)
        return a + b

    def e_minus(self, tree, env):
        a, b = self._operands(tree, env)
        return a - b

    def e_times(self, tree, env):
        a, b = self._operands(tree, env)
        return a * b

    def e_divide(self, tree, env):
        a, b = self._operands(tree, env)
        return a / b

    def e_neg(self, tree, env):
        return -self.value(tree.children[1], env)

    def e_rel(self, tree, env):
        left, op, right = tree.children
        return compare(str(op), self.value(left, env), self.value(right, env))

    def e_not_(self, tree, env):
        values = self.value(tree.children[0], env)
        return frozenset(not v for v in values)

    def e_and_(self, tree, env):
        left, right = (self.value(child, env) for child in tree.children)
        return frozenset(x and y for x in left for y in right)

    def e_or_(self, tree, env):
        left, right = (self.value(child, env) for child in tree.children)
        return frozenset(x or y for x in left for y in right)


def compare(op, a, b):
    """The truth values that `a op b` can have."""
    if op == "!=":
        return frozenset(not v for v in compare("==", a, b))
    # turn > and >= around so we only have to handle < and <=
    if op == ">":
        return compare("<", b, a)
    if op == ">=":
        return compare("<=", b, a)

    if isinstance(a, Interval) and isinstance(b, Interval):
        if op == "<":
            can_be_true = a.lo < b.hi
            can_be_false = a.hi >= b.lo
        elif op == "<=":
            can_be_true = a.lo <= b.hi
            can_be_false = a.hi > b.lo
        else:  # ==
            can_be_true = a.lo <= b.hi and b.lo <= a.hi
            # only certainly equal if both are the same single number
            can_be_false = not (a.lo == a.hi == b.lo == b.hi)
        result = set()
        if can_be_true:
            result.add(True)
        if can_be_false:
            result.add(False)
        return frozenset(result)

    if isinstance(a, frozenset) and isinstance(b, frozenset):   # bool == bool
        return frozenset(x == y for x in a for y in b)

    return BOTH                 # strings aren't tracked, so we can't tell


def volume_ranges(tree, source=""):
    """VolumeReport of a parsed program that has passed the checker,
    worked out on its control-flow graph (see dataflow.py). The source is
    only used for the labels of the graph, so it can be left out."""
    # imported here because dataflow.py builds on this module
    from ..flow_graph.control_flow import build_control_flow_graph
    from .dataflow import GraphRun

    graph = build_control_flow_graph(source, tree)
    run = GraphRun(graph, tree).run()
    sessions = [SessionVolume(s.routine, s.week, s.day, s.name, run.session_volumes.get(s.exit, ZERO))
                for s in graph.sessions]
    return VolumeReport(sessions)


def report_table(report):
    """The session, week and program volumes as a text table."""
    rows = [(session.title, session.volume) for session in report.sessions]
    for (routine, week), volume in report.weeks().items():
        rows.append((f"{routine} / week {week} (total)", volume))
    rows.append(("whole program", report.total))

    width = max(len(title) for title, _ in rows)
    lines = [f"{'':{width}}  {'min':>10}  {'max':>10}"]
    for i, (title, volume) in enumerate(rows):
        # blank line before the week totals and before the program total
        if i == len(report.sessions) or i == len(rows) - 1:
            lines.append("")
        lines.append(f"{title:{width}}  {fmt(volume.lo):>10}  {fmt(volume.hi):>10}")
    return "\n".join(lines)

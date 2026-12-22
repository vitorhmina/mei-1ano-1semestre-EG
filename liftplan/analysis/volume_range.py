"""Volume range: the [min, max] volume of every session, week and program,
whatever happens on the day (how hard the sets feel, how tired you are).

We run the program with ranges instead of numbers: a number becomes
[lo, hi], a bool the values it could have ({True}, {False} or both).
last_rpe is somewhere in [1, 10] and fatigue in [0, 10]. When an if could
go either way, both branches run and their results are merged.

The walk over the control-flow graph is in graph_walk.py; this file has the
values and the rules. The answer never misses a real run, but it can be a
little wider than needed.

The theory behind it (report, section 7.1): this is *abstract interpretation*.
Instead of the real values (one number per variable) we compute with abstract
ones (a range that contains every number the variable could have). Each
operation has an abstract version that is *sound*: if x is in [a, b] and y in
[c, d], then x + y is certainly in [a + c, b + d]. Because every step keeps
that promise, the final interval contains the volume of every real run. The
price is precision: we lose relations between variables (we know x and y
separately, not that x + y == 10), so the interval can be wider than the
true one, never narrower.

The abstract values form a lattice: TOP below is "could be anything" (the
top), `join` gives the least upper bound (the smallest interval that contains
both), which is what we need where two paths meet.
"""
import math
from dataclasses import dataclass, field

from .. import ast
from ..checker import MASS_UNITS, elaborate

INF = math.inf

# Loops with more iterations than this aren't unrolled (see widened_loop).
# Unrolling makes the result exact for loops, but costs one pass per round,
# so a silly `repeat 1000000 times` would hang the editor; past this limit we
# trade precision for speed.
LIMIT = 1000


def _mul(a, b):
    # 0 * inf would be nan in Python; for us zero sets of anything is zero
    if a == 0 or b == 0:
        return 0
    return a * b


@dataclass(frozen=True)
class Interval:
    """Every number from lo to hi."""
    lo: float
    hi: float
    integer: bool = False       # does it come from an int expression?

    @staticmethod
    def point(value, integer=False):
        """An interval with a single number in it."""
        return Interval(value, value, integer)

    def __add__(self, other):
        """[1, 2] + [10, 20] = [11, 22]"""
        return Interval(self.lo + other.lo, self.hi + other.hi, self.integer and other.integer)

    def __sub__(self, other):
        """[10, 20] - [1, 2] = [8, 19]"""
        return Interval(self.lo - other.hi, self.hi - other.lo, self.integer and other.integer)

    def __neg__(self):
        """-[1, 2] = [-2, -1]"""
        return Interval(-self.hi, -self.lo, self.integer)

    def __mul__(self, other):
        """[1, 2] * [10, 20] = [10, 40]"""
        # with negative numbers any corner can be the smallest or the biggest
        corners = [_mul(x, y) for x in (self.lo, self.hi) for y in (other.lo, other.hi)]
        return Interval(min(corners), max(corners), self.integer and other.integer)

    def __truediv__(self, other):
        """[10, 20] / [1, 2] = [5, 20], watching out for a zero in the divisor."""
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
        # e.g. [60, 60] join [62.5, 62.5] = [60, 62.5]: after an if that may or may
        # not add 2.5 kg, the weight is "somewhere between 60 and 62.5"
        return Interval(min(self.lo, other.lo), max(self.hi, other.hi),
                        self.integer and other.integer)

    def __str__(self):
        return f"[{fmt(self.lo, self.integer)}, {fmt(self.hi, self.integer)}]"


def fmt(x, integer=False):
    """A number as text: ints whole, floats with one decimal."""
    if math.isinf(x):
        return "inf" if x > 0 else "-inf"
    if integer:
        return f"{x:.0f}"
    return f"{x:.1f}"


ZERO = Interval.point(0)
# booleans are abstracted as the *set* of values they can have (the powerset
# domain): {True} = always true, {False} = always false, BOTH = we can't tell.
# This is what the dead-code analysis reads: an if whose condition is {False}
# never runs its then-branch.
BOTH = frozenset({True, False})

# "could be anything" for each type; strings aren't tracked at all
TOP = {"int": Interval(-INF, INF, True), "float": Interval(-INF, INF),
       "bool": BOTH, "string": None}

# The two values only the athlete knows on the day. We can't know them, but
# we know their scales, and that is the assumption the whole analysis rests
# on: change these bounds and the intervals change too (report, 7.1).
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
        """A separate copy, to try one branch without affecting the other."""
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
        """(type, value) of a name, looking from the innermost block outwards."""
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        raise KeyError(name)        # can't happen, the checker already caught it

    def declare(self, name, typ, value):
        """Create a variable in the current block."""
        self.scopes[-1][name] = (typ, coerce(typ, value))

    def assign(self, name, value):
        """Change a variable that already exists."""
        for scope in reversed(self.scopes):
            if name in scope:
                typ = scope[name][0]
                scope[name] = (typ, coerce(typ, value))
                return


@dataclass
class SessionVolume:
    """The volume range of one session."""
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
    """The volume ranges of the whole program."""
    sessions: list              # SessionVolume, in calendar order
    # id(AST node) -> its value or volume, from the CFG walk (GraphRun.seen);
    # empty when the report comes from the AST walk. Not compared: two reports
    # are equal when their volumes are (the ids differ from one parse to another)
    values: dict = field(default_factory=dict, compare=False, repr=False)

    def weeks(self):
        """{(routine, week): volume of that week}"""
        totals = {}
        for session in self.sessions:
            key = (session.routine, session.week)
            totals[key] = totals.get(key, ZERO) + session.volume
        return totals

    @property
    def total(self):
        """The volume of the whole program."""
        return sum((session.volume for session in self.sessions), ZERO)


class VolumeAnalysis:
    """The same rules, walking the AST instead of the graph. The training
    sheet uses this one, because it writes each if and loop out as text and
    the AST keeps them whole.

    Statements (If, Repeat, ...) update env and return the volume they add;
    expressions (e_Binary, ...) return their range.
    """

    def run(self, program):
        """Run the whole program: the global declarations as they come, and the
        sessions in calendar order, so a global variable changed on Monday is
        seen on Thursday."""
        program = elaborate(program)
        env = Env([dict(BUILTINS), {}])
        sessions = []
        for decl in program.decls:
            if isinstance(decl, ast.VarDecl):
                self.stmt(decl, env)
            elif isinstance(decl, ast.Routine):
                for week, day, session in ast.sessions_in_order(decl):
                    volume = self.Block(session.body, env)
                    sessions.append(SessionVolume(decl.name, week, day, session.name, volume))
        return VolumeReport(sessions)

    # --- statements ---

    def stmt(self, stmt, env):
        """Run a statement, using the method named after it."""
        return getattr(self, type(stmt).__name__)(stmt, env)

    def Block(self, block, env):
        """Run the statements in order and add up their volume."""
        env.scopes.append({})
        volume = ZERO
        for stmt in block.stmts:
            volume = volume + self.stmt(stmt, env)
        env.scopes.pop()
        return volume

    def VarDecl(self, decl, env):
        """Create the variable."""
        env.declare(decl.name, decl.type, self.value(decl.value, env))
        return ZERO

    def Assign(self, assign, env):
        """Change the variable."""
        env.assign(assign.name, self.value(assign.value, env))
        return ZERO

    def Perform(self, perform, env):
        """The volume of a `do`: sets * reps * load, in kg."""
        load = Interval.point(1)                # bodyweight counts as 1
        if perform.load is not None:
            load = self.value(perform.load.value, env)
            if perform.load.unit in MASS_UNITS:
                load = load * Interval.point(MASS_UNITS[perform.load.unit])
        sets = self.value(perform.sets, env)
        reps = self.value(perform.reps, env)
        return sets * reps * load

    def Rest(self, rest, env):
        """Resting adds no volume."""
        return ZERO

    def If(self, stmt, env):
        """Run the branch that applies, or both if we can't tell which."""
        truth = self.value(stmt.cond, env)

        if truth == {True}:
            return self.Block(stmt.then, env)
        if truth == {False}:
            if stmt.otherwise is not None:
                return self.Block(stmt.otherwise, env)
            return ZERO

        # Could go either way: run each branch on its own copy of the state,
        # then merge the two states and the two volumes.
        other_env = env.copy()
        then_volume = self.Block(stmt.then, env)
        if stmt.otherwise is not None:
            else_volume = self.Block(stmt.otherwise, other_env)
        else:
            else_volume = ZERO
        env.scopes = env.join(other_env).scopes
        return then_volume.join(else_volume)

    def Repeat(self, loop, env):
        """Run the body round by round and add up the volume."""
        count = self.value(loop_count(loop), env)
        body = loop.body

        # a count of zero or less just means the body never runs
        fewest = max(0, math.ceil(count.lo))
        most = max(0, count.hi)
        if most > LIMIT:
            return self.widened_loop(body, env, Interval(fewest, most, True))
        most = int(most)
        fewest = min(fewest, most)

        # Run the body `most` times. The loop may stop anywhere from `fewest`
        # rounds on, so we merge what we have at each of those points.
        end_env = None
        end_volume = None
        if fewest == 0:
            end_env = env.copy()
            end_volume = ZERO

        volume_so_far = ZERO
        for round_number in range(1, most + 1):
            volume_so_far = volume_so_far + self.Block(body, env)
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

    Circuit = Repeat

    def widened_loop(self, body, env, count):
        """Too many rounds to unroll. Anything the body assigns could end up
        with any value, so we forget what we knew about it, before and after
        running the body once."""
        # This is a (very blunt) *widening*: jumping straight to TOP for the
        # variables that change guarantees we are done after one round, at the
        # cost of precision. Variables the loop doesn't touch keep their range.
        assigned = {a.name for a in ast.find_all(body, ast.Assign)}

        def forget_assigned():
            for name in assigned:
                typ = env.lookup(name)[0]
                env.assign(name, TOP[typ])

        forget_assigned()
        one_round = self.Block(body, env)
        forget_assigned()
        return count * one_round

    # --- expressions ---

    def value(self, expr, env):
        """Work out an expression, using the method named after it."""
        return getattr(self, "e_" + type(expr).__name__)(expr, env)

    def e_IntLit(self, lit, env):
        return Interval.point(lit.value, integer=True)

    def e_FloatLit(self, lit, env):
        return Interval.point(lit.value)

    def e_StrLit(self, lit, env):
        """Text doesn't affect the volume, so we don't track it."""
        return None

    def e_BoolLit(self, lit, env):
        return frozenset({lit.value})

    def e_Name(self, name, env):
        """The current value of a variable."""
        _typ, value = env.lookup(name.name)
        return value

    def e_Binary(self, expr, env):
        """Work out both sides, then apply the operator."""
        a = self.value(expr.left, env)
        b = self.value(expr.right, env)
        op = expr.op
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op == "/":
            return a / b
        if op == "and":
            return frozenset(x and y for x in a for y in b)
        if op == "or":
            return frozenset(x or y for x in a for y in b)
        return compare(op, a, b)

    def e_Unary(self, expr, env):
        """`not x` or `-x`"""
        value = self.value(expr.operand, env)
        if expr.op == "not":
            return frozenset(not v for v in value)
        return -value


def loop_count(loop):
    """How many times a Repeat or Circuit goes round (the expression)."""
    return loop.count if isinstance(loop, ast.Repeat) else loop.rounds


def compare(op, a, b):
    """The truth values that `a op b` can have."""
    if op == "!=":
        return frozenset(not v for v in compare("==", a, b))
    # turn > and >= around so we only have to handle < and <=
    if op == ">":
        return compare("<", b, a)
    if op == ">=":
        return compare("<=", b, a)

    # a < b *can* be true if some a is below some b: the smallest a below the
    # biggest b. It *can* be false if some a is at or above some b. If both can
    # happen the answer is BOTH and the if may go either way.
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


def volume_ranges(program):
    """The volume report of a valid program (source text or AST), worked
    out on its control-flow graph."""
    # imported here because graph_walk.py builds on this module
    from ..intermediate_representations.control_flow import build_control_flow_graph
    from .graph_walk import GraphRun

    graph = build_control_flow_graph(program)
    run = GraphRun(graph).run()
    sessions = [SessionVolume(s.routine, s.week, s.day, s.name, run.session_volumes.get(s.exit, ZERO))
                for s in graph.sessions]
    return VolumeReport(sessions, run.seen)


# A common rule of thumb in strength training: don't raise the weekly volume by
# more than about 10% from one week to the next, or the athlete can't recover.
MAX_WEEKLY_RISE = 0.10


@dataclass
class VolumeRise:
    """A week whose volume goes up too much on the week before."""
    routine: str
    week: int                   # the week with the big rise
    previous: Interval          # volume of the week before
    volume: Interval            # volume of this week
    rise: float                 # 0.25 means 25% more

    def message(self):
        # plain ASCII: the Windows console can't print arrows or en dashes
        return (f"week {self.week} has {self.rise:.0%} more volume than week {self.week - 1} "
                f"({span(self.previous)} kg -> {span(self.volume)} kg); "
                f"keep weekly rises under {MAX_WEEKLY_RISE:.0%}")


def span(interval):
    """A volume range as short text: "1440" or "1440 to 1530"."""
    lo, hi = fmt(interval.lo), fmt(interval.hi)
    return lo if lo == hi else f"{lo} to {hi}"


def weekly_change(previous, volume):
    """How much a week's volume changes on the week before: 0.25 is 25% more,
    -0.5 half as much. None when there's no ratio to give.

    Volumes are ranges, so we compare like with like: the minimum with the
    minimum and the maximum with the maximum, and keep the bigger of the two
    changes. A week with no volume or an unbounded one gives no ratio."""
    ratios = [new / old - 1 for old, new in ((previous.lo, volume.lo), (previous.hi, volume.hi))
              if old > 0 and math.isfinite(old) and math.isfinite(new)]
    return max(ratios) if ratios else None


def volume_rises(report, limit=MAX_WEEKLY_RISE):
    """[VolumeRise] for every week (after the first of each routine) whose
    volume is more than `limit` above the week before."""
    rises = []
    weeks = report.weeks()                      # {(routine, week): Interval}, calendar order
    for (routine, week), volume in weeks.items():
        previous = weeks.get((routine, week - 1))
        if previous is None:
            continue
        change = weekly_change(previous, volume)
        if change is not None and change > limit + 1e-9:    # 1100/1000 - 1 is 0.10000000000000009
            rises.append(VolumeRise(routine, week, previous, volume, change))
    return rises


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

"""Volume range analysis: the training volume of every session, week and of the
whole program as an interval [min, max] that holds on every execution path.

Approach
--------
Abstract interpretation over the AST with an interval domain. The program is
run once, in calendar order (see calendar.py), on *abstract* values:

  numbers   an interval [lo, hi] of the values the expression may take
  bools     the set of truth values it may take: {True}, {False} or both
  strings   not tracked (None)

The builtins are unknown at analysis time but bounded:
last_rpe in [1, 10] (the RPE scale) and fatigue in [0, 10] (BUILTINS).

  do E sets S reps R load L   volume = S * R * L (L in kg, 1 without load)
  if (c) A else B             c known  -> only the branch that runs;
                              c unknown -> both, and the states and volumes
                              are joined (hull of the intervals)
  repeat / circuit N          N known  -> the body is unrolled N times;
                              N a range [a, b] -> join over a..b iterations;
                              N unbounded (or above LIMIT) -> the variables
                              assigned in the body are widened to "anything"

Because LiftPlan is structured (no jumps) and every loop has a count, running
the AST this way follows exactly the paths of the CFG, with each loop taken
its number of times. The result is *sound*: the real volume of any execution
lies in [min, max]. It may be wider than the exact range, because variables
are tracked independently (relations between them are lost at a join).
"""
import math
from dataclasses import dataclass

from .calendar import Decl, execution_order
from .checker import MASS_UNITS

INF = math.inf
LIMIT = 1000            # largest loop count that is unrolled


# ---- the interval domain ---------------------------------------------------
def _mul(a, b):
    return 0 if a == 0 or b == 0 else a * b         # 0 * inf = 0


@dataclass(frozen=True)
class Interval:
    lo: float
    hi: float
    integer: bool = False                           # an int-typed value

    @staticmethod
    def point(v, integer=False):
        return Interval(v, v, integer)

    def __add__(self, o):
        return Interval(self.lo + o.lo, self.hi + o.hi, self.integer and o.integer)

    def __sub__(self, o):
        return Interval(self.lo - o.hi, self.hi - o.lo, self.integer and o.integer)

    def __neg__(self):
        return Interval(-self.hi, -self.lo, self.integer)

    def __mul__(self, o):
        c = [_mul(x, y) for x in (self.lo, self.hi) for y in (o.lo, o.hi)]
        return Interval(min(c), max(c), self.integer and o.integer)

    def __truediv__(self, o):
        integer = self.integer and o.integer
        if o.lo <= 0 <= o.hi:                       # may divide by zero
            return Interval(-INF, INF, integer)
        c = [x / y for x in (self.lo, self.hi) for y in (o.lo, o.hi)]
        if any(math.isnan(x) for x in c):           # inf / inf
            return Interval(-INF, INF, integer)
        lo, hi = min(c), max(c)
        if integer:                                 # int division floors
            lo, hi = (math.floor(x) if math.isfinite(x) else x for x in (lo, hi))
        return Interval(lo, hi, integer)

    def join(self, o):
        return Interval(min(self.lo, o.lo), max(self.hi, o.hi), self.integer and o.integer)

    def __str__(self):
        return f"[{fmt(self.lo, self.integer)}, {fmt(self.hi, self.integer)}]"


def fmt(x, integer=False):
    if math.isinf(x):
        return "inf" if x > 0 else "-inf"
    return f"{x:.0f}" if integer else f"{x:.1f}"


ZERO = Interval.point(0)
BOTH = frozenset({True, False})
TOP = {"int": Interval(-INF, INF, True), "float": Interval(-INF, INF),
       "bool": BOTH, "string": None}
BUILTINS = {"last_rpe": ("float", Interval(1.0, 10.0)),
            "fatigue": ("int", Interval(0, 10, True))}


def join(a, b):
    if isinstance(a, Interval):
        return a.join(b)
    if isinstance(a, frozenset):
        return a | b
    return None


def coerce(typ, v):
    """A value stored in a variable takes the variable's type (int -> float)."""
    return Interval(v.lo, v.hi, typ == "int") if isinstance(v, Interval) else v


class Env:
    """Abstract state: a stack of scopes mapping a name to (type, value)."""

    def __init__(self, scopes):
        self.scopes = scopes

    def copy(self):
        return Env([dict(s) for s in self.scopes])

    def join(self, other):
        return Env([{k: (t, join(v, o[k][1])) for k, (t, v) in s.items()}
                    for s, o in zip(self.scopes, other.scopes)])

    def lookup(self, name):
        for s in reversed(self.scopes):
            if name in s:
                return s[name]
        raise KeyError(name)                        # the checker rules this out

    def declare(self, name, typ, value):
        self.scopes[-1][name] = (typ, coerce(typ, value))

    def assign(self, name, value):
        for s in reversed(self.scopes):
            if name in s:
                typ = s[name][0]
                s[name] = (typ, coerce(typ, value))
                return


# ---- results ---------------------------------------------------------------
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
    sessions: list                                  # SessionVolume, calendar order

    def weeks(self):
        """{(routine, week): volume}: the sum of the week's sessions."""
        out = {}
        for s in self.sessions:
            key = (s.routine, s.week)
            out[key] = out.get(key, ZERO) + s.volume
        return out

    @property
    def total(self):
        return sum((s.volume for s in self.sessions), ZERO)


# ---- the analysis ----------------------------------------------------------
class VolumeAnalysis:
    """Runs a checked program on abstract values. Each statement method
    updates the Env in place and returns the volume interval it adds."""

    def run(self, tree):
        env = Env([dict(BUILTINS), {}])
        sessions = []
        for step in execution_order(tree):
            if isinstance(step, Decl):
                self.stmt(step.tree, env)
            else:
                vol = self.block(step.block, env)
                sessions.append(SessionVolume(step.routine, step.week, step.day,
                                              step.name, vol))
        return VolumeReport(sessions)

    # ---- statements ----------------------------------------------------
    def stmt(self, tree, env):
        return getattr(self, tree.data)(tree, env)

    def block(self, tree, env):
        env.scopes.append({})
        vol = sum((self.stmt(s, env) for s in tree.children), ZERO)
        env.scopes.pop()
        return vol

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
        _, sets_e, reps_e, *opts = tree.children
        load = Interval.point(1)                    # no load: bodyweight, factor 1
        for opt in opts:
            if opt.data == "load":
                expr, *unit = opt.children
                load = self.value(expr, env)
                if unit and str(unit[0]) in MASS_UNITS:
                    load = load * Interval.point(MASS_UNITS[str(unit[0])])
        return self.value(sets_e, env) * self.value(reps_e, env) * load

    def rest(self, tree, env):
        return ZERO

    def if_stmt(self, tree, env):
        cond, then_b, *else_b = tree.children
        truth = self.value(cond, env)
        if truth == {True}:
            return self.block(then_b, env)
        if truth == {False}:
            return self.block(else_b[0], env) if else_b else ZERO
        other = env.copy()
        vol = self.block(then_b, env)
        vol = vol.join(self.block(else_b[0], other) if else_b else ZERO)
        env.scopes = env.join(other).scopes
        return vol

    def repeat(self, tree, env):
        count, body = tree.children
        c = self.value(count, env)
        lo, hi = max(0, math.ceil(c.lo)), max(0, c.hi)   # negative count: no iteration
        if hi > LIMIT:
            return self.widened_loop(body, env, Interval(lo, hi, True))
        hi = int(hi)
        lo = min(lo, hi)
        states, vol = (env.copy() if lo == 0 else None), (ZERO if lo == 0 else None)
        done = ZERO                                 # volume of the first k iterations
        for k in range(1, hi + 1):
            done = done + self.block(body, env)
            if k >= lo:                             # the loop may stop after k
                states = env.copy() if states is None else states.join(env)
                vol = done if vol is None else vol.join(done)
        env.scopes = states.scopes
        return vol

    circuit = repeat

    def widened_loop(self, body, env, count):
        """Too many (or unboundedly many) iterations to unroll: the variables
        the body assigns may end up with any value."""
        assigned = {str(a.children[0]) for a in body.find_data("assign")}

        def widen():
            for name in assigned:
                env.assign(name, TOP[env.lookup(name)[0]])

        widen()
        per_iteration = self.block(body, env)
        widen()
        return count * per_iteration

    # ---- expressions: Interval, frozenset of bools, or None ------------
    def value(self, tree, env):
        return getattr(self, "e_" + tree.data)(tree, env)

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
        return env.lookup(str(tree.children[0]))[1]

    def _binary(self, tree, env):
        a, _op, b = tree.children
        return self.value(a, env), self.value(b, env)

    def e_plus(self, tree, env):
        a, b = self._binary(tree, env)
        return a + b

    def e_minus(self, tree, env):
        a, b = self._binary(tree, env)
        return a - b

    def e_times(self, tree, env):
        a, b = self._binary(tree, env)
        return a * b

    def e_divide(self, tree, env):
        a, b = self._binary(tree, env)
        return a / b

    def e_neg(self, tree, env):
        return -self.value(tree.children[1], env)

    def e_rel(self, tree, env):
        a, op, b = tree.children
        return compare(str(op), self.value(a, env), self.value(b, env))

    def e_not_(self, tree, env):
        return frozenset(not x for x in self.value(tree.children[0], env))

    def e_and_(self, tree, env):
        a, b = (self.value(c, env) for c in tree.children)
        return frozenset(x and y for x in a for y in b)

    def e_or_(self, tree, env):
        a, b = (self.value(c, env) for c in tree.children)
        return frozenset(x or y for x in a for y in b)


def compare(op, a, b):
    """The truth values `a op b` may take."""
    if op == "!=":
        return frozenset(not x for x in compare("==", a, b))
    if op in (">", ">="):                           # a > b  is  b < a
        return compare("<" if op == ">" else "<=", b, a)
    if isinstance(a, Interval) and isinstance(b, Interval):
        if op == "<":
            can_true, can_false = a.lo < b.hi, a.hi >= b.lo
        elif op == "<=":
            can_true, can_false = a.lo <= b.hi, a.hi > b.lo
        else:                                       # ==
            can_true = a.lo <= b.hi and b.lo <= a.hi
            can_false = not (a.lo == a.hi == b.lo == b.hi)
        return frozenset(v for v, ok in ((True, can_true), (False, can_false)) if ok)
    if isinstance(a, frozenset) and isinstance(b, frozenset):   # bool == bool
        return frozenset(x == y for x in a for y in b)
    return BOTH                                     # strings are not tracked


def volume_ranges(tree):
    """VolumeReport of a parsed, semantically valid program."""
    return VolumeAnalysis().run(tree)


def report_table(report):
    """Text table of the session, week and program volume ranges (kg)."""
    rows = [(s.title, s.volume) for s in report.sessions]
    rows += [(f"{r} / week {w} (total)", v) for (r, w), v in report.weeks().items()]
    rows.append(("whole program", report.total))
    width = max(len(t) for t, _ in rows)
    lines = [f"{'':{width}}  {'min':>10}  {'max':>10}"]
    for i, (title, v) in enumerate(rows):
        if i in (len(report.sessions), len(rows) - 1):
            lines.append("")
        lines.append(f"{title:{width}}  {fmt(v.lo):>10}  {fmt(v.hi):>10}")
    return "\n".join(lines)

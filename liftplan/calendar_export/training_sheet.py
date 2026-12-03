"""The training sheet: a session written out as workout directions, the text
that goes in each calendar event.

    Bench Press: 4 × 8 @ 60 kg (RPE 8)
    If the last set was RPE 7 or less: add 2.5 kg to your bench weight (now 62.5 kg)
    Rest 2 min

The numbers come from the volume analysis: when it knows a value we print the
number, when it only knows a range we print the range. Branches that can
never run are left out.
"""
import math
import re

from ..analysis.volume_range import Interval, VolumeAnalysis, join
from ..flow_graph.control_flow import source_text

INDENT = "   "

# how comparisons read, with the number on the right
RPE_WORDS = {"<": "less than RPE {}", "<=": "RPE {} or less", ">": "more than RPE {}",
             ">=": "RPE {} or more", "==": "RPE {}", "!=": "not RPE {}"}
COMPARE_WORDS = {"<": "below {}", "<=": "{} or less", ">": "above {}", ">=": "{} or more",
                 "==": "exactly {}", "!=": "not {}"}
# 7 >= last_rpe is the same as last_rpe <= 7
FLIPPED = {"<": ">", "<=": ">=", ">": "<", ">=": "<=", "==": "==", "!=": "!="}
OPERATOR_SIGNS = {"+": "+", "-": "−", "*": "×", "/": "÷"}


class Recorder(VolumeAnalysis):
    """The volume analysis, but it also writes down the values each statement
    sees. A statement inside a loop runs several times, so we keep the join of
    everything it saw."""

    def __init__(self):
        self.seen = {}          # id(statement tree) -> {what: abstract value}

    def note(self, tree, **values):
        old = self.seen.get(id(tree))
        if old is None:
            self.seen[id(tree)] = values
        else:
            self.seen[id(tree)] = {key: join(old[key], value) for key, value in values.items()}

    def perform(self, tree, env):
        _exercise, sets_expr, reps_expr, *options = tree.children
        values = {"sets": self.value(sets_expr, env), "reps": self.value(reps_expr, env)}
        for option in options:
            # "load" (in the unit it was written in) or "rpe"
            values[option.data] = self.value(option.children[0], env)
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


# --- formatting numbers and names ---

def num(x):
    """A number the way a person writes it: 105.0 -> 105, 77.5 -> 77.5."""
    if math.isinf(x):
        return "?"
    return f"{round(x, 2):g}"


def show_range(interval, unit=""):
    if interval.lo == interval.hi:
        return num(interval.lo) + unit
    return f"{num(interval.lo)}–{num(interval.hi)}{unit}"


def thousands(interval, unit=""):
    """Like show_range but with thousands separators: 3,420 kg."""
    def one(x):
        if math.isinf(x) or x != round(x):
            return num(x)
        return f"{int(x):,}"

    if interval.lo == interval.hi:
        return one(interval.lo) + unit
    return f"{one(interval.lo)}–{one(interval.hi)}{unit}"


def words(name):
    """InclineDumbbellPress -> Incline Dumbbell Press, back_off -> back off."""
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(name))
    return spaced.replace("_", " ")


def capitalize(text):
    return text[:1].upper() + text[1:]


class Sheet:
    """Turns the statements of a session into lines of text."""

    def __init__(self, source, seen, program):
        self.source = source
        self.seen = seen        # from a Recorder that has run the program
        # variables that are used as a load are the athlete's "weights"
        self.weights = set()
        for load in program.find_data("load"):
            for var in load.find_data("var"):
                self.weights.add(str(var.children[0]))

    def lines(self, stmts):
        result = []
        for stmt in stmts:
            method = getattr(self, stmt.data)
            result += method(stmt)
        return result

    def indented(self, stmts):
        lines = self.lines(stmts) or ["(nothing)"]
        return [INDENT + line for line in lines]

    def values(self, stmt):
        return self.seen.get(id(stmt), {})

    # --- values and expressions in words ---

    def label(self, name):
        """What the athlete calls a variable: bench -> "bench weight"."""
        text = words(name).lower()
        if str(name) in self.weights and not re.search(r"weight|load", text):
            text += " weight"
        return text

    def show(self, expr, value, unit=""):
        """The number or range if we know it, otherwise the expression in words."""
        if isinstance(value, Interval) and math.isfinite(value.lo) and math.isfinite(value.hi):
            return show_range(value, unit)
        return self.say(expr) + unit

    def say(self, expr):
        kind = expr.data
        if kind in ("int_lit", "float_lit"):
            return num(float(expr.children[0]))
        if kind == "str_lit":
            return str(expr.children[0]).strip('"')
        if kind == "true":
            return "yes"
        if kind == "false":
            return "no"
        if kind == "var":
            name = str(expr.children[0])
            if name == "last_rpe":
                return "the last set's RPE"
            return self.label(name)
        if kind in ("plus", "minus", "times", "divide"):
            left, op, right = expr.children
            return f"{self.say(left)} {OPERATOR_SIGNS[str(op)]} {self.say(right)}"
        if kind == "neg":
            return "-" + self.say(expr.children[1])
        if kind == "not_":
            return "not " + self.say(expr.children[0])
        if kind == "and_":
            return " and ".join(self.say(child) for child in expr.children)
        if kind == "or_":
            return " or ".join(self.say(child) for child in expr.children)
        if kind == "rel":
            return self.comparison(*expr.children)
        return source_text(self.source, expr)

    def comparison(self, left, op, right):
        op = str(op)
        if left.data in ("int_lit", "float_lit") and right.data == "var":
            left, right, op = right, left, FLIPPED[op]
        if left.data == "var" and str(left.children[0]) == "last_rpe":
            return "the last set was " + RPE_WORDS[op].format(self.say(right))
        return f"{self.say(left)} is " + COMPARE_WORDS[op].format(self.say(right))

    # --- statements ---

    def var_decl(self, stmt):
        name, _type, expr = stmt.children
        return self.setting(name, expr, self.values(stmt).get("value"))

    const_decl = var_decl

    def assign(self, stmt):
        name, expr = stmt.children
        return self.setting(name, expr, self.values(stmt).get("value"))

    def setting(self, name, expr, value):
        """A variable getting a value, e.g. "Weight: 80 kg" or
        "Add 2.5 kg to your bench weight (now 62.5 kg)"."""
        label = self.label(name)

        if str(name) in self.weights:
            now = ""
            if isinstance(value, Interval):
                now = f" (now {show_range(value, ' kg')})"
            # x = x + 2.5 and x = x - 5 read better as "add" / "take off"
            is_step = (expr.data in ("plus", "minus")
                       and expr.children[0].data == "var"
                       and str(expr.children[0].children[0]) == str(name)
                       and expr.children[2].data in ("int_lit", "float_lit"))
            if is_step:
                step = num(float(expr.children[2].children[0]))
                if expr.data == "plus":
                    return [f"Add {step} kg to your {label}{now}"]
                return [f"Take {step} kg off your {label}{now}"]
            return [f"{capitalize(label)}: {self.show(expr, value, ' kg')}"]

        if isinstance(value, frozenset) and len(value) == 1:
            answer = "yes" if True in value else "no"
            return [f"{capitalize(label)}: {answer}"]
        return [f"{capitalize(label)}: {self.show(expr, value)}"]

    def perform(self, stmt):
        name, sets_expr, reps_expr, *options = stmt.children
        values = self.values(stmt)
        sets = values.get("sets")
        reps = self.show(reps_expr, values.get("reps"))

        if isinstance(sets, Interval) and sets.lo == sets.hi == 1:
            line = f"{words(name)}: {reps} reps"
        else:
            line = f"{words(name)}: {self.show(sets_expr, sets)} × {reps}"

        for option in options:
            expr = option.children[0]
            if option.data == "load":
                unit = str(option.children[1]) if len(option.children) > 1 else "kg"
                line += f" @ {self.show(expr, values.get('load'), ' ' + unit)}"
            else:
                line += f" (RPE {self.show(expr, values.get('rpe'))})"
        return [line]

    def rest(self, stmt):
        expr, *unit = stmt.children
        unit = str(unit[0]) if unit else "s"
        return [f"Rest {self.show(expr, self.values(stmt).get('value'), ' ' + unit)}"]

    def if_stmt(self, stmt):
        cond, then_block, *else_block = stmt.children
        truth = self.values(stmt).get("cond")

        # the analysis knows which way it goes: only print what actually runs
        if truth == {True}:
            return self.lines(then_block.children)
        if truth == {False}:
            if else_block:
                return self.lines(else_block[0].children)
            return []

        condition = f"If {self.say(cond)}"
        then_lines = self.lines(then_block.children)
        if not else_block and len(then_lines) == 1:
            # a one-line rule fits on one line
            rule = then_lines[0]
            return [f"{condition}: {rule[:1].lower()}{rule[1:]}"]

        result = [condition + ":"] + self.indented(then_block.children)
        if else_block:
            result += ["Otherwise:"] + self.indented(else_block[0].children)
        return result

    def repeat(self, stmt):
        count_expr, body = stmt.children
        count = self.values(stmt).get("count")
        if count is not None and count.hi <= 0:
            return []           # the body never runs
        times = self.show(count_expr, count)
        if stmt.data == "repeat":
            heading = f"Repeat {times} times:"
        else:
            heading = f"Circuit, {times} rounds:"
        return [heading] + self.indented(body.children)

    circuit = repeat

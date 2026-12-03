"""Semantic checker for LiftPlan.

This is the attribute grammar from docs/attribute_grammar.lark turned into
code: one pass over the parse tree that keeps a symbol table, works out the
type of every expression and collects the errors it finds.

It also adds up the "guaranteed volume" of each session (sets * reps * load),
counting only what is already known before the workout starts.
"""
from collections import namedtuple
from difflib import get_close_matches

from lark import Token
from lark.visitors import Interpreter

from .parser import parser

ERR = "error"
NUMERIC = ("int", "float")

# What the symbol table stores for a name. kind is one of var, const, builtin
# or exercise; cv is the constant value, when we know it at compile time.
Entry = namedtuple("Entry", "type kind cv")

# Conversion factors to the base unit (kg for loads, seconds for rests).
# A value written without a unit is already in the base unit.
MASS_UNITS = {"kg": 1, "lb": 0.45359237}
TIME_UNITS = {"s": 1, "min": 60}

# The keys an exercise can have, and the values each one allows.
# None means any text: there are too many kinds of equipment to list.
EXERCISE_ATTRIBUTES = {
    "category": ["chest", "back", "shoulders", "arms", "legs", "core", "full body"],
    "muscle": ["chest", "lats", "upper back", "lower back", "traps", "shoulders",
               "biceps", "triceps", "forearms", "abs", "obliques",
               "quads", "hamstrings", "glutes", "calves"],
    "equipment": None,
}


def did_you_mean(word, options):
    """" (did you mean 'x'?)" when one of the options is close, otherwise ""."""
    close = get_close_matches(word, options, n=1)
    return f" (did you mean '{close[0]}'?)" if close else ""


class Env:
    """Symbol table as a stack of scopes. Inner scopes hide outer ones."""

    def __init__(self):
        self.scopes = [{}]

    def push(self):
        self.scopes.append({})

    def pop(self):
        self.scopes.pop()

    def lookup(self, name):
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return None

    def declared_here(self, name):
        return name in self.scopes[-1]

    def insert(self, name, entry):
        self.scopes[-1][name] = entry


def compat(target, actual):
    """Can a value of type `actual` go where `target` is expected?
    An int fits in a float, and we don't complain twice about an error."""
    return actual == target or actual == ERR or (target == "float" and actual == "int")


def arith(left, right):
    """Result type of + - * / on two operand types."""
    if ERR in (left, right):
        return ERR
    if left in NUMERIC and right in NUMERIC:
        if left == right == "int":
            return "int"
        return "float"
    return ERR


def known(result_type, left_value, right_value):
    return result_type != ERR and left_value is not None and right_value is not None


class Checker(Interpreter):
    """Lark calls the method named after each rule (or alias) in the grammar.

    Statements return the guaranteed volume they add.
    Expressions return a pair (type, constant value or None).
    """

    def __init__(self):
        super().__init__()
        self.env = Env()
        self.env.insert("last_rpe", Entry("float", "builtin", None))
        self.env.insert("fatigue", Entry("int", "builtin", None))
        self.errors = []
        self.places = []        # where each error is, for the editor (same order)
        self.sessions = {}      # (week, day, session name) -> guaranteed volume

        # where we are in the calendar, for the week/day/session rules
        self.expected_week = 1
        self.current_week = 0
        self.days_seen = set()
        self.current_day = None
        self.session_names = set()

    def err(self, node, msg):
        where = node if isinstance(node, Token) else node.meta
        line = getattr(where, "line", "?")
        self.errors.append(f"line {line}: {msg}")
        self.places.append(where)

    def expect_numeric(self, node, typ, what):
        if typ not in NUMERIC and typ != ERR:
            self.err(node, f"{what} must be numeric")

    def quantity(self, tree, units, kind):
        """Check a load or a rest: a numeric value and, optionally, a unit
        from `units`. Returns the value in the base unit, or None if it is
        only known at run time."""
        expr, *unit = tree.children
        typ, value = self.visit(expr)
        self.expect_numeric(tree, typ, tree.data)

        factor = 1
        if unit:
            unit_name = str(unit[0])
            if unit_name in units:
                factor = units[unit_name]
            else:
                allowed = ", ".join(units)
                self.err(unit[0], f"{tree.data} needs a {kind} unit ({allowed}), not {unit_name}")

        if value is None:
            return None
        return value * factor

    # --- program and declarations ---

    def start(self, tree):
        self.env.push()
        total = 0
        for decl in tree.children[1:]:         # children[0] is the program name
            total += self.visit(decl) or 0
        return total

    def var_decl(self, tree):
        name, typ, expr = tree.children
        # visit the initialiser first, so `var x : int = x;` can't see the new x
        expr_type, _ = self.visit(expr)
        if self.env.declared_here(name):
            self.err(name, f"'{name}' already declared in this scope")
        if not compat(str(typ), expr_type):
            self.err(name, f"cannot initialise {typ} '{name}' with {expr_type}")
        # a var can change, so its value is never known in advance
        self.env.insert(str(name), Entry(str(typ), "var", None))
        return 0

    def const_decl(self, tree):
        name, typ, expr = tree.children
        expr_type, value = self.visit(expr)
        if self.env.declared_here(name):
            self.err(name, f"'{name}' already declared in this scope")
        if not compat(str(typ), expr_type):
            self.err(name, f"cannot initialise {typ} '{name}' with {expr_type}")
            value = None
        self.env.insert(str(name), Entry(str(typ), "const", value))
        return 0

    def exercise_decl(self, tree):
        name, *attrs = tree.children
        keys_seen = set()
        for attr in attrs:
            key = str(attr.children[0])
            if key in keys_seen:
                self.err(attr.children[0], f"attribute '{key}' given twice")
            keys_seen.add(key)
            self.visit(attr)
        if self.env.declared_here(name):
            self.err(name, f"'{name}' already declared in this scope")
        self.env.insert(str(name), Entry(None, "exercise", None))
        return 0

    def attr(self, tree):
        key, expr = tree.children
        typ, value = self.visit(expr)
        if key not in EXERCISE_ATTRIBUTES:
            hint = did_you_mean(key, EXERCISE_ATTRIBUTES)
            self.err(key, f"unknown attribute '{key}'{hint}")
            return
        if typ not in ("string", ERR):
            self.err(key, f"attribute '{key}' must be a string")
            return

        allowed = EXERCISE_ATTRIBUTES[key]
        # value is None when the text comes from a variable; then we can't tell
        if allowed is not None and value is not None and value not in allowed:
            hint = did_you_mean(value, allowed)
            self.err(key, f"'{value}' is not a valid {key}{hint}")

    # --- routine / week / day / session ---

    def routine_decl(self, tree):
        self.expected_week = 1
        return sum(self.visit(week) for week in tree.children[1:])

    def week(self, tree):
        number = int(tree.children[0])
        if number != self.expected_week:
            self.err(tree.children[0],
                     f"week {number} out of sequence (expected {self.expected_week})")
        self.expected_week = number + 1
        self.current_week = number
        self.days_seen = set()

        self.env.push()
        volume = sum(self.visit(day) for day in tree.children[1:])
        self.env.pop()
        return volume

    def day(self, tree):
        day_token, *sessions = tree.children
        day = str(day_token)
        if day in self.days_seen:
            self.err(day_token, f"duplicate day {day} in week {self.current_week}")
        self.days_seen.add(day)
        self.current_day = day
        self.session_names = set()      # session names only have to be unique within a day
        return sum(self.visit(session) for session in sessions)

    def session(self, tree):
        name_token, block = tree.children
        name = str(name_token).strip('"')
        if name in self.session_names:
            self.err(name_token, f"duplicate session {name_token} on {self.current_day}")
        self.session_names.add(name)

        volume = self.visit(block)
        self.sessions[(self.current_week, self.current_day, name)] = volume
        return volume

    # --- statements ---

    def block(self, tree):
        self.env.push()
        volume = sum(self.visit(stmt) or 0 for stmt in tree.children)
        self.env.pop()
        return volume

    def assign(self, tree):
        name, expr = tree.children
        expr_type, _ = self.visit(expr)
        entry = self.env.lookup(name)
        if entry is None:
            self.err(name, f"'{name}' is not declared")
        elif entry.kind != "var":
            self.err(name, f"'{name}' is a {entry.kind} and cannot be assigned")
        elif not compat(entry.type, expr_type):
            self.err(name, f"cannot assign {expr_type} to {entry.type} '{name}'")
        return 0

    def perform(self, tree):
        name, sets_expr, reps_expr, *options = tree.children
        entry = self.env.lookup(name)
        if entry is None or entry.kind != "exercise":
            self.err(name, f"'{name}' is not a declared exercise")

        sets_type, sets = self.visit(sets_expr)
        reps_type, reps = self.visit(reps_expr)
        if sets_type not in ("int", ERR) or reps_type not in ("int", ERR):
            self.err(name, "sets and reps must be integers")

        load = 1                        # no load = bodyweight, counts as 1
        rpe = None
        for option in options:
            if option.data == "load":
                load = self.quantity(option, MASS_UNITS, "mass")
            else:
                rpe_type, rpe = self.visit(option.children[0])
                self.expect_numeric(option, rpe_type, "rpe")

        if rpe is not None and not 1 <= rpe <= 10:
            self.err(name, f"rpe {rpe} out of range [1, 10]")

        if sets is None or reps is None or load is None:
            return 0                    # depends on something we only know at run time
        return sets * reps * load

    def rest(self, tree):
        self.quantity(tree, TIME_UNITS, "time")
        return 0

    def if_stmt(self, tree):
        cond_type, _ = self.visit(tree.children[0])
        if cond_type not in ("bool", ERR):
            self.err(tree, "condition must be boolean")
        branches = [self.visit(block) for block in tree.children[1:]]
        # we don't know which branch runs, so only the smaller one is guaranteed
        # (and with no else, nothing is)
        if len(branches) == 2:
            return min(branches)
        return 0

    def repeat(self, tree):
        count_type, count = self.visit(tree.children[0])
        if count_type not in ("int", ERR):
            self.err(tree, "repetition count must be an integer")
        volume = self.visit(tree.children[1])
        if count_type == "int" and count is not None:
            return count * volume
        return 0

    circuit = repeat                    # same rules as repeat

    # --- expressions ---

    def int_lit(self, tree):
        return "int", int(tree.children[0])

    def float_lit(self, tree):
        return "float", float(tree.children[0])

    def str_lit(self, tree):
        return "string", str(tree.children[0])[1:-1]     # without the quotes

    def true(self, tree):
        return "bool", None

    false = true

    def var(self, tree):
        name = tree.children[0]
        entry = self.env.lookup(name)
        if entry is None:
            self.err(name, f"'{name}' is not declared")
            return ERR, None
        if entry.kind == "exercise":
            self.err(name, f"exercise '{name}' used as a value")
            return ERR, None
        if entry.kind == "const":
            return entry.type, entry.cv
        return entry.type, None

    def _arithmetic(self, tree):
        """Check both sides of + - * /.
        Returns (result type, left value, right value)."""
        left, _operator, right = tree.children
        left_type, left_value = self.visit(left)
        right_type, right_value = self.visit(right)
        result_type = arith(left_type, right_type)
        if result_type == ERR and ERR not in (left_type, right_type):
            self.err(tree, f"operator needs numeric operands, got {left_type} and {right_type}")
        return result_type, left_value, right_value

    def plus(self, tree):
        typ, a, b = self._arithmetic(tree)
        return typ, (a + b if known(typ, a, b) else None)

    def minus(self, tree):
        typ, a, b = self._arithmetic(tree)
        return typ, (a - b if known(typ, a, b) else None)

    def times(self, tree):
        typ, a, b = self._arithmetic(tree)
        return typ, (a * b if known(typ, a, b) else None)

    def divide(self, tree):
        typ, a, b = self._arithmetic(tree)
        if b == 0:
            self.err(tree, "division by zero")
        if not known(typ, a, b) or b == 0:
            return typ, None
        if typ == "int":
            return typ, a // b
        return typ, a / b

    def neg(self, tree):
        typ, value = self.visit(tree.children[1])      # children[0] is the "-" token
        if typ not in NUMERIC and typ != ERR:
            self.err(tree, "unary minus needs a numeric operand")
            return ERR, None
        if value is None:
            return typ, None
        return typ, -value

    def rel(self, tree):
        left, op, right = tree.children
        left_type, _ = self.visit(left)
        right_type, _ = self.visit(right)
        if left_type in NUMERIC and right_type in NUMERIC:
            ok = True
        else:
            # == and != also work on two values of the same type
            ok = op in ("==", "!=") and left_type == right_type
        if not ok:
            if ERR not in (left_type, right_type):
                self.err(tree, f"cannot compare {left_type} with {right_type}")
            return ERR, None
        return "bool", None

    def _logic(self, tree):
        types = [self.visit(child)[0] for child in tree.children]
        if any(typ not in ("bool", ERR) for typ in types):
            self.err(tree, "logical operators need boolean operands")
            return ERR, None
        return "bool", None

    or_ = and_ = not_ = _logic


def check_tree(tree):
    """Returns (errors, total guaranteed volume, volume per session)."""
    checker = Checker()
    total = checker.visit(tree)
    return checker.errors, total, checker.sessions


def check_with_places(tree):
    """[(error message without the "line N: ", Token or Meta it's about)]"""
    checker = Checker()
    checker.visit(tree)
    return [(error.split(": ", 1)[1], where) for error, where in zip(checker.errors, checker.places)]


def check(source):
    return check_tree(parser.parse(source))

"""Semantic checker for LiftPlan.

This is the attribute grammar from docs/attribute_grammar.lark turned into
code: one pass over the AST (ast.py) that keeps a symbol table, works out
the type of every expression and collects the errors it finds.

The pass also fills in the AST, so the tools that come after don't have
to work it out again:
  - every expression gets its `type`
  - every name read, every `=` and every `do` gets `decl`: the declaration
    it refers to (a VarDecl, an Exercise, or a Builtin for last_rpe and
    fatigue), following the scope rules (a session's own `w` hides a
    global `w`)

It also adds up the "guaranteed volume" of each session (sets * reps * load),
counting only what is already known before the workout starts.
"""
from collections import namedtuple
from difflib import get_close_matches

from lark import Tree

from . import ast
from .parser import parser

ERR = "error"
NUMERIC = ("int", "float")

# What the symbol table stores for a name. kind is one of var, const, builtin
# or exercise; cv is the constant value, when we know it at compile time;
# decl is the AST node that declares it.
Entry = namedtuple("Entry", "type kind cv decl")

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


ARITHMETIC = {
    "+": lambda a, b: a + b,
    "-": lambda a, b: a - b,
    "*": lambda a, b: a * b,
}


class Checker:
    """One method per kind of AST node, called by visit().

    Statements return the guaranteed volume they add.
    Expressions return a pair (type, constant value or None), and leave
    the type on the node too.
    """

    def __init__(self):
        self.env = Env()
        for builtin in ast.BUILTINS.values():
            self.env.insert(builtin.name, Entry(builtin.type, "builtin", None, builtin))
        self.errors = []
        self.places = []        # where each error is, for the editor (same order)
        self.sessions = {}      # (week, day, session name) -> guaranteed volume
        self.total = 0

        # where we are in the calendar, for the week/day/session rules
        self.expected_week = 1
        self.current_week = 0
        self.days_seen = set()
        self.current_day = None
        self.session_names = set()

    def visit(self, node):
        return getattr(self, type(node).__name__)(node)

    def err(self, where, msg):
        """`where` is a Pos (or None if we don't know)."""
        line = where.line if where is not None else "?"
        self.errors.append(f"line {line}: {msg}")
        self.places.append(where)

    def expect_numeric(self, where, typ, what):
        if typ not in NUMERIC and typ != ERR:
            self.err(where, f"{what} must be numeric")

    def quantity(self, q, units, kind, what):
        """Check a load or a rest: a numeric value and, optionally, a unit
        from `units`. Returns the value in the base unit, or None if it is
        only known at run time."""
        typ, value = self.visit(q.value)
        self.expect_numeric(q.pos, typ, what)

        factor = 1
        if q.unit is not None:
            if q.unit in units:
                factor = units[q.unit]
            else:
                allowed = ", ".join(units)
                self.err(q.unit_pos, f"{what} needs a {kind} unit ({allowed}), not {q.unit}")

        if value is None:
            return None
        return value * factor

    # --- program and declarations ---

    def Program(self, program):
        self.env.push()
        self.total = sum(self.visit(decl) or 0 for decl in program.decls)
        return self.total

    def VarDecl(self, decl):
        # visit the initialiser first, so `var x : int = x;` can't see the new x
        expr_type, value = self.visit(decl.value)
        if self.env.declared_here(decl.name):
            self.err(decl.name_pos, f"'{decl.name}' already declared in this scope")
        if not compat(decl.type, expr_type):
            self.err(decl.name_pos, f"cannot initialise {decl.type} '{decl.name}' with {expr_type}")
            value = None
        if decl.const:
            self.env.insert(decl.name, Entry(decl.type, "const", value, decl))
        else:
            # a var can change, so its value is never known in advance
            self.env.insert(decl.name, Entry(decl.type, "var", None, decl))
        return 0

    def Exercise(self, exercise):
        keys_seen = set()
        for attribute in exercise.attributes:
            if attribute.key in keys_seen:
                self.err(attribute.name_pos, f"attribute '{attribute.key}' given twice")
            keys_seen.add(attribute.key)
            self.visit(attribute)
        if self.env.declared_here(exercise.name):
            self.err(exercise.name_pos, f"'{exercise.name}' already declared in this scope")
        self.env.insert(exercise.name, Entry(None, "exercise", None, exercise))
        return 0

    def Attribute(self, attribute):
        key, where = attribute.key, attribute.name_pos
        typ, value = self.visit(attribute.value)
        if key not in EXERCISE_ATTRIBUTES:
            hint = did_you_mean(key, EXERCISE_ATTRIBUTES)
            self.err(where, f"unknown attribute '{key}'{hint}")
            return
        if typ not in ("string", ERR):
            self.err(where, f"attribute '{key}' must be a string")
            return

        allowed = EXERCISE_ATTRIBUTES[key]
        # value is None when the text comes from a variable; then we can't tell
        if allowed is not None and value is not None and value not in allowed:
            hint = did_you_mean(value, allowed)
            self.err(where, f"'{value}' is not a valid {key}{hint}")

    # --- routine / week / day / session ---

    def Routine(self, routine):
        self.expected_week = 1
        return sum(self.visit(week) for week in routine.weeks)

    def Week(self, week):
        if week.number != self.expected_week:
            self.err(week.name_pos,
                     f"week {week.number} out of sequence (expected {self.expected_week})")
        self.expected_week = week.number + 1
        self.current_week = week.number
        self.days_seen = set()

        self.env.push()
        volume = sum(self.visit(day) for day in week.days)
        self.env.pop()
        return volume

    def Day(self, day):
        if day.name in self.days_seen:
            self.err(day.name_pos, f"duplicate day {day.name} in week {self.current_week}")
        self.days_seen.add(day.name)
        self.current_day = day.name
        self.session_names = set()      # session names only have to be unique within a day
        return sum(self.visit(session) for session in day.sessions)

    def Session(self, session):
        if session.name in self.session_names:
            self.err(session.name_pos, f'duplicate session "{session.name}" on {self.current_day}')
        self.session_names.add(session.name)

        volume = self.visit(session.body)
        self.sessions[(self.current_week, self.current_day, session.name)] = volume
        return volume

    # --- statements ---

    def Block(self, block):
        self.env.push()
        volume = sum(self.visit(stmt) or 0 for stmt in block.stmts)
        self.env.pop()
        return volume

    def Assign(self, assign):
        expr_type, _ = self.visit(assign.value)
        entry = self.env.lookup(assign.name)
        if entry is None:
            self.err(assign.name_pos, f"'{assign.name}' is not declared")
            return 0
        if entry.kind != "var":
            self.err(assign.name_pos, f"'{assign.name}' is a {entry.kind} and cannot be assigned")
            return 0
        assign.decl = entry.decl
        if not compat(entry.type, expr_type):
            self.err(assign.name_pos, f"cannot assign {expr_type} to {entry.type} '{assign.name}'")
        return 0

    def Perform(self, perform):
        entry = self.env.lookup(perform.exercise)
        if entry is None or entry.kind != "exercise":
            self.err(perform.name_pos, f"'{perform.exercise}' is not a declared exercise")
        else:
            perform.decl = entry.decl

        sets_type, sets = self.visit(perform.sets)
        reps_type, reps = self.visit(perform.reps)
        if sets_type not in ("int", ERR) or reps_type not in ("int", ERR):
            self.err(perform.name_pos, "sets and reps must be integers")

        load = 1                        # no load = bodyweight, counts as 1
        if perform.load is not None:
            load = self.quantity(perform.load, MASS_UNITS, "mass", "load")
        rpe = None
        if perform.rpe is not None:
            rpe_type, rpe = self.visit(perform.rpe)
            self.expect_numeric(perform.rpe.pos, rpe_type, "rpe")
            if rpe_type not in NUMERIC:
                rpe = None              # `rpe "hard"`: already reported, no range to check

        if rpe is not None and not 1 <= rpe <= 10:
            self.err(perform.name_pos, f"rpe {rpe} out of range [1, 10]")

        if sets is None or reps is None or load is None:
            return 0                    # depends on something we only know at run time
        return sets * reps * load

    def Rest(self, rest):
        self.quantity(rest.time, TIME_UNITS, "time", "rest")
        return 0

    def If(self, stmt):
        cond_type, _ = self.visit(stmt.cond)
        if cond_type not in ("bool", ERR):
            self.err(stmt.pos, "condition must be boolean")
        then = self.visit(stmt.then)
        if stmt.otherwise is None:
            return 0                    # with no else, nothing is guaranteed
        # we don't know which branch runs, so only the smaller one is guaranteed
        return min(then, self.visit(stmt.otherwise))

    def loop(self, loop, count_expr):
        count_type, count = self.visit(count_expr)
        if count_type not in ("int", ERR):
            self.err(loop.pos, "repetition count must be an integer")
        volume = self.visit(loop.body)
        if count_type == "int" and count is not None:
            return count * volume
        return 0

    def Repeat(self, loop):
        return self.loop(loop, loop.count)

    def Circuit(self, loop):
        return self.loop(loop, loop.rounds)     # same rules as repeat

    # --- expressions: each returns (type, constant value or None) ---

    @staticmethod
    def typed(expr, typ, value):
        expr.type = typ
        return typ, value

    def IntLit(self, lit):
        return self.typed(lit, "int", lit.value)

    def FloatLit(self, lit):
        return self.typed(lit, "float", lit.value)

    def StrLit(self, lit):
        return self.typed(lit, "string", lit.value)

    def BoolLit(self, lit):
        return self.typed(lit, "bool", None)

    def Name(self, name):
        entry = self.env.lookup(name.name)
        if entry is None:
            self.err(name.pos, f"'{name.name}' is not declared")
            return self.typed(name, ERR, None)
        if entry.kind == "exercise":
            self.err(name.pos, f"exercise '{name.name}' used as a value")
            return self.typed(name, ERR, None)
        name.decl = entry.decl
        return self.typed(name, entry.type, entry.cv if entry.kind == "const" else None)

    def Binary(self, expr):
        if expr.op in ("and", "or"):
            return self.logic(expr, [expr.left, expr.right])
        if expr.op in ("==", "!=", "<", "<=", ">", ">="):
            return self.compare(expr)

        left_type, a = self.visit(expr.left)
        right_type, b = self.visit(expr.right)
        typ = arith(left_type, right_type)
        if typ == ERR and ERR not in (left_type, right_type):
            self.err(expr.pos, f"operator needs numeric operands, got {left_type} and {right_type}")
        if expr.op == "/":
            if b == 0:
                self.err(expr.pos, "division by zero")
            if not known(typ, a, b) or b == 0:
                return self.typed(expr, typ, None)
            return self.typed(expr, typ, a // b if typ == "int" else a / b)
        value = ARITHMETIC[expr.op](a, b) if known(typ, a, b) else None
        return self.typed(expr, typ, value)

    def compare(self, expr):
        left_type, _ = self.visit(expr.left)
        right_type, _ = self.visit(expr.right)
        if left_type in NUMERIC and right_type in NUMERIC:
            ok = True
        else:
            # == and != also work on two values of the same type
            ok = expr.op in ("==", "!=") and left_type == right_type
        if not ok:
            if ERR not in (left_type, right_type):
                self.err(expr.pos, f"cannot compare {left_type} with {right_type}")
            return self.typed(expr, ERR, None)
        return self.typed(expr, "bool", None)

    def logic(self, expr, operands):
        types = [self.visit(operand)[0] for operand in operands]
        if any(typ not in ("bool", ERR) for typ in types):
            self.err(expr.pos, "logical operators need boolean operands")
            return self.typed(expr, ERR, None)
        return self.typed(expr, "bool", None)

    def Unary(self, expr):
        if expr.op == "not":
            return self.logic(expr, [expr.operand])
        typ, value = self.visit(expr.operand)
        if typ not in NUMERIC and typ != ERR:
            self.err(expr.pos, "unary minus needs a numeric operand")
            return self.typed(expr, ERR, None)
        return self.typed(expr, typ, None if value is None else -value)


def as_ast(tree):
    """Take either the AST or the Lark tree (and make the AST from it)."""
    return ast.to_ast(tree) if isinstance(tree, Tree) else tree


def check_program(program):
    """Check an AST and fill it in. Returns the Checker: errors, places,
    sessions (guaranteed volume of each) and total."""
    checker = Checker()
    checker.visit(program)
    program.checked = True
    return checker


def elaborate(program):
    """The checked AST, from source text, a Lark tree or an AST. The tools
    after the checker (graph, analyses, export) start here: they need the
    types and declarations the checker fills in. They only run on valid
    programs, so the errors aren't looked at here."""
    if isinstance(program, str):
        program = parser.parse(program)
    program = as_ast(program)
    if not program.checked:
        check_program(program)
    return program


def check_tree(tree):
    """Returns (errors, total guaranteed volume, volume per session)."""
    checker = check_program(as_ast(tree))
    return checker.errors, checker.total, checker.sessions


def check_with_places(tree):
    """[(error message without the "line N: ", Pos it's about)]"""
    checker = check_program(as_ast(tree))
    return [(error.split(": ", 1)[1], where) for error, where in zip(checker.errors, checker.places)]


def check(source):
    return check_tree(parser.parse(source))

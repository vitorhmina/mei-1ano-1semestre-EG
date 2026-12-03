"""The abstract syntax tree (AST) of a LiftPlan program.

The parser gives a Lark tree: every node is a `Tree(data, children)`, so
code that uses it has to know that the condition of an if is
`children[0]` and that a `do` has a load if some child is a Tree called
"load". The AST says the same with named fields: `stmt.cond`,
`stmt.then`, `perform.load`. It also leaves out what only the syntax
needs (keywords, `;`, brackets, the precedence layers of expressions).

    source --parser--> Lark tree --to_ast--> AST --pretty--> source

Every node keeps where it came from in the file (`pos`, and `name_pos`
for the name of a declaration), for error messages and the editor.

The semantic checker (checker.py) then fills in what the syntax alone
doesn't say: the `type` of every expression, and for every name, `=` and
`do`, the declaration it refers to (`decl`). The tools after the checker
use those instead of looking names up again.

Positions and the checker's notes don't count when two nodes are
compared, so two programs are equal when they are written the same way,
wherever they are in the file.
"""
from dataclasses import dataclass, field, fields, is_dataclass
from typing import List, Optional, Union

from lark import Token, Transformer, v_args

from .parser import parser


@dataclass(frozen=True)
class Pos:
    """Where something is in the file: line and column 1-based, the end just
    past the last character; start and end are offsets in the text, to cut
    out the exact source (comments included)."""
    line: int
    column: int
    end_line: int
    end_column: int
    start: int = None
    end: int = None

    @staticmethod
    def of(where):
        """From a Lark token or a node's meta; None if Lark has no position."""
        if isinstance(where, Token) or not getattr(where, "empty", True):
            return Pos(where.line, where.column, where.end_line, where.end_column,
                       where.start_pos, where.end_pos)
        return None

    def text(self, source):
        """The source this position covers, exactly as written."""
        return source[self.start:self.end]


def _pos():
    return field(default=None, compare=False, repr=False)


def _note():
    """Filled in by the checker; None until then."""
    return field(default=None, compare=False, repr=False)


@dataclass
class Builtin:
    """What `last_rpe` and `fatigue` refer to: values the athlete gives
    during the workout, never declared in the program."""
    name: str
    type: str


BUILTINS = {"last_rpe": Builtin("last_rpe", "float"), "fatigue": Builtin("fatigue", "int")}


# ---- expressions ------------------------------------------------------------

@dataclass
class IntLit:
    value: int
    pos: Optional[Pos] = _pos()
    type: Optional[str] = _note()


@dataclass
class FloatLit:
    value: float
    pos: Optional[Pos] = _pos()
    type: Optional[str] = _note()


@dataclass
class StrLit:
    value: str                  # without the quotes
    pos: Optional[Pos] = _pos()
    type: Optional[str] = _note()


@dataclass
class BoolLit:
    value: bool
    pos: Optional[Pos] = _pos()
    type: Optional[str] = _note()


@dataclass
class Name:
    """A variable, constant or builtin (last_rpe, fatigue) being read."""
    name: str
    pos: Optional[Pos] = _pos()
    type: Optional[str] = _note()
    decl: Optional["Union[VarDecl, Builtin]"] = _note()


@dataclass
class Binary:
    """`left op right`, op one of: or and == != < <= > >= + - * /"""
    op: str
    left: "Expr"
    right: "Expr"
    pos: Optional[Pos] = _pos()
    type: Optional[str] = _note()


@dataclass
class Unary:
    """`not x` or `-x`"""
    op: str                     # "not" or "-"
    operand: "Expr"
    pos: Optional[Pos] = _pos()
    type: Optional[str] = _note()


Expr = Union[IntLit, FloatLit, StrLit, BoolLit, Name, Binary, Unary]


# ---- statements -------------------------------------------------------------

@dataclass
class VarDecl:
    """`var name : type = value;`, or `const ...` when const is True."""
    name: str
    type: str                   # int, float, bool or string
    value: Expr
    const: bool = False
    pos: Optional[Pos] = _pos()
    name_pos: Optional[Pos] = _pos()


@dataclass
class Assign:
    name: str
    value: Expr
    pos: Optional[Pos] = _pos()
    name_pos: Optional[Pos] = _pos()
    decl: Optional[VarDecl] = _note()


@dataclass
class Quantity:
    """A load or a rest time and its unit (None when it has no unit)."""
    value: Expr
    unit: Optional[str] = None
    pos: Optional[Pos] = _pos()
    unit_pos: Optional[Pos] = _pos()


@dataclass
class Perform:
    """`do Squat sets 3 reps 5 load 100 kg rpe 8;`"""
    exercise: str
    sets: Expr
    reps: Expr
    load: Optional[Quantity] = None
    rpe: Optional[Expr] = None
    pos: Optional[Pos] = _pos()
    name_pos: Optional[Pos] = _pos()
    decl: Optional["Exercise"] = _note()


@dataclass
class Rest:
    time: Quantity
    pos: Optional[Pos] = _pos()


@dataclass
class Block:
    stmts: List["Stmt"]
    pos: Optional[Pos] = _pos()


@dataclass
class If:
    cond: Expr
    then: Block
    otherwise: Optional[Block] = None
    pos: Optional[Pos] = _pos()


@dataclass
class Repeat:
    """`repeat n times { ... }`"""
    count: Expr
    body: Block
    pos: Optional[Pos] = _pos()


@dataclass
class Circuit:
    """`circuit rounds n { ... }`"""
    rounds: Expr
    body: Block
    pos: Optional[Pos] = _pos()


Stmt = Union[VarDecl, Assign, Perform, Rest, If, Repeat, Circuit]


# ---- the program ------------------------------------------------------------

@dataclass
class Attribute:
    key: str
    value: Expr
    pos: Optional[Pos] = _pos()
    name_pos: Optional[Pos] = _pos()


@dataclass
class Exercise:
    name: str
    attributes: List[Attribute]
    pos: Optional[Pos] = _pos()
    name_pos: Optional[Pos] = _pos()


@dataclass
class Session:
    name: str                   # without the quotes
    body: Block
    pos: Optional[Pos] = _pos()
    name_pos: Optional[Pos] = _pos()


@dataclass
class Day:
    name: str                   # monday ... sunday
    sessions: List[Session]
    pos: Optional[Pos] = _pos()
    name_pos: Optional[Pos] = _pos()


@dataclass
class Week:
    number: int
    days: List[Day]
    pos: Optional[Pos] = _pos()
    name_pos: Optional[Pos] = _pos()


@dataclass
class Routine:
    name: str
    weeks: List[Week]
    pos: Optional[Pos] = _pos()
    name_pos: Optional[Pos] = _pos()


Decl = Union[VarDecl, Exercise, Routine]


@dataclass
class Program:
    name: str
    decls: List[Decl]
    pos: Optional[Pos] = _pos()
    name_pos: Optional[Pos] = _pos()
    checked: bool = field(default=False, compare=False, repr=False)    # by the checker


# ---- walking the tree -------------------------------------------------------

def walk(node):
    """The node and everything under it, parents before children, in the
    order they're written."""
    yield node
    for f in fields(node):
        if not f.compare:
            continue                        # positions and the checker's notes
        value = getattr(node, f.name)
        if is_dataclass(value):
            yield from walk(value)
        elif isinstance(value, list):
            for item in value:
                yield from walk(item)


def find_all(node, *kinds):
    """Every node of these kinds under `node` (itself included)."""
    return [n for n in walk(node) if isinstance(n, kinds)]


WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def sessions_in_order(routine):
    """(week number, day name, Session) for each session of a routine, in
    calendar order: weeks by number, days Monday to Sunday, and the sessions
    of a day as they're written."""
    for week in sorted(routine.weeks, key=lambda week: week.number):
        for day in sorted(week.days, key=lambda day: WEEKDAYS.index(day.name)):
            for session in day.sessions:
                yield week.number, day.name, session


# ---- from the Lark tree -----------------------------------------------------

@dataclass
class _Rpe:
    """Only while building a Perform, to tell its rpe from its load."""
    value: Expr


@v_args(meta=True)
class ToAst(Transformer):
    """Turns the Lark tree into the AST, bottom-up: each method gets its
    children already turned into AST nodes (tokens stay tokens)."""

    def start(self, meta, children):
        name, *decls = children
        return Program(str(name), decls, Pos.of(meta), Pos.of(name))

    def var_decl(self, meta, children, const=False):
        name, typ, value = children
        return VarDecl(str(name), str(typ), value, const, Pos.of(meta), Pos.of(name))

    def const_decl(self, meta, children):
        return self.var_decl(meta, children, const=True)

    def exercise_decl(self, meta, children):
        name, *attributes = children
        return Exercise(str(name), attributes, Pos.of(meta), Pos.of(name))

    def attr(self, meta, children):
        key, value = children
        return Attribute(str(key), value, Pos.of(meta), Pos.of(key))

    def routine_decl(self, meta, children):
        name, *weeks = children
        return Routine(str(name), weeks, Pos.of(meta), Pos.of(name))

    def week(self, meta, children):
        number, *days = children
        return Week(int(number), days, Pos.of(meta), Pos.of(number))

    def day(self, meta, children):
        name, *sessions = children
        return Day(str(name), sessions, Pos.of(meta), Pos.of(name))

    def session(self, meta, children):
        name, body = children
        return Session(str(name)[1:-1], body, Pos.of(meta), Pos.of(name))

    def block(self, meta, children):
        return Block(children, Pos.of(meta))

    # statements

    def assign(self, meta, children):
        name, value = children
        return Assign(str(name), value, Pos.of(meta), Pos.of(name))

    def perform(self, meta, children):
        name, sets, reps, *extra = children
        load = next((x for x in extra if isinstance(x, Quantity)), None)
        rpe = next((x.value for x in extra if isinstance(x, _Rpe)), None)
        return Perform(str(name), sets, reps, load, rpe, Pos.of(meta), Pos.of(name))

    def load(self, meta, children):
        return self._quantity(meta, children)

    def rpe(self, meta, children):
        return _Rpe(children[0])

    def rest(self, meta, children):
        return Rest(self._quantity(meta, children), Pos.of(meta))

    @staticmethod
    def _quantity(meta, children):
        value, *unit = children
        if unit:
            return Quantity(value, str(unit[0]), Pos.of(meta), Pos.of(unit[0]))
        return Quantity(value, None, Pos.of(meta))

    def if_stmt(self, meta, children):
        cond, then, *otherwise = children
        return If(cond, then, otherwise[0] if otherwise else None, Pos.of(meta))

    def repeat(self, meta, children):
        count, body = children
        return Repeat(count, body, Pos.of(meta))

    def circuit(self, meta, children):
        rounds, body = children
        return Circuit(rounds, body, Pos.of(meta))

    # expressions

    def _binary(op):
        def method(self, meta, children):
            left, *_, right = children              # rel, plus, ... keep the operator token
            return Binary(op or str(children[1]), left, right, Pos.of(meta))
        return method

    or_ = _binary("or")
    and_ = _binary("and")
    rel = _binary(None)
    plus = _binary("+")
    minus = _binary("-")
    times = _binary("*")
    divide = _binary("/")
    del _binary

    def not_(self, meta, children):
        return Unary("not", children[0], Pos.of(meta))

    def neg(self, meta, children):
        return Unary("-", children[-1], Pos.of(meta))

    def int_lit(self, meta, children):
        return IntLit(int(children[0]), Pos.of(children[0]))

    def float_lit(self, meta, children):
        return FloatLit(float(children[0]), Pos.of(children[0]))

    def str_lit(self, meta, children):
        return StrLit(str(children[0])[1:-1], Pos.of(children[0]))

    def true(self, meta, children):
        return BoolLit(True, Pos.of(meta))

    def false(self, meta, children):
        return BoolLit(False, Pos.of(meta))

    def var(self, meta, children):
        return Name(str(children[0]), Pos.of(children[0]))


def to_ast(tree):
    """The AST of a Lark tree made by the LiftPlan parser."""
    return ToAst().transform(tree)


def parse(source):
    """Source text straight to the AST (raises Lark's errors on bad syntax)."""
    return to_ast(parser.parse(source))


# ---- back to source ---------------------------------------------------------
#
# The pretty-printer writes the AST as LiftPlan source, in the layout of the
# examples. Comments aren't in the AST, so they're lost. Brackets in
# expressions aren't either: they're put back only where the precedence
# needs them, so `(a * b) + c` comes back as `a * b + c` (the one exception
# is `not`, below).

PRECEDENCE = {"or": 1, "and": 2, "not": 3,
              "==": 4, "!=": 4, "<": 4, "<=": 4, ">": 4, ">=": 4,
              "+": 5, "-": 5, "*": 6, "/": 6}
UNARY_MINUS = 7
ATOM = 8
INDENT = "    "


def precedence(expr):
    if isinstance(expr, Binary):
        return PRECEDENCE[expr.op]
    if isinstance(expr, Unary):
        return PRECEDENCE["not"] if expr.op == "not" else UNARY_MINUS
    return ATOM


def number(value):
    """A float as the grammar wants it: digits, a dot, digits (never 1e+16)."""
    text = repr(float(value))
    if "e" in text or "n" in text:
        text = f"{value:f}".rstrip("0")
        text += "0" if text.endswith(".") else ""
    return text


def expression(expr):
    if isinstance(expr, IntLit):
        return str(expr.value)
    if isinstance(expr, FloatLit):
        return number(expr.value)
    if isinstance(expr, StrLit):
        return f'"{expr.value}"'
    if isinstance(expr, BoolLit):
        return "true" if expr.value else "false"
    if isinstance(expr, Name):
        return expr.name
    if isinstance(expr, Unary):
        inner = expression(expr.operand)
        # `not 1 < 2` means not (1 < 2), but it's easy to misread: keep the brackets
        if precedence(expr.operand) < precedence(expr) or expr.op == "not" and isinstance(expr.operand, Binary):
            inner = f"({inner})"
        return f"not {inner}" if expr.op == "not" else f"-{inner}"
    if isinstance(expr, Binary):
        here = precedence(expr)
        left, right = expression(expr.left), expression(expr.right)
        # the operators are left-associative: a - b - c is (a - b) - c, so the
        # right side needs brackets at the same level; comparisons can't be
        # chained at all, so there both sides do
        if precedence(expr.left) < here or (here == 4 and precedence(expr.left) == 4):
            left = f"({left})"
        if precedence(expr.right) <= here:
            right = f"({right})"
        return f"{left} {expr.op} {right}"
    raise TypeError(f"not an expression: {expr!r}")


def _quantity(q):
    return expression(q.value) + (f" {q.unit}" if q.unit else "")


def _block(block, depth, out):
    out[-1] += " {"
    for stmt in block.stmts:
        _statement(stmt, depth + 1, out)
    out.append(INDENT * depth + "}")


def _statement(stmt, depth, out):
    pad = INDENT * depth
    if isinstance(stmt, VarDecl):
        keyword = "const" if stmt.const else "var"
        out.append(f"{pad}{keyword} {stmt.name} : {stmt.type} = {expression(stmt.value)};")
    elif isinstance(stmt, Assign):
        out.append(f"{pad}{stmt.name} = {expression(stmt.value)};")
    elif isinstance(stmt, Perform):
        text = f"{pad}do {stmt.exercise} sets {expression(stmt.sets)} reps {expression(stmt.reps)}"
        if stmt.load is not None:
            text += f" load {_quantity(stmt.load)}"
        if stmt.rpe is not None:
            text += f" rpe {expression(stmt.rpe)}"
        out.append(text + ";")
    elif isinstance(stmt, Rest):
        out.append(f"{pad}rest {_quantity(stmt.time)};")
    elif isinstance(stmt, If):
        out.append(f"{pad}if ({expression(stmt.cond)})")
        _block(stmt.then, depth, out)
        if stmt.otherwise is not None:
            out[-1] += " else"
            _block(stmt.otherwise, depth, out)
    elif isinstance(stmt, Repeat):
        out.append(f"{pad}repeat {expression(stmt.count)} times")
        _block(stmt.body, depth, out)
    elif isinstance(stmt, Circuit):
        out.append(f"{pad}circuit rounds {expression(stmt.rounds)}")
        _block(stmt.body, depth, out)
    else:
        raise TypeError(f"not a statement: {stmt!r}")


def statement_text(stmt):
    """One statement on one line, without the `;` (for the labels of the
    control-flow graph). An if or loop gives only its first line."""
    if isinstance(stmt, If):
        return f"if ({expression(stmt.cond)})"
    if isinstance(stmt, Repeat):
        return f"repeat {expression(stmt.count)} times"
    if isinstance(stmt, Circuit):
        return f"circuit rounds {expression(stmt.rounds)}"
    out = []
    _statement(stmt, 0, out)
    return out[0].rstrip(";")


def pretty(program):
    """The program as LiftPlan source text."""
    out = [f"program {program.name} {{"]
    previous = None
    for decl in program.decls:
        if previous is not None and (type(decl) is not type(previous) or isinstance(decl, Routine)):
            out.append("")                  # a blank line between groups, as in the examples
        previous = decl
        if isinstance(decl, VarDecl):
            _statement(decl, 1, out)
        elif isinstance(decl, Exercise):
            attrs = ", ".join(f"{a.key}: {expression(a.value)}" for a in decl.attributes)
            out.append(f"{INDENT}exercise {decl.name} {{ {attrs} }}")
        elif isinstance(decl, Routine):
            out.append(f"{INDENT}routine {decl.name} {{")
            for week in decl.weeks:
                out.append(f"{INDENT * 2}week {week.number} {{")
                for day in week.days:
                    out.append(f"{INDENT * 3}{day.name} {{")
                    for session in day.sessions:
                        out.append(f'{INDENT * 4}session "{session.name}"')
                        _block(session.body, 4, out)
                    out.append(f"{INDENT * 3}}}")
                out.append(f"{INDENT * 2}}}")
            out.append(f"{INDENT}}}")
        else:
            raise TypeError(f"not a declaration: {decl!r}")
    out.append("}")
    return "\n".join(out) + "\n"

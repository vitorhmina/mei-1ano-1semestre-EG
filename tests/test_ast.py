"""The AST (liftplan/language/ast.py): building it from the Lark tree and
printing it back as source."""
import random
from pathlib import Path

import pytest

from liftplan.language.ast import (Assign, Binary, BoolLit, Circuit, Exercise, FloatLit, If,
                                   IntLit, Name, Perform, Program, Quantity, Repeat, Rest,
                                   Routine, StrLit, Unary, VarDecl, expression, parse, pretty)

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
ALL_EXAMPLES = sorted(p.name for p in EXAMPLES.glob("*.lp"))


def session_body(src):
    """The statements of the only session of a program."""
    (routine,) = [d for d in parse(src).decls if isinstance(d, Routine)]
    return routine.weeks[0].days[0].sessions[0].body.stmts


def in_session(stmts):
    return ('program P { exercise Squat { category: "legs" } routine R { week 1 { monday { '
            f'session "S" {{ {stmts} }} }} }} }} }}')


# ---- from the Lark tree -----------------------------------------------------

def test_the_shape_of_a_program():
    program = parse((EXAMPLES / "leg_day.lp").read_text(encoding="utf-8"))
    assert program.name == "LegDay"
    const, *exercises, routine = program.decls
    assert const == VarDecl("normal_weight", "float", FloatLit(100.0), const=True)
    assert [e.name for e in exercises] == ["Squat", "WalkingLunge", "CalfRaise"]
    assert exercises[0].attributes[0].key == "category"
    assert exercises[0].attributes[0].value == StrLit("legs")
    week = routine.weeks[0]
    session = week.days[0].sessions[0]
    assert (routine.name, week.number, week.days[0].name, session.name) == \
        ("Saturdays", 1, "saturday", "Leg Day")
    kinds = [type(s).__name__ for s in session.body.stmts]
    assert kinds == ["VarDecl", "VarDecl", "If", "Repeat", "If"]


def test_statements():
    stmts = session_body(in_session(
        "var w : float = 60.0; w = w + 2.5; "
        "do Squat sets 3 reps 5 load w kg rpe 8; do Squat sets 1 reps 10; rest 90 s; rest 2; "
        "if (fatigue > 7) { rest 1 min; } else { } repeat 3 times { } circuit rounds 2 { }"))
    decl, assign, heavy, light, rest, bare_rest, if_, repeat, circuit = stmts
    assert decl == VarDecl("w", "float", FloatLit(60.0))
    assert assign == Assign("w", Binary("+", Name("w"), FloatLit(2.5)))
    assert heavy == Perform("Squat", IntLit(3), IntLit(5), Quantity(Name("w"), "kg"), IntLit(8))
    assert light == Perform("Squat", IntLit(1), IntLit(10))       # no load, no rpe
    assert rest == Rest(Quantity(IntLit(90), "s"))
    assert bare_rest == Rest(Quantity(IntLit(2)))
    assert isinstance(if_, If) and if_.cond == Binary(">", Name("fatigue"), IntLit(7))
    assert if_.then.stmts == [Rest(Quantity(IntLit(1), "min"))] and if_.otherwise.stmts == []
    assert isinstance(repeat, Repeat) and repeat.count == IntLit(3)
    assert isinstance(circuit, Circuit) and circuit.rounds == IntLit(2)


def test_an_if_without_else():
    (if_,) = session_body(in_session("if (true) { }"))
    assert if_.cond == BoolLit(True) and if_.otherwise is None


def test_expressions_follow_the_precedence():
    (decl,) = session_body(in_session("var x : bool = not -a * 2 + 1 < 3 and b or c;"))
    a_times_2 = Binary("*", Unary("-", Name("a")), IntLit(2))
    compare = Binary("<", Binary("+", a_times_2, IntLit(1)), IntLit(3))
    assert decl.value == Binary("or", Binary("and", Unary("not", compare), Name("b")), Name("c"))


def test_brackets_only_change_the_tree():
    (with_, without) = session_body(in_session("var x : int = (1 + 2) * 3; var y : int = 1 + 2 * 3;"))
    assert with_.value == Binary("*", Binary("+", IntLit(1), IntLit(2)), IntLit(3))
    assert without.value == Binary("+", IntLit(1), Binary("*", IntLit(2), IntLit(3)))


def test_positions_are_kept_but_not_compared():
    src = 'program P {\n    exercise Squat { category: "legs" }\n}'
    (exercise,) = parse(src).decls
    assert (exercise.pos.line, exercise.pos.column) == (2, 5)
    assert (exercise.name_pos.line, exercise.name_pos.column, exercise.name_pos.end_column) == (2, 14, 19)
    assert exercise == Exercise("Squat", exercise.attributes)       # no positions: still equal
    moved = parse('program P { exercise Squat { category: "legs" } }')
    assert moved == parse(src)


# ---- back to source ---------------------------------------------------------

@pytest.mark.parametrize("name", ALL_EXAMPLES)
def test_printing_and_parsing_again_gives_the_same_ast(name):
    program = parse((EXAMPLES / name).read_text(encoding="utf-8"))
    assert parse(pretty(program)) == program


@pytest.mark.parametrize("name", ALL_EXAMPLES)
def test_printing_twice_changes_nothing(name):
    once = pretty(parse((EXAMPLES / name).read_text(encoding="utf-8")))
    assert pretty(parse(once)) == once


@pytest.mark.parametrize("source, printed", [
    ("(1 + 2) * 3", "(1 + 2) * 3"),
    ("1 + (2 * 3)", "1 + 2 * 3"),                 # brackets that change nothing go
    ("1 - (2 - 3)", "1 - (2 - 3)"),               # left-associative: these stay
    ("(1 - 2) - 3", "1 - 2 - 3"),
    ("-(1 + 2)", "-(1 + 2)"),
    ("- -1", "--1"),
    ("(a < b) == c", "(a < b) == c"),             # comparisons can't be chained
    ("not (a and b)", "not (a and b)"),
    ("not (1 < 2)", "not (1 < 2)"),               # kept, to be readable
    ("(a or b) and c", "(a or b) and c"),
    ("a or (b and c)", "a or b and c"),
    ("1.50 * 2", "1.5 * 2"),
])
def test_expression_brackets(source, printed):
    (decl,) = session_body(in_session(f"var x : int = {source};"))
    assert expression(decl.value) == printed


def random_expression(rng, depth):
    if depth == 0 or rng.random() < 0.25:
        return rng.choice([IntLit(rng.randint(0, 99)), FloatLit(rng.choice([0.5, 2.5, 100.0])),
                           Name(rng.choice(["a", "b", "fatigue"])), BoolLit(rng.random() < 0.5),
                           StrLit("legs")])
    if rng.random() < 0.2:
        return Unary(rng.choice(["not", "-"]), random_expression(rng, depth - 1))
    op = rng.choice(["or", "and", "==", "!=", "<", "<=", ">", ">=", "+", "-", "*", "/"])
    return Binary(op, random_expression(rng, depth - 1), random_expression(rng, depth - 1))


def test_any_expression_comes_back_the_same():
    # the printer must put brackets wherever the precedence needs them;
    # types don't matter here, only the shape of the tree
    rng = random.Random(6)
    for _ in range(500):
        expr = random_expression(rng, 4)
        program = Program("P", [VarDecl("x", "int", expr)])
        assert parse(pretty(program)) == program, pretty(program)


def test_the_format_command(tmp_path):
    import subprocess
    import sys
    out = tmp_path / "leg_day.lp"
    subprocess.run([sys.executable, "-m", "liftplan", "format", str(EXAMPLES / "leg_day.lp"),
                    "-o", str(out)], cwd=EXAMPLES.parent, check=True, capture_output=True)
    original = parse((EXAMPLES / "leg_day.lp").read_text(encoding="utf-8"))
    assert parse(out.read_text(encoding="utf-8")) == original


def test_the_ast_drawing():
    from liftplan.language.ast_graph import find_session, to_dot
    program = parse((EXAMPLES / "leg_day.lp").read_text(encoding="utf-8"))
    dot = to_dot(find_session(program, "Leg Day"))
    assert dot.startswith("digraph AST {")
    assert r'label="Perform\nexercise: Squat"' in dot
    assert '[label="cond"]' in dot and '[label="otherwise"]' in dot
    assert "Pos" not in dot                              # positions aren't drawn
    # one box per node, and every box but the root has exactly one arrow into it
    boxes = dot.count("[label=") - dot.count("->")
    assert dot.count("->") == boxes - 1
    whole = to_dot(parse((EXAMPLES / "gym_split.lp").read_text(encoding="utf-8")))
    assert "Program" in whole

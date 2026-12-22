"""Control-flow graph (liftplan/intermediate_representations/control_flow.py).

Two kinds of tests: properties that must hold for every example (M is always
decisions + 1, every node is on some path from entry to exit, back edges only
go to loop headers), and the exact shape of the graph for small programs, one
construct at a time.
"""
import re
from collections import Counter
from pathlib import Path

import pytest

from liftplan import build_control_flow_graph, check
from liftplan.intermediate_representations.control_flow import find_dot, metrics, to_dot, write_graph

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
VALID = ["gym_split.lp", "home_workout.lp", "leg_day.lp", "all_features.lp"]


def example(name):
    return (EXAMPLES / name).read_text(encoding="utf-8")


def program(*sessions, decls=""):
    """A valid program with one session per (day, body), all in week 1."""
    days = " ".join(f'{day} {{ session "S{i}" {{ {body} }} }}'
                    for i, (day, body) in enumerate(sessions))
    src = (f'program P {{ exercise Squat {{ category: "legs" }} {decls} '
           f'routine R {{ week 1 {{ {days} }} }} }}')
    assert check(src)[0] == []
    return build_control_flow_graph(src)


def edges(graph, kind=None):
    """Edges as (src kind, dst kind, edge kind, back)."""
    return [(graph.nodes[e.src].kind, graph.nodes[e.dst].kind, e.kind, e.back)
            for e in graph.edges if kind is None or e.kind == kind]


# ---- properties that must hold for every program ------------------------
@pytest.mark.parametrize("name", VALID)
def test_cyclomatic_complexity_is_decisions_plus_one(name):
    graph = build_control_flow_graph(example(name))
    for s in graph.sessions:
        _, _, dec, m = metrics(graph, s)
        assert m == dec + 1
    _, _, dec, m = metrics(graph)
    assert m == dec + 1


@pytest.mark.parametrize("name", VALID)
def test_every_node_is_on_a_path_from_entry_to_exit(name):
    graph = build_control_flow_graph(example(name))
    for s in graph.sessions:
        assert set(s.nodes) <= graph.reachable(s.entry)
        assert set(s.nodes) <= graph.reachable(s.exit, forward=False)
    assert set(graph.nodes) == graph.reachable(graph.start) == graph.reachable(graph.end, forward=False)


@pytest.mark.parametrize("name", VALID)
def test_back_edges_return_to_a_loop_header(name):
    graph = build_control_flow_graph(example(name))
    for e in graph.edges:
        if e.back:
            assert graph.nodes[e.dst].kind == "loop"
            assert e.dst in graph.reachable(e.src) and e.src in graph.reachable(e.dst)


@pytest.mark.parametrize("name", VALID)
def test_dot_output_has_every_node_and_edge(name):
    src = example(name)
    graph = build_control_flow_graph(src)
    dot = to_dot(graph)
    assert dot.startswith("digraph CFG {") and dot.rstrip().endswith("}")
    assert dot.count(" -> ") == len(graph.edges)
    for nid in graph.nodes:
        assert f"  n{nid} [label=" in dot


# a frame in the DOT text: its indentation (= nesting depth) and its label
FRAME = re.compile(r'^( *)subgraph cluster_\d+ \{\n *label="((?:[^"\\]|\\.)*)"', re.M)


def frames(dot):
    return [(len(indent) // 2, label) for indent, label in FRAME.findall(dot)]


@pytest.mark.parametrize("name, expected", [
    ("gym_split.lp", [(1, "routine Gym")] + [
        frame for week in (1, 2) for frame in [
            (2, f"week {week}"),
            (3, "monday"), (4, r'session \"Chest & Triceps\"'),
            (3, "wednesday"), (4, r'session \"Back & Biceps\"'),
            (3, "friday"), (4, r'session \"Legs & Shoulders\"')]]),
    ("home_workout.lp", [(1, "routine Home"), (2, "week 1"), (3, "monday"),
                      (4, r'session \"Before Work\"'), (4, r'session \"After Work\"')]),
])
def test_dot_frames_nest_routine_week_day_session(name, expected):
    src = example(name)
    assert frames(to_dot(build_control_flow_graph(src))) == expected


# ---- the control-flow example -------------------------------------------
def test_control_example_shape():
    graph = build_control_flow_graph(example("leg_day.lp"))
    (s,) = graph.sessions
    assert metrics(graph, s) == (16, 21, 6, 7)
    kinds = Counter(graph.nodes[i].kind for i in s.nodes)
    assert kinds == {"entry": 1, "exit": 1, "block": 8, "branch": 3, "loop": 3}
    assert sorted(graph.nodes[e.dst].label for e in graph.edges if e.back) == \
        ["circuit rounds 2", "repeat 2 times", "repeat 3 times"]
    # the nested repeat's exit is a back edge to the enclosing circuit
    assert ("loop", "loop", "exit", True) in edges(graph)


def test_global_declarations_run_before_the_first_session():
    graph = build_control_flow_graph(example("leg_day.lp"))
    (first,) = [e.dst for e in graph.edges if e.src == graph.start]
    block = graph.nodes[first]
    assert block.kind == "block" and block.session is None
    assert [(type(st).__name__, st.const) for st in block.stmts] == [("VarDecl", True)]
    assert [e.dst for e in graph.succ(first)] == [graph.sessions[0].entry]


# ---- individual constructs ------------------------------------------------
def test_straight_line_statements_form_one_block():
    graph = program(("monday", "var x : int = 1; x = 2; do Squat sets 3 reps 5; rest 60;"))
    (s,) = graph.sessions
    assert metrics(graph, s) == (3, 2, 0, 1)
    (block,) = [graph.nodes[i] for i in s.nodes if graph.nodes[i].kind == "block"]
    assert len(block.stmts) == 4


def test_if_without_else_false_edge_goes_to_next_statement():
    graph = program(("monday", "if (fatigue > 5) { rest 30; } rest 60;"))
    assert ("branch", "block", "false", False) in edges(graph)
    (false_edge,) = [e for e in graph.edges if e.kind == "false"]
    assert type(graph.nodes[false_edge.dst].stmts[0]).__name__ == "Rest"
    assert metrics(graph, graph.sessions[0])[3] == 2


def test_if_else_both_sides_join_the_next_statement():
    graph = program(("monday", "if (fatigue > 5) { rest 30; } else { rest 90; } rest 60;"))
    last = max(i for i, n in graph.nodes.items() if n.kind == "block")
    assert len(graph.pred(last)) == 2


def test_empty_then_branch_gives_two_edges_to_next_node():
    graph = program(("monday", "if (fatigue > 5) { } rest 60;"))
    assert sorted(k for _, _, k, _ in edges(graph) if k in ("true", "false")) == ["false", "true"]
    assert metrics(graph, graph.sessions[0])[3] == 2


def test_loop_has_body_back_and_exit_edges():
    graph = program(("monday", "repeat 3 times { do Squat sets 1 reps 5; } rest 60;"))
    assert ("loop", "block", "body", False) in edges(graph)
    assert ("block", "loop", "seq", True) in edges(graph)
    assert ("loop", "block", "exit", False) in edges(graph)


def test_empty_loop_body_is_a_self_loop():
    graph = program(("monday", "circuit rounds 2 { }"))
    (loop,) = [n.id for n in graph.nodes.values() if n.kind == "loop"]
    assert any(e.src == e.dst == loop and e.back and e.kind == "body" for e in graph.edges)


def test_empty_session_goes_from_entry_to_exit():
    graph = program(("monday", ""))
    (s,) = graph.sessions
    assert [(e.src, e.dst) for e in graph.succ(s.entry)] == [(s.entry, s.exit)]


def test_sessions_follow_calendar_order_not_source_order():
    graph = program(("thursday", "rest 1;"), ("monday", "rest 2;"))
    assert [s.day for s in graph.sessions] == ["monday", "thursday"]
    first, second = graph.sessions
    assert ("exit", "entry", "calendar", False) in edges(graph)
    assert [e.dst for e in graph.succ(first.exit)] == [second.entry]


@pytest.mark.skipif(find_dot() is None, reason="Graphviz is not installed")
def test_images_keep_characters_outside_the_windows_code_page(tmp_path):
    # Windows would send these as cp1252 and Graphviz would get garbage
    out = tmp_path / "g.svg"
    write_graph('digraph { a [label="Agachamento → Supino 💪"]; }', out)
    assert "Agachamento → Supino 💪" in out.read_text(encoding="utf-8")

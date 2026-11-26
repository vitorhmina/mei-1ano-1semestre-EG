import re
from collections import Counter
from pathlib import Path

import pytest

from liftplan import build_cfg, check
from liftplan.cfg import metrics, to_dot

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
VALID = ["valid.lp", "valid2.lp", "control.lp"]


def example(name):
    return (EXAMPLES / name).read_text(encoding="utf-8")


def program(*sessions, decls=""):
    """A valid program with one session per (day, body), all in week 1."""
    days = " ".join(f'{day} {{ session "S{i}" {{ {body} }} }}'
                    for i, (day, body) in enumerate(sessions))
    src = (f'program P {{ exercise Squat {{ category: "lower" }} {decls} '
           f'routine R {{ week 1 {{ {days} }} }} }}')
    assert check(src)[0] == []
    return build_cfg(src)


def edges(cfg, kind=None):
    """Edges as (src kind, dst kind, edge kind, back)."""
    return [(cfg.nodes[e.src].kind, cfg.nodes[e.dst].kind, e.kind, e.back)
            for e in cfg.edges if kind is None or e.kind == kind]


# ---- properties that must hold for every program ------------------------
@pytest.mark.parametrize("name", VALID)
def test_cyclomatic_complexity_is_decisions_plus_one(name):
    cfg = build_cfg(example(name))
    for s in cfg.sessions:
        _, _, dec, m = metrics(cfg, s)
        assert m == dec + 1
    _, _, dec, m = metrics(cfg)
    assert m == dec + 1


@pytest.mark.parametrize("name", VALID)
def test_every_node_is_on_a_path_from_entry_to_exit(name):
    cfg = build_cfg(example(name))
    for s in cfg.sessions:
        assert set(s.nodes) <= cfg.reachable(s.entry)
        assert set(s.nodes) <= cfg.reachable(s.exit, forward=False)
    assert set(cfg.nodes) == cfg.reachable(cfg.start) == cfg.reachable(cfg.end, forward=False)


@pytest.mark.parametrize("name", VALID)
def test_back_edges_return_to_a_loop_header(name):
    cfg = build_cfg(example(name))
    for e in cfg.edges:
        if e.back:
            assert cfg.nodes[e.dst].kind == "loop"
            assert e.dst in cfg.reachable(e.src) and e.src in cfg.reachable(e.dst)


@pytest.mark.parametrize("name", VALID)
def test_dot_output_has_every_node_and_edge(name):
    src = example(name)
    cfg = build_cfg(src)
    dot = to_dot(cfg, src)
    assert dot.startswith("digraph CFG {") and dot.rstrip().endswith("}")
    assert dot.count(" -> ") == len(cfg.edges)
    for nid in cfg.nodes:
        assert f"  n{nid} [label=" in dot


# a frame in the DOT text: its indentation (= nesting depth) and its label
FRAME = re.compile(r'^( *)subgraph cluster_\d+ \{\n *label="((?:[^"\\]|\\.)*)"', re.M)


def frames(dot):
    return [(len(indent) // 2, label) for indent, label in FRAME.findall(dot)]


@pytest.mark.parametrize("name, expected", [
    ("valid.lp", [(1, "routine Strength"),
                  (2, "week 1"), (3, "monday"), (4, r'session \"Lower\"'),
                                 (3, "thursday"), (4, r'session \"Upper\"'),
                  (2, "week 2"), (3, "monday"), (4, r'session \"Lower\"'),
                                 (3, "thursday"), (4, r'session \"Upper\"')]),
    ("valid2.lp", [(1, "routine Basics"), (2, "week 1"), (3, "monday"),
                   (4, r'session \"Morning\"'), (4, r'session \"Evening\"')]),
])
def test_dot_frames_nest_routine_week_day_session(name, expected):
    src = example(name)
    assert frames(to_dot(build_cfg(src), src)) == expected


# ---- the control-flow example -------------------------------------------
def test_control_example_shape():
    cfg = build_cfg(example("control.lp"))
    (s,) = cfg.sessions
    assert metrics(cfg, s) == (16, 21, 6, 7)
    kinds = Counter(cfg.nodes[i].kind for i in s.nodes)
    assert kinds == {"entry": 1, "exit": 1, "block": 8, "branch": 3, "loop": 3}
    assert sorted(cfg.nodes[e.dst].label for e in cfg.edges if e.back) == \
        ["circuit rounds 2", "repeat 2 times", "repeat 3 times"]
    # the nested repeat's exit is a back edge to the enclosing circuit
    assert ("loop", "loop", "exit", True) in edges(cfg)


def test_global_declarations_run_before_the_first_session():
    cfg = build_cfg(example("control.lp"))
    (first,) = [e.dst for e in cfg.edges if e.src == cfg.start]
    block = cfg.nodes[first]
    assert block.kind == "block" and block.session is None
    assert [st.data for st in block.stmts] == ["const_decl", "var_decl"]
    assert [e.dst for e in cfg.succ(first)] == [cfg.sessions[0].entry]


# ---- individual constructs ------------------------------------------------
def test_straight_line_statements_form_one_block():
    cfg = program(("monday", "var x : int = 1; x = 2; do Squat sets 3 reps 5; rest 60;"))
    (s,) = cfg.sessions
    assert metrics(cfg, s) == (3, 2, 0, 1)
    (block,) = [cfg.nodes[i] for i in s.nodes if cfg.nodes[i].kind == "block"]
    assert len(block.stmts) == 4


def test_if_without_else_false_edge_goes_to_next_statement():
    cfg = program(("monday", "if (fatigue > 5) { rest 30; } rest 60;"))
    assert ("branch", "block", "false", False) in edges(cfg)
    (false_edge,) = [e for e in cfg.edges if e.kind == "false"]
    assert cfg.nodes[false_edge.dst].stmts[0].data == "rest"
    assert metrics(cfg, cfg.sessions[0])[3] == 2


def test_if_else_both_sides_join_the_next_statement():
    cfg = program(("monday", "if (fatigue > 5) { rest 30; } else { rest 90; } rest 60;"))
    last = max(i for i, n in cfg.nodes.items() if n.kind == "block")
    assert len(cfg.pred(last)) == 2


def test_empty_then_branch_gives_two_edges_to_next_node():
    cfg = program(("monday", "if (fatigue > 5) { } rest 60;"))
    assert sorted(k for _, _, k, _ in edges(cfg) if k in ("true", "false")) == ["false", "true"]
    assert metrics(cfg, cfg.sessions[0])[3] == 2


def test_loop_has_body_back_and_exit_edges():
    cfg = program(("monday", "repeat 3 times { do Squat sets 1 reps 5; } rest 60;"))
    assert ("loop", "block", "body", False) in edges(cfg)
    assert ("block", "loop", "seq", True) in edges(cfg)
    assert ("loop", "block", "exit", False) in edges(cfg)


def test_empty_loop_body_is_a_self_loop():
    cfg = program(("monday", "circuit rounds 2 { }"))
    (loop,) = [n.id for n in cfg.nodes.values() if n.kind == "loop"]
    assert any(e.src == e.dst == loop and e.back and e.kind == "body" for e in cfg.edges)


def test_empty_session_goes_from_entry_to_exit():
    cfg = program(("monday", ""))
    (s,) = cfg.sessions
    assert [(e.src, e.dst) for e in cfg.succ(s.entry)] == [(s.entry, s.exit)]


def test_sessions_follow_calendar_order_not_source_order():
    cfg = program(("thursday", "rest 1;"), ("monday", "rest 2;"))
    assert [s.day for s in cfg.sessions] == ["monday", "thursday"]
    first, second = cfg.sessions
    assert ("exit", "entry", "calendar", False) in edges(cfg)
    assert [e.dst for e in cfg.succ(first.exit)] == [second.entry]

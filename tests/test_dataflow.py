"""The data-flow analysis over the control-flow graph (liftplan/analysis/dataflow.py)."""
from pathlib import Path

import pytest

from liftplan import build_control_flow_graph, check, parser, volume_ranges
from liftplan.analysis.dataflow import GraphRun
from liftplan.analysis.volume_range import LIMIT, VolumeAnalysis

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def program(body, decls=""):
    src = (f'program P {{ exercise Squat {{ category: "legs" }} {decls} '
           f'routine R {{ week 1 {{ monday {{ session "S" {{ {body} }} }} '
           f'friday {{ session "T" {{ do Squat sets 1 reps 1 load w; }} }} }} }} }}')
    assert check(src)[0] == [], src
    return src


def both(src):
    """Session volumes from the graph run and from the tree walk."""
    tree = parser.parse(src)
    graph = [(s.volume.lo, s.volume.hi) for s in volume_ranges(tree).sessions]
    walk = [(s.volume.lo, s.volume.hi) for s in VolumeAnalysis().run(tree).sessions]
    return graph, walk


# ---- the graph run gives the same volumes as walking the tree ----------------
@pytest.mark.parametrize("name", ["gym_split.lp", "home_workout.lp", "leg_day.lp", "dead_code.lp", "editor_demo.lp"])
def test_same_volumes_as_the_tree_on_the_examples(name):
    graph, walk = both((EXAMPLES / name).read_text(encoding="utf-8"))
    assert graph == walk


@pytest.mark.parametrize("body", [
    "if (fatigue > 5) { w = 80.0; } else { w = 90.0; } do Squat sets 3 reps 5 load w;",
    "if (last_rpe > 11.0) { w = 1000.0; }",                       # never true
    "repeat 3 times { do Squat sets 1 reps 5 load w; if (last_rpe > 8.0) { w = w - 5.0; } "
    "else { w = w + 2.5; } }",
    "var n : int = 2; if (fatigue > 5) { n = 4; } repeat n times { do Squat sets 1 reps 1 load w; }",
    "repeat 2 times { circuit rounds 2 { do Squat sets 1 reps 2 load w; w = w + 1.0; } }",
    "repeat 0 times { w = 0.0; }",
    f"repeat {LIMIT + 1} times {{ do Squat sets 1 reps 1 load 5; w = w + 1.0; }}",
    "var w : float = 10.0; do Squat sets 1 reps 1 load w;",       # hides the global w
])
def test_same_volumes_as_the_tree(body):
    graph, walk = both(program(body, "var w : float = 60.0;"))
    assert graph == walk


# ---- how it works -----------------------------------------------------------
def test_a_local_variable_hides_the_global_one():
    # the session's own w is a different variable: the global w (60) is
    # what friday's session gets, not the local 10 + 1
    src = program("var w : float = 10.0; w = w + 1.0;", "var w : float = 60.0;")
    friday = volume_ranges(parser.parse(src)).sessions[1]
    assert (friday.volume.lo, friday.volume.hi) == (60, 60)


def run_on(src):
    graph = build_control_flow_graph(src)
    return graph, GraphRun(graph).run()


def test_an_impossible_condition_cuts_its_edge():
    graph, run = run_on(program("if (fatigue > 10) { rest 1; }", "var w : float = 60.0;"))
    (branch,) = [n for n in graph.nodes.values() if n.kind == "branch"]
    assert (branch.id, "false") in run.taken
    assert (branch.id, "true") not in run.taken
    (inside,) = [e.dst for e in graph.edges if e.src == branch.id and e.kind == "true"]
    assert inside not in run.reached


def test_loops_are_followed_round_by_round():
    # if the rounds were mixed up at the loop header, w would be a range here
    src = program("repeat 3 times { w = w + 10.0; }", "var w : float = 60.0;")
    sessions = volume_ranges(parser.parse(src)).sessions
    assert (sessions[1].volume.lo, sessions[1].volume.hi) == (90, 90)


def test_values_flow_along_the_calendar_edges():
    src = program("w = 100.0;", "var w : float = 60.0;")
    friday = volume_ranges(parser.parse(src)).sessions[1]
    assert (friday.volume.lo, friday.volume.hi) == (100, 100)

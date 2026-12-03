"""Dead code: parts of a plan that can never run.

  - a branch of an if whose condition always comes out the same
    (e.g. `fatigue > 10`, when fatigue only goes up to 10)
  - a repeat or circuit that goes round 0 times

We run the data-flow analysis over the control-flow graph (dataflow.py).
It only follows an edge when it can be taken: the true edge of an if only
if the condition can be true, the body edge of a loop only if it can go
round at least once. So an edge that's never followed leads to code that
never runs. We report the if or loop where that edge starts; whatever is
behind it isn't reached at all, so it doesn't get a warning of its own.

These are warnings, not errors: the program is still valid.
"""
from ..flow_graph.control_flow import build_control_flow_graph
from .dataflow import GraphRun


def dead_code(tree, source=""):
    """Warnings for the code that can never run, as "line N: warning: ..."."""
    graph = build_control_flow_graph(source, tree)
    run = GraphRun(graph, tree).run()
    found = []
    for node in graph.nodes.values():
        if node.id not in run.reached:
            continue                    # inside something that's already dead
        line = node.tree.meta.line if node.tree is not None else None
        if node.kind == "branch":
            has_else = len(node.tree.children) == 3
            true_taken = (node.id, "true") in run.taken
            false_taken = (node.id, "false") in run.taken
            if not true_taken and has_else:
                found.append((line, "the condition is always false, so only the else part runs"))
            elif not true_taken:
                found.append((line, "the condition is always false, so this if never runs"))
            elif not false_taken and has_else:
                found.append((line, "the condition is always true, so the else part never runs"))
        elif node.kind == "loop" and (node.id, "body") not in run.taken:
            found.append((line, f"this {node.tree.data} runs 0 times, so its body never runs"))
    return [f"line {line}: warning: {what}" for line, what in sorted(found)]

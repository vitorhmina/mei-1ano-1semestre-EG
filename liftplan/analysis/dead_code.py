"""Dead code: parts of a plan that can never run, such as an if whose
condition is always the same (`fatigue > 10`, when fatigue tops out at 10)
or a loop that goes round 0 times.

The walk in graph_walk.py only follows edges that can be taken, so an edge
it never follows leads to dead code. We warn once, at the if or loop
where it starts. These are warnings: the program is still valid.

Why a warning here is always right: the walk over-approximates. It follows
an edge whenever there is *any* chance it could be taken (the intervals are
sound, see volume_range.py). So if even the walk never followed an edge, no
real run can follow it either. The other way round is not guaranteed: some
dead code can slip through when the intervals are too wide (report, 7.2).
In other words, no false alarms, but possibly some missed cases.
"""
from ..intermediate_representations.control_flow import build_control_flow_graph
from .graph_walk import GraphRun


def dead_code(program):
    """Warnings for the code that can never run, as "line N: warning: ..."."""
    found = [(where.pos.line, what) for where, what in dead_code_found(program)]
    return [f"line {line}: warning: {what}" for line, what in sorted(found)]


def dead_code_found(program):
    """[(the If, Repeat or Circuit of the AST, what's wrong)], for the editor,
    which needs the whole position and not only the line."""
    graph = build_control_flow_graph(program)
    run = GraphRun(graph).run()
    found = []
    for node in graph.nodes.values():
        if node.id not in run.reached:
            continue                    # inside something that's already dead
        # (an if that is always true and has no else isn't reported: everything
        # in it runs, the condition is just unnecessary)
        if node.kind == "branch":
            has_else = node.stmt.otherwise is not None
            true_taken = (node.id, "true") in run.taken
            false_taken = (node.id, "false") in run.taken
            if not true_taken and has_else:
                found.append((node.stmt, "the condition is always false, so only the else part runs"))
            elif not true_taken:
                found.append((node.stmt, "the condition is always false, so this if never runs"))
            elif not false_taken and has_else:
                found.append((node.stmt, "the condition is always true, so the else part never runs"))
        elif node.kind == "loop" and (node.id, "body") not in run.taken:
            found.append((node.stmt, f"this {type(node.stmt).__name__.lower()} runs 0 times, so its body never runs"))
    return found

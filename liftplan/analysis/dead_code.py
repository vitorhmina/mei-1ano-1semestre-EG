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

Because there are no false alarms, the dead code can also be *removed*
(`removal` and `remove_dead_code` below): the program that's left runs
exactly like the old one, with the same volume ranges. It's a small
program transformation driven by the analysis, used by the `remove-dead-code`
command and by the editor's quick fix.
"""
import textwrap

from .. import ast
from ..checker import check_program
from ..intermediate_representations.control_flow import build_control_flow_graph
from .graph_walk import GraphRun

# The messages, also used to tell which part of an if is kept on removal
NEVER_RUNS = "the condition is always false, so this if never runs"
ONLY_ELSE = "the condition is always false, so only the else part runs"
NO_ELSE = "the condition is always true, so the else part never runs"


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
                found.append((node.stmt, ONLY_ELSE))
            elif not true_taken:
                found.append((node.stmt, NEVER_RUNS))
            elif not false_taken and has_else:
                found.append((node.stmt, NO_ELSE))
        elif node.kind == "loop" and (node.id, "body") not in run.taken:
            found.append((node.stmt, f"this {type(node.stmt).__name__.lower()} runs 0 times, so its body never runs"))
    return found


# ---- removing it ----------------------------------------------------------------
# We edit the text, not the AST: going through the AST and the pretty-printer
# (the `format` command) would lose every comment in the file. Only whole
# lines are replaced, so the rest of the file stays exactly as it was written.

def removal(stmt, message, lines):
    """How to take one piece of dead code out: (first line, last line, the
    lines to put in their place), lines counted from 1. `lines` is the text
    split into lines, without line ends.

    - an if that never runs, or a loop that runs 0 times, goes away;
    - an if with one dead branch is replaced by the branch that does run,
      one indent level out (its block becomes part of the enclosing block).

    None when the statement shares a line with something else: cutting part of
    a line could leave something odd behind, so we leave that one alone."""
    pos = stmt.pos
    before = lines[pos.line - 1][:pos.column - 1]
    after = lines[pos.end_line - 1][pos.end_column - 1:]
    if before.strip() or not (after.strip() == "" or after.strip().startswith("//")):
        return None

    kept = {ONLY_ELSE: getattr(stmt, "otherwise", None), NO_ELSE: getattr(stmt, "then", None)}.get(message)
    if kept is None or kept.pos is None:        # nothing kept, or an empty block
        return pos.line, pos.end_line, []
    if inner_names_clash(stmt, kept):
        return None
    return pos.line, pos.end_line, reindent(inside(kept.pos, lines), before)


def inner_names_clash(stmt, kept):
    """Moving a block's statements out of it moves its declarations into the
    enclosing block, where the same name may already be taken. We don't have
    the enclosing block here, so we play safe: a kept block that declares
    anything is left alone (it's rare in a plan)."""
    return any(isinstance(inner, ast.VarDecl) for inner in kept.stmts)


def inside(block, lines):
    """The lines between a block's { and }."""
    if block.line == block.end_line:            # `{ rest 1 min; }` on one line
        return [lines[block.line - 1][block.column:block.end_column - 2]]
    return ([lines[block.line - 1][block.column:]]          # after the {: maybe a comment
            + lines[block.line:block.end_line - 1]
            + [lines[block.end_line - 1][:block.end_column - 2]])    # before the }


def reindent(found, indent):
    """The block's lines, at the indentation of the statement they replace."""
    first, rest = found[0].strip(), textwrap.dedent("\n".join(found[1:])).split("\n")
    body = ([first] if first else []) + rest
    while body and not body[-1].strip():
        body.pop()
    return [indent + line if line.strip() else "" for line in body]


def remove_dead_code(text):
    """The program without its dead code: (new text, how many pieces were
    removed, warnings for the ones left in place).

    One piece at a time, analysing again after each: pieces can sit inside one
    another (a dead if inside the else that is kept), and after the first edit
    the positions of the second have moved. We always take the last piece in
    the file, so the one we edit never contains another one we still need.
    Removing dead code never creates new dead code (the reachable part doesn't
    change), so this ends."""
    removed = 0
    while True:
        lines = text.replace("\r\n", "\n").split("\n")
        program = ast.parse(text)
        errors = check_program(program).errors
        if errors:                  # only a valid program has dead code to speak of
            raise ValueError("; ".join(errors))
        program.checked = True
        found = dead_code_found(program)
        edits = [(stmt, change) for stmt, message in found
                 if (change := removal(stmt, message, lines)) is not None]
        if not edits:
            left = sorted((stmt.pos.line, message) for stmt, message in found)
            return text, removed, [f"line {line}: warning: {what} (left in place)" for line, what in left]
        _, (first, last, new) = max(edits, key=lambda edit: edit[0].pos.start)
        lines[first - 1:last] = new
        text = "\n".join(lines)
        removed += 1

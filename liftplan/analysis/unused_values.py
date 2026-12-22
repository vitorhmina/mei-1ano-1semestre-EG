"""Unused values: a variable is given a value that nothing ever reads.

    var bench : float = 60.0;
    bench = 62.5;            <- warning: never used, the next line replaces it
    bench = 65.0;
    do BenchPress sets 3 reps 8 load bench kg;

For a coach this is almost always a slip: a weight that is changed but no
exercise uses, or a value that is overwritten before anyone reads it.

This is where the data-flow graph (intermediate_representations/data_flow.py)
earns its keep. Its arrows go from each statement that gives a variable a
value to every statement that may read that value. So a `var`, `const` or
assignment with *no* arrow leaving it is a value nobody reads: in data-flow
terms a "dead store" (reaching definitions read the other way round: the
def-use chain of that definition is empty).

Why a warning is always right: the graph follows every path of the CFG, even
paths whose condition can never be true. It may see a read that never really
happens, so it can miss an unused value, but it never invents one: if not even
one path reads the value, no run of the program does.
"""
from .. import ast
from ..checker import elaborate
from ..intermediate_representations.data_flow import build_data_flow_graph


def unused_values_found(program):
    """[(the VarDecl or Assign of the AST, what's wrong)], in source order."""
    program = elaborate(program)            # once, so the graph and we share one AST
    graph = build_data_flow_graph(program)
    has_reader = {source for source, _ in graph.edges}

    # Exercise attributes (`category: focus`) can read a constant, but exercise
    # declarations don't run, so they're not in the graph: count those reads
    # separately. `read_anywhere` tells "never used at all" from "this
    # particular value isn't used".
    read_by_exercises = {id(name.decl) for exercise in ast.find_all(program, ast.Exercise)
                         for name in ast.find_all(exercise, ast.Name)}
    read_anywhere = {id(name.decl) for name in ast.find_all(program, ast.Name)}

    found = []
    for node in graph.nodes.values():
        stmt = node.stmt
        if not isinstance(stmt, (ast.VarDecl, ast.Assign)) or node.id in has_reader:
            continue
        decl = stmt if isinstance(stmt, ast.VarDecl) else stmt.decl
        if stmt is decl and id(decl) in read_by_exercises:
            continue                        # its first value is read by an exercise
        if id(decl) not in read_anywhere:
            kind = "constant" if decl.const else "variable"
            message = f"{kind} '{decl.name}' is never used"
        else:
            message = f"this value of '{decl.name}' is never used (nothing reads it before it changes again or the plan ends)"
        found.append((stmt, message))
    return sorted(found, key=lambda item: (item[0].pos.line, item[0].pos.column))


def unused_values(program):
    """Warnings for values nobody reads, as "line N: warning: ..."."""
    return [f"line {stmt.pos.line}: warning: {what}" for stmt, what in unused_values_found(program)]

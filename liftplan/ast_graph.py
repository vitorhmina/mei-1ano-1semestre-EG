"""Draws the AST for Graphviz: `python -m liftplan ast FILE -o x.svg`.

One box per node with its values (and its type, for expressions), one
arrow per child labelled with its field (`cond`, `then`, ...). Colours
separate structure, statements and expressions.
"""
from dataclasses import fields, is_dataclass

from . import ast

STRUCTURE = (ast.Program, ast.Exercise, ast.Attribute, ast.Routine, ast.Week, ast.Day, ast.Session)
EXPRESSIONS = (ast.IntLit, ast.FloatLit, ast.StrLit, ast.BoolLit, ast.Name, ast.Binary, ast.Unary)

COLOURS = {
    "structure": "#dbe8f6",
    "statement": "#fde9c8",
    "expression": "#e3f1df",
    "other": "#eeeeee",
}


def layer(node):
    """Which colour a node gets."""
    if isinstance(node, STRUCTURE):
        return "structure"
    if isinstance(node, EXPRESSIONS):
        return "expression"
    if isinstance(node, (ast.Block, ast.Quantity)):
        return "other"
    return "statement"


def _escape(text):
    """Make text safe to put inside a DOT label."""
    return str(text).replace("\\", "\\\\").replace('"', '\\"')


def label(node):
    """What's written in the box: the node and its plain values, and for an
    expression the type the checker gave it (when it has been checked)."""
    text = _label(node)
    if isinstance(node, EXPRESSIONS) and node.type is not None:
        text += f"\\n: {node.type}"
    return text


def _label(node):
    """The kind of node and its plain values, e.g. `Perform\\nexercise: Squat`."""
    if isinstance(node, ast.StrLit):
        return _escape(f'"{node.value}"')
    if isinstance(node, (ast.IntLit, ast.FloatLit)):
        return ast.expression(node)
    if isinstance(node, ast.BoolLit):
        return "true" if node.value else "false"
    if isinstance(node, ast.Name):
        return node.name
    if isinstance(node, (ast.Binary, ast.Unary)):
        return node.op
    lines = [type(node).__name__]
    for f in fields(node):
        if not f.compare:
            continue                        # positions
        value = getattr(node, f.name)
        if value is None or is_dataclass(value) or isinstance(value, list):
            continue
        if isinstance(value, bool):
            if value:
                lines.append(f.name)        # const
            continue
        lines.append(f"{f.name}: {value}")
    if isinstance(node, ast.VarDecl):
        lines[0] = "ConstDecl" if node.const else "VarDecl"
        lines = [line for line in lines if line != "const"]
    return "\\n".join(_escape(line) for line in lines)


def children(node):
    """[(field name, child)], in the order of the fields; a list gives one
    arrow per item."""
    found = []
    for f in fields(node):
        if not f.compare:
            continue                        # positions: not part of the tree
        value = getattr(node, f.name)
        if is_dataclass(value):
            found.append((f.name, value))
        elif isinstance(value, list):
            found.extend((f.name, item) for item in value)
    return found


def to_dot(root):
    """The tree as Graphviz DOT text."""
    out = ["digraph AST {",
           '  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11];',
           '  edge [fontname="Helvetica", fontsize=9, color="#555555", fontcolor="#555555"];',
           "  ordering=out;"]
    counter = 0

    def visit(node):
        """Draw a node and everything under it."""
        nonlocal counter
        me = f"n{counter}"
        counter += 1
        shape = ', shape=ellipse' if layer(node) == "expression" else ""
        out.append(f'  {me} [label="{label(node)}", fillcolor="{COLOURS[layer(node)]}"{shape}];')
        for name, child in children(node):
            them = visit(child)
            out.append(f'  {me} -> {them} [label="{name}"];')
        return me

    visit(root)
    out.append("}")
    return "\n".join(out) + "\n"


def find_session(program, name):
    """The session with this name, or None."""
    for decl in program.decls:
        if isinstance(decl, ast.Routine):
            for week in decl.weeks:
                for day in week.days:
                    for session in day.sessions:
                        if session.name == name:
                            return session
    return None

"""Data-flow graph (DFG) of a LiftPlan program: where each value comes from.

An arrow from `squat_weight = squat_weight - 5.0` to `do Squat ...` means
that set may use the weight from that assignment. With an if or a loop in
between, a value can come from several places, so there are several arrows.

To find them we follow the control-flow graph, remembering which statement
last set each variable. Every path counts, even one whose condition can
never be true.

This is the textbook *reaching definitions* analysis (a forward "may"
analysis): a definition (var/assignment) reaches a point if there is some
path from it to that point that doesn't set the variable again. In the usual
gen/kill terms, `after` below is the transfer function: an assignment to x
kills every other definition of x and generates itself; at a meeting point
the sets are joined with union. The DFG is then just "draw an arrow from each
definition that reaches a statement to that statement, if it reads the
variable" (the def-use chains).
"""
from collections import deque
from dataclasses import dataclass, field

from .. import ast
from .control_flow import CODE_FONT, Session, _escape, build_control_flow_graph


@dataclass
class Node:
    """One box of the graph: a statement, or a value the athlete gives."""
    id: int
    kind: str                   # athlete (last_rpe, fatigue), value, exercise or decision
    label: str
    stmt: object = None         # None for last_rpe and fatigue
    session: Session = None     # None outside the sessions


@dataclass
class DataFlowGraph:
    """The whole graph."""
    program: str
    nodes: dict = field(default_factory=dict)       # id -> Node
    edges: list = field(default_factory=list)       # (from id, to id), each once


def statements(cfg_node):
    """The statements of a CFG node; an if or loop counts as one."""
    return [cfg_node.stmt] if cfg_node.stmt is not None else cfg_node.stmts


def names_read(stmt):
    """The variables a statement reads. For an if or loop, only its first line."""
    if isinstance(stmt, ast.If):
        stmt = stmt.cond
    elif isinstance(stmt, ast.Repeat):
        stmt = stmt.count
    elif isinstance(stmt, ast.Circuit):
        stmt = stmt.rounds
    return ast.find_all(stmt, ast.Name)


# What we remember along the way is a set of pairs: (variable, statement that
# set it). Both are kept by id(), so two variables called `w` don't get mixed up.

def after(stmt, values):
    """The pairs after a statement: setting a variable replaces its old value."""
    if not isinstance(stmt, (ast.VarDecl, ast.Assign)):
        return values
    variable = id(stmt if isinstance(stmt, ast.VarDecl) else stmt.decl)
    return {pair for pair in values if pair[0] != variable} | {(variable, id(stmt))}


def values_leaving(cfg):
    """{CFG node id: the pairs when it's done}. Loops send values back up, so
    we go over the nodes again until nothing changes."""
    # A worklist algorithm: when a node's result changes, its successors go back
    # on the list. It always stops, because the sets only ever grow and there are
    # finitely many (variable, statement) pairs: this is the fixed point.
    leaving = {node_id: set() for node_id in cfg.nodes}
    todo = deque(cfg.nodes)
    while todo:
        node_id = todo.popleft()
        values = set().union(*(leaving[edge.src] for edge in cfg.pred(node_id)))
        for stmt in statements(cfg.nodes[node_id]):
            values = after(stmt, values)
        if values != leaving[node_id]:
            leaving[node_id] = values
            todo.extend(edge.dst for edge in cfg.succ(node_id))
    return leaving


def kind_of(stmt):
    """Does the statement set a value, is it part of the workout, or is it a decision?"""
    if isinstance(stmt, (ast.VarDecl, ast.Assign)):
        return "value"
    return "exercise" if isinstance(stmt, (ast.Perform, ast.Rest)) else "decision"


def build_data_flow_graph(program):
    """The data-flow graph of a valid program (source text or AST).
    Statements that neither set nor read a variable are left out."""
    cfg = build_control_flow_graph(program)
    leaving = values_leaving(cfg)
    graph = DataFlowGraph(cfg.program)
    node_ids = {}               # id(statement or builtin) -> node id

    def add(thing, *details):
        """Add a node and remember its number."""
        node_ids[id(thing)] = len(graph.nodes) + 1
        graph.nodes[node_ids[id(thing)]] = Node(node_ids[id(thing)], *details)

    # all the nodes first: in a loop, a value can be used above where it's set
    for cfg_node in cfg.nodes.values():
        for stmt in statements(cfg_node):
            names = names_read(stmt)
            for name in names:
                if isinstance(name.decl, ast.Builtin) and id(name.decl) not in node_ids:
                    add(name.decl, "athlete", name.name)
            if names or kind_of(stmt) == "value":
                label = f"L{stmt.pos.line}  {ast.statement_text(stmt)}"
                add(stmt, kind_of(stmt), label, stmt, cfg_node.session)

    for cfg_node in cfg.nodes.values():
        # a loop works out its count once, on the way in, so what its own body
        # sets doesn't matter there
        incoming = [edge for edge in cfg.pred(cfg_node.id) if not edge.back]
        values = set().union(*(leaving[edge.src] for edge in incoming))
        for stmt in statements(cfg_node):
            sources = set()
            for name in names_read(stmt):
                if isinstance(name.decl, ast.Builtin):
                    sources.add(node_ids[id(name.decl)])
                else:
                    sources |= {node_ids[setter] for variable, setter in values
                                if variable == id(name.decl)}
            graph.edges += [(source, node_ids[id(stmt)]) for source in sorted(sources)]
            values = after(stmt, values)
    return graph


# --- drawing with Graphviz ---

NODE_STYLE = {
    "athlete":  'shape=oval, style=filled, fillcolor="#e8eef7"',
    "value":    f'shape=box, style="rounded,filled", fillcolor="#ffffff", {CODE_FONT}',
    "exercise": f'shape=box, style=filled, fillcolor="#e3f4e8", {CODE_FONT}',
    "decision": f'shape=box, style=filled, fillcolor="#fff4d6", {CODE_FONT}',
}


def to_dot(graph):
    """The graph as Graphviz DOT text, with a frame around each session."""
    out = ["digraph DFG {",
           '  graph [fontname="Helvetica", fontsize=11, nodesep=0.35, ranksep=0.5];',
           '  node  [fontname="Helvetica", fontsize=10, margin="0.14,0.10"];']
    frames = {}                 # id(session) -> (session, its lines)
    for node in graph.nodes.values():
        line = f'n{node.id} [label="{_escape(node.label)}", {NODE_STYLE[node.kind]}];'
        if node.session is None:
            out.append("  " + line)
        else:
            frames.setdefault(id(node.session), (node.session, []))[1].append(line)
    for number, (session, lines) in enumerate(frames.values()):
        out.append(f"  subgraph cluster_{number} {{")
        out.append(f'    label="{_escape(session.title)}"; labeljust=l; style=rounded; color="#bbbbbb";')
        out += ["    " + line for line in lines]
        out.append("  }")
    out += [f"  n{source} -> n{target};" for source, target in graph.edges]
    out.append("}")
    return "\n".join(out) + "\n"

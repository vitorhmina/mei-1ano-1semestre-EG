"""Control-flow graph (CFG) of a LiftPlan program.

The program runs like a calendar: the global declarations first, then every
session in calendar order (week by week, Monday to Sunday). Each session gets
its own entry and exit node, and the exit of one session is linked to the
entry of the next one, so global variables carry over from session to session.

Node kinds:   start, end (the program), entry, exit (a session),
              block (a run of simple statements), branch (an if),
              loop (the header of a repeat or circuit)
Edge kinds:   seq, true, false, body (into a loop), exit (out of a loop),
              calendar (from one session to the next)

There are no join nodes after an if: whatever comes next is linked straight
to the open ends of both branches.

Metrics per session: N nodes, E edges, the number of decisions (branch and
loop nodes) and the cyclomatic complexity M = E - N + 2.

Why the sessions are chained in calendar order: the analyses (analysis/) need
to know what value a global variable has when a session starts, and that
depends on everything that ran before it. Chaining the sessions turns the
whole plan into one graph with one start and one end, so a standard forward
data-flow analysis over it gives the answer.

M is McCabe's cyclomatic complexity: the number of independent paths through
a session. For a graph with one entry and one exit where every decision has
two ways out, it is always decisions + 1, which the tests check.
"""
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from itertools import count, groupby
from pathlib import Path

from .. import ast
from ..checker import elaborate

# statements that never change the flow; they're grouped into blocks
# (the classic "basic blocks": straight-line code with one way in and one way out)
SIMPLE = (ast.VarDecl, ast.Assign, ast.Perform, ast.Rest)
DECISIONS = {"branch", "loop"}


@dataclass
class Session:
    """A session and the nodes that belong to it."""
    routine: str
    week: int
    day: str
    name: str
    entry: int = None
    exit: int = None
    nodes: list = field(default_factory=list)   # node ids, entry and exit included

    @property
    def title(self):
        return f'{self.routine} / week {self.week} / {self.day} / "{self.name}"'


@dataclass(eq=False)
class Node:
    """One box of the graph."""
    id: int
    kind: str
    label: str = ""
    stmts: list = field(default_factory=list)   # only used by blocks: their AST statements
    stmt: object = None                         # the If / Repeat / Circuit a branch or loop comes from
    session: Session = None                     # None for start and end and global blocks


@dataclass
class Edge:
    """One arrow of the graph."""
    src: int
    dst: int
    kind: str
    back: bool = False          # goes back to the header of a loop


class ControlFlowGraph:
    """The whole graph."""

    def __init__(self, program):
        self.program = program
        self.nodes = {}         # id -> Node
        self.edges = []
        self.sessions = []
        self.start = None
        self.end = None

    def succ(self, node_id):
        """The arrows that leave a node."""
        return [e for e in self.edges if e.src == node_id]

    def pred(self, node_id):
        """The arrows that reach a node."""
        return [e for e in self.edges if e.dst == node_id]

    def reachable(self, node_id, forward=True):
        """Every node you can get to from node_id (or, going backwards,
        every node that can get to it)."""
        seen = {node_id}
        todo = [node_id]
        while todo:
            current = todo.pop()
            edges = self.succ(current) if forward else self.pred(current)
            for edge in edges:
                other = edge.dst if forward else edge.src
                if other not in seen:
                    seen.add(other)
                    todo.append(other)
        return seen


class _GraphBuilder:
    """Builds the control-flow graph of one program.

    While building, the "open ends" are the edges that still need somewhere to
    go: a list of (node id, edge kind). Each statement takes the open ends,
    links them to its first node and hands back its own open ends.

    This is the same idea as backpatching in a compiler: when we finish an if
    we don't know yet what comes after it, so we keep the loose ends of both
    branches and link them once the next node exists. It is also why we need
    no join node after an if.
    """

    def __init__(self):
        self.graph = None
        self.session = None     # the session we're building, if any
        self.loops = []         # headers of the loops we're inside (for back edges)

    def new_node(self, kind, **attrs):
        """Add a node, and put it in the current session."""
        node_id = len(self.graph.nodes) + 1
        self.graph.nodes[node_id] = Node(node_id, kind, session=self.session, **attrs)
        if self.session:
            self.session.nodes.append(node_id)
        return node_id

    def connect(self, open_ends, target):
        """Link the open ends to a node."""
        # an edge into the header of a loop we're still inside is a back edge
        # (the end of the body going round again); it's drawn dashed
        for source_id, kind in open_ends:
            is_back_edge = target in self.loops
            self.graph.edges.append(Edge(source_id, target, kind, back=is_back_edge))

    def statements(self, stmts, open_ends):
        """Add a list of statements after open_ends; return the new open ends."""
        block = None            # the current block, while it can still grow
        for stmt in stmts:
            if isinstance(stmt, SIMPLE):
                if block is None:
                    block = self.new_node("block")
                    self.connect(open_ends, block)
                    open_ends = [(block, "seq")]
                self.graph.nodes[block].stmts.append(stmt)
            elif isinstance(stmt, ast.If):
                block = None
                open_ends = self.if_statement(stmt, open_ends)
            else:
                block = None
                open_ends = self.loop_statement(stmt, open_ends)
        return open_ends

    def if_statement(self, stmt, open_ends):
        """Add an if, with a path for true and one for false."""
        branch = self.new_node("branch", label=ast.statement_text(stmt), stmt=stmt)
        self.connect(open_ends, branch)

        ends = self.statements(stmt.then.stmts, [(branch, "true")])
        if stmt.otherwise is not None:
            ends += self.statements(stmt.otherwise.stmts, [(branch, "false")])
        else:
            # no else: the false edge goes straight on to the next statement
            ends.append((branch, "false"))
        return ends

    def loop_statement(self, stmt, open_ends):
        """Add a loop: its body goes back to the top, until it's done."""
        header = self.new_node("loop", label=ast.statement_text(stmt), stmt=stmt)
        self.connect(open_ends, header)

        # the end of the body goes back to the header
        self.loops.append(header)
        body_ends = self.statements(stmt.body.stmts, [(header, "body")])
        self.connect(body_ends, header)
        self.loops.pop()
        return [(header, "exit")]

    def build(self, program):
        """Add the whole program, in the order it runs."""
        self.graph = ControlFlowGraph(program.name)
        self.graph.start = self.new_node("start", label=f"program {program.name}")
        open_ends = [(self.graph.start, "seq")]

        # Global declarations that come one after another share a block.
        # Exercise declarations don't run, so they're not in the graph.
        pending_decls = []
        for decl in program.decls:
            if isinstance(decl, ast.VarDecl):
                pending_decls.append(decl)
            elif isinstance(decl, ast.Routine):
                open_ends = self.statements(pending_decls, open_ends)
                pending_decls = []
                for week, day, session in ast.sessions_in_order(decl):
                    info = Session(decl.name, week, day, session.name)
                    open_ends = self.session_graph(info, session.body, open_ends)

        open_ends = self.statements(pending_decls, open_ends)
        self.graph.end = self.new_node("end", label="end of program")
        self.connect(open_ends, self.graph.end)
        return self.graph

    def session_graph(self, session, block, open_ends):
        """Add one session, between its own entry and exit."""
        self.session = session
        session.entry = self.new_node("entry", label="entry")
        self.connect(open_ends, session.entry)
        body_ends = self.statements(block.stmts, [(session.entry, "seq")])
        session.exit = self.new_node("exit", label="exit")
        self.connect(body_ends, session.exit)
        self.session = None
        self.graph.sessions.append(session)
        return [(session.exit, "calendar")]


def build_control_flow_graph(program):
    """The control-flow graph of a program: its checked AST (or the source
    text, which gets parsed and checked first)."""
    return _GraphBuilder().build(elaborate(program))


def metrics(graph, session=None):
    """(N, E, decisions, M) for one session, or for the whole program."""
    if session:
        ids = set(session.nodes)
    else:
        ids = set(graph.nodes)
    n = len(ids)
    # only edges inside the set count: for a session this leaves out the
    # calendar edges to the previous and next sessions
    e = sum(1 for edge in graph.edges if edge.src in ids and edge.dst in ids)
    decisions = sum(1 for i in ids if graph.nodes[i].kind in DECISIONS)
    return n, e, decisions, e - n + 2


def metrics_table(graph):
    """The metrics of every session as a text table."""
    rows = [(session.title, *metrics(graph, session)) for session in graph.sessions]
    rows.append(("whole program", *metrics(graph)))
    width = max(len(row[0]) for row in rows)
    lines = [f"{'session':<{width}}  {'N':>4} {'E':>4} {'dec':>4} {'M':>4}"]
    for title, n, e, d, m in rows:
        lines.append(f"{title:<{width}}  {n:>4} {e:>4} {d:>4} {m:>4}")
    return "\n".join(lines)


# --- drawing with Graphviz ---

# Code is drawn in Courier on purpose: any monospace font a viewer swaps in is
# at most as wide as Courier, so the text never spills out of its box.
CODE_FONT = 'fontname="Courier"'

NODE_STYLE = {
    "start":  'shape=oval, style="filled,bold", fillcolor="#e8eef7"',
    "end":    'shape=oval, style="filled,bold", fillcolor="#e8eef7"',
    "entry":  'shape=circle, width=0.5, fixedsize=true, fontsize=9',
    "exit":   'shape=doublecircle, width=0.45, fixedsize=true, fontsize=9',
    "block":  f'shape=box, style="rounded,filled", fillcolor="#ffffff", {CODE_FONT}',
    "branch": f'shape=diamond, style=filled, fillcolor="#fff4d6", {CODE_FONT}',
    "loop":   f'shape=hexagon, style=filled, fillcolor="#e3f4e8", {CODE_FONT}',
}

EDGE_STYLE = {
    "seq":      "",
    "true":     'label="true", color="#2b6cb0", fontcolor="#2b6cb0"',
    "false":    'label="false", color="#c05621", fontcolor="#c05621"',
    "body":     'label="iterate"',
    "exit":     'label="done"',
    "calendar": 'style=bold, color="#7a8aa6"',
}

# The sessions are drawn inside nested frames: routine > week > day > session.
# Each level: (name, what to group by, the frame's label).
CLUSTER_LEVELS = [
    ("routine", lambda s: s.routine, lambda s: f"routine {s.routine}"),
    ("week",    lambda s: s.week,    lambda s: f"week {s.week}"),
    ("day",     lambda s: s.day,     lambda s: s.day),
    ("session", id,                  lambda s: f'session "{s.name}"'),
]

CLUSTER_STYLE = {
    "routine": 'style="rounded,dashed"; color="#9aa5b1"; fontsize=12;',
    "week":    'style="rounded,filled"; fillcolor="#e9eef6"; color="#c3cfe0";',
    "day":     'style="rounded,filled"; fillcolor="#f5f7fb"; color="#d5deea";',
    "session": 'style="rounded,filled"; fillcolor="#ffffff"; color="#bbbbbb";',
}


def _escape(text):
    """Make text safe to put inside a DOT label."""
    return text.replace("\\", "\\\\").replace('"', '\\"')


def _node_dot(node):
    """One node as DOT text."""
    if node.kind == "block":
        # one line per statement, with its line number; \l left-aligns in Graphviz
        label = ""
        for stmt in node.stmts:
            label += _escape(f"L{stmt.pos.line}  {ast.statement_text(stmt)}") + "\\l"
    else:
        label = _escape(node.label)
    return f'n{node.id} [label="{label}", {NODE_STYLE[node.kind]}];'


def _clusters(out, graph, sessions, depth, counter):
    """Write the frames of one level, then recurse into the next one.
    The sessions are in calendar order, so a group (a week, a day, ...) is
    always a run of consecutive sessions and groupby is enough."""
    level, group_key, make_label = CLUSTER_LEVELS[depth]
    indent = "  " * (depth + 1)
    for _, group in groupby(sessions, key=group_key):
        group = list(group)
        out.append(f"{indent}subgraph cluster_{next(counter)} {{")
        label = _escape(make_label(group[0]))
        out.append(f'{indent}  label="{label}"; labeljust=l; {CLUSTER_STYLE[level]}')
        if depth + 1 < len(CLUSTER_LEVELS):
            _clusters(out, graph, group, depth + 1, counter)
        else:
            (session,) = group
            for node_id in session.nodes:
                out.append(f"{indent}  {_node_dot(graph.nodes[node_id])}")
        out.append(f"{indent}}}")


def to_dot(graph):
    """The graph as Graphviz DOT text."""
    out = ["digraph CFG {",
           '  graph [fontname="Helvetica", fontsize=11, nodesep=0.35, ranksep=0.35];',
           '  node  [fontname="Helvetica", fontsize=10, margin="0.14,0.10"];',
           '  edge  [fontname="Helvetica", fontsize=9];']
    _clusters(out, graph, graph.sessions, 0, count())

    # nodes outside any session (start, end, global declarations)
    for node in graph.nodes.values():
        if node.session is None:
            out.append(f"  {_node_dot(node)}")

    for edge in graph.edges:
        attrs = []
        if EDGE_STYLE[edge.kind]:
            attrs.append(EDGE_STYLE[edge.kind])
        if edge.back:
            attrs.append("style=dashed")
        line = f"  n{edge.src} -> n{edge.dst}"
        if attrs:
            line += f" [{', '.join(attrs)}]"
        out.append(line + ";")

    out.append("}")
    return "\n".join(out) + "\n"


def find_dot():
    """Where Graphviz's `dot` is. The Windows installer doesn't add it to the
    PATH by default, so we also look in the usual install folders."""
    candidates = [os.environ.get("GRAPHVIZ_DOT"), shutil.which("dot")]
    for var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        if os.environ.get(var):
            candidates.append(os.path.join(os.environ[var], "Graphviz", "bin", "dot.exe"))
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def write_graph(dot_text, path):
    """Save the graph. .dot is written as is; .svg, .png, .pdf, ... go
    through Graphviz."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fmt = path.suffix.lstrip(".").lower()
    if fmt in ("dot", "gv", ""):
        path.write_text(dot_text, encoding="utf-8")
        return

    dot = find_dot()
    if dot is None:
        raise RuntimeError("Graphviz 'dot' not found: install Graphviz, add it to the PATH "
                           "or set GRAPHVIZ_DOT, or write a .dot file")
    command = [dot, f"-T{fmt}", "-o", str(path)]
    if fmt in ("png", "jpg", "jpeg", "bmp"):
        command.insert(2, "-Gdpi=150")      # the default 72 dpi looks blurry
    # Graphviz reads UTF-8; without this Windows would send cp1252
    subprocess.run(command, input=dot_text, encoding="utf-8", check=True)

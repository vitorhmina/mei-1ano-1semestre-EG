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
"""
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from itertools import count, groupby
from pathlib import Path

from lark import Token, Tree

from ..language.parser import parser

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

# statements that never change the flow; they're grouped into blocks
SIMPLE = {"var_decl", "const_decl", "assign", "perform", "rest"}
DECISIONS = {"branch", "loop"}


def sessions_in_order(routine):
    """(routine, week, day, name, block) for each session of a routine, in
    calendar order: weeks by number, days Monday to Sunday, and the sessions
    of a day as they're written."""
    routine_name, *weeks = routine.children
    for week in sorted(weeks, key=lambda week: int(week.children[0])):
        week_number, *days = week.children
        for day in sorted(days, key=lambda day: WEEKDAYS.index(str(day.children[0]))):
            day_name, *sessions = day.children
            for session in sessions:
                session_name, block = session.children
                yield (str(routine_name), int(week_number), str(day_name),
                       str(session_name).strip('"'), block)


@dataclass
class Session:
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
    id: int
    kind: str
    label: str = ""
    stmts: list = field(default_factory=list)   # only used by blocks
    tree: Tree = None                           # the if / repeat a branch or loop comes from
    session: Session = None                     # None for start and end and global blocks


@dataclass
class Edge:
    src: int
    dst: int
    kind: str
    back: bool = False          # goes back to the header of a loop


class ControlFlowGraph:
    def __init__(self, program):
        self.program = program
        self.nodes = {}         # id -> Node
        self.edges = []
        self.sessions = []
        self.start = None
        self.end = None

    def succ(self, node_id):
        return [e for e in self.edges if e.src == node_id]

    def pred(self, node_id):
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


def source_text(source, node):
    """The source code of a token or subtree, squashed onto one line and
    without the trailing ';'."""
    if isinstance(node, Token):
        return str(node)
    text = source[node.meta.start_pos:node.meta.end_pos]
    return " ".join(text.split()).rstrip(";").rstrip()


class _GraphBuilder:
    """Builds the control-flow graph of one program.

    While building, the "open ends" are the edges that still need somewhere to
    go: a list of (node id, edge kind). Each statement takes the open ends,
    links them to its first node and hands back its own open ends.
    """

    def __init__(self, source):
        self.source = source
        self.graph = None
        self.session = None     # the session we're building, if any
        self.loops = []         # headers of the loops we're inside (for back edges)

    def new_node(self, kind, **attrs):
        node_id = len(self.graph.nodes) + 1
        self.graph.nodes[node_id] = Node(node_id, kind, session=self.session, **attrs)
        if self.session:
            self.session.nodes.append(node_id)
        return node_id

    def connect(self, open_ends, target):
        for source_id, kind in open_ends:
            is_back_edge = target in self.loops
            self.graph.edges.append(Edge(source_id, target, kind, back=is_back_edge))

    def statements(self, stmts, open_ends):
        """Add a list of statements after open_ends; return the new open ends."""
        block = None            # the current block, while it can still grow
        for stmt in stmts:
            if stmt.data in SIMPLE:
                if block is None:
                    block = self.new_node("block")
                    self.connect(open_ends, block)
                    open_ends = [(block, "seq")]
                self.graph.nodes[block].stmts.append(stmt)
            elif stmt.data == "if_stmt":
                block = None
                open_ends = self.if_statement(stmt, open_ends)
            else:
                block = None
                open_ends = self.loop_statement(stmt, open_ends)
        return open_ends

    def if_statement(self, stmt, open_ends):
        cond, then_block, *else_block = stmt.children
        label = f"if ({source_text(self.source, cond)})"
        branch = self.new_node("branch", label=label, tree=stmt)
        self.connect(open_ends, branch)

        ends = self.statements(then_block.children, [(branch, "true")])
        if else_block:
            ends += self.statements(else_block[0].children, [(branch, "false")])
        else:
            # no else: the false edge goes straight on to the next statement
            ends.append((branch, "false"))
        return ends

    def loop_statement(self, stmt, open_ends):
        count_expr, body = stmt.children
        count_text = source_text(self.source, count_expr)
        if stmt.data == "repeat":
            label = f"repeat {count_text} times"
        else:
            label = f"circuit rounds {count_text}"
        header = self.new_node("loop", label=label, tree=stmt)
        self.connect(open_ends, header)

        # the end of the body goes back to the header
        self.loops.append(header)
        body_ends = self.statements(body.children, [(header, "body")])
        self.connect(body_ends, header)
        self.loops.pop()
        return [(header, "exit")]

    def build(self, tree):
        name = tree.children[0]
        self.graph = ControlFlowGraph(str(name))
        self.graph.start = self.new_node("start", label=f"program {name}")
        open_ends = [(self.graph.start, "seq")]

        # Global declarations that come one after another share a block.
        # Exercise declarations don't run, so they're not in the graph.
        pending_decls = []
        for decl in tree.children[1:]:          # children[0] is the program name
            if decl.data in ("var_decl", "const_decl"):
                pending_decls.append(decl)
            elif decl.data == "routine_decl":
                open_ends = self.statements(pending_decls, open_ends)
                pending_decls = []
                for routine, week, day, name, block in sessions_in_order(decl):
                    session = Session(routine, week, day, name)
                    open_ends = self.session_graph(session, block, open_ends)

        open_ends = self.statements(pending_decls, open_ends)
        self.graph.end = self.new_node("end", label="end of program")
        self.connect(open_ends, self.graph.end)
        return self.graph

    def session_graph(self, session, block, open_ends):
        self.session = session
        session.entry = self.new_node("entry", label="entry")
        self.connect(open_ends, session.entry)
        body_ends = self.statements(block.children, [(session.entry, "seq")])
        session.exit = self.new_node("exit", label="exit")
        self.connect(body_ends, session.exit)
        self.session = None
        self.graph.sessions.append(session)
        return [(session.exit, "calendar")]


def build_control_flow_graph(source, tree=None):
    """The control-flow graph of a program. Pass the tree too if it's already parsed."""
    if tree is None:
        tree = parser.parse(source)
    return _GraphBuilder(source).build(tree)


def metrics(graph, session=None):
    """(N, E, decisions, M) for one session, or for the whole program."""
    if session:
        ids = set(session.nodes)
    else:
        ids = set(graph.nodes)
    n = len(ids)
    e = sum(1 for edge in graph.edges if edge.src in ids and edge.dst in ids)
    decisions = sum(1 for i in ids if graph.nodes[i].kind in DECISIONS)
    return n, e, decisions, e - n + 2


def metrics_table(graph):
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
    return text.replace("\\", "\\\\").replace('"', '\\"')


def _node_dot(source, node):
    if node.kind == "block":
        # one line per statement, with its line number; \l left-aligns in Graphviz
        label = ""
        for stmt in node.stmts:
            label += _escape(f"L{stmt.meta.line}  {source_text(source, stmt)}") + "\\l"
    else:
        label = _escape(node.label)
    return f'n{node.id} [label="{label}", {NODE_STYLE[node.kind]}];'


def _clusters(out, graph, source, sessions, depth, counter):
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
            _clusters(out, graph, source, group, depth + 1, counter)
        else:
            (session,) = group
            for node_id in session.nodes:
                out.append(f"{indent}  {_node_dot(source, graph.nodes[node_id])}")
        out.append(f"{indent}}}")


def to_dot(graph, source):
    """The graph as Graphviz DOT text."""
    out = ["digraph CFG {",
           '  graph [fontname="Helvetica", fontsize=11, nodesep=0.35, ranksep=0.35];',
           '  node  [fontname="Helvetica", fontsize=10, margin="0.14,0.10"];',
           '  edge  [fontname="Helvetica", fontsize=9];']
    _clusters(out, graph, source, graph.sessions, 0, count())

    # nodes outside any session (start, end, global declarations)
    for node in graph.nodes.values():
        if node.session is None:
            out.append(f"  {_node_dot(source, node)}")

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
    subprocess.run(command, input=dot_text, text=True, check=True)

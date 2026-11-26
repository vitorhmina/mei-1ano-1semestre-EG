"""Control-flow graph (CFG) of a LiftPlan program.

Model
-----
A program runs as a calendar: first the global declarations, then every
session in calendar order (routines as written, weeks in order, days from
monday to sunday, sessions as written within a day). Each session is a
sub-graph with its own entry and exit node. The sessions are chained by
calendar edges, so global variables flow from one session to the next.

Nodes
  start / end     the program
  entry / exit    a session
  block           basic block: a maximal run of straight-line statements
                  (var, const, assignment, do, rest)
  branch          the condition of an if
  loop            the header of a repeat / circuit: run the body once more
                  or leave the loop

Edges (kind)
  seq             sequential flow
  true / false    the two sides of an if; an if without else has its false
                  edge going straight to the next statement
  body / exit     enter the loop body / leave the loop
  calendar        from the end of one session to the next one
An edge is a *back edge* when it returns to the header of an enclosing loop.
There are no join nodes: the open ends of both sides of an if are connected
directly to whatever comes next. Exercise declarations are not executed, so
they are not part of the graph.

Metrics per session: N nodes, E edges, decisions (branch + loop nodes) and the
cyclomatic complexity M = E - N + 2, which equals decisions + 1.
"""
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from itertools import count, groupby
from pathlib import Path

from lark import Token, Tree

SIMPLE = {"var_decl", "const_decl", "assign", "perform", "rest"}
DECISIONS = {"branch", "loop"}
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


@dataclass
class Session:
    routine: str
    week: int
    day: str
    name: str
    entry: int = None
    exit: int = None
    nodes: list = field(default_factory=list)       # ids, entry and exit included

    @property
    def title(self):
        return f'{self.routine} / week {self.week} / {self.day} / "{self.name}"'


@dataclass(eq=False)
class Node:
    id: int
    kind: str                                       # see the module docstring
    label: str = ""                                 # condition, loop header, name
    stmts: list = field(default_factory=list)       # block: statement trees
    tree: Tree = None                               # branch / loop: its statement
    session: Session = None                         # None for program-level nodes


@dataclass
class Edge:
    src: int
    dst: int
    kind: str
    back: bool = False


class CFG:
    def __init__(self, program):
        self.program = program
        self.nodes = {}                              # id -> Node
        self.edges = []
        self.sessions = []
        self.start = self.end = None

    def succ(self, nid):
        return [e for e in self.edges if e.src == nid]

    def pred(self, nid):
        return [e for e in self.edges if e.dst == nid]

    def reachable(self, nid, forward=True):
        """Ids reachable from nid (forward) or that can reach nid (backward)."""
        seen, todo = {nid}, [nid]
        while todo:
            n = todo.pop()
            for e in (self.succ(n) if forward else self.pred(n)):
                m = e.dst if forward else e.src
                if m not in seen:
                    seen.add(m)
                    todo.append(m)
        return seen


# ---------------------------------------------------------------------
def source_text(source, node):
    """Source of a token or subtree, on one line and without the final ';'."""
    if isinstance(node, Token):
        return str(node)
    raw = source[node.meta.start_pos:node.meta.end_pos]
    return " ".join(raw.split()).rstrip(";").rstrip()


class _Builder:
    """Translates the parse tree of one program into a CFG."""

    def __init__(self, source):
        self.src = source
        self.cfg = None
        self.session = None          # session being built
        self.loops = []              # headers of the loops around the current statement

    def text(self, node):
        return source_text(self.src, node)

    def new(self, kind, **kw):
        nid = len(self.cfg.nodes) + 1
        self.cfg.nodes[nid] = Node(nid, kind, session=self.session, **kw)
        if self.session:
            self.session.nodes.append(nid)
        return nid

    def connect(self, ends, dst):
        """Join every open end (node id, edge kind) to dst."""
        for src, kind in ends:
            self.cfg.edges.append(Edge(src, dst, kind, back=dst in self.loops))

    # ---- statements ----------------------------------------------------
    def stmts(self, stmts, ends):
        """Add a statement list after the open ends; return the new open ends."""
        block = None                 # basic block that can still grow
        for s in stmts:
            if s.data in SIMPLE:
                if block is None:
                    block = self.new("block")
                    self.connect(ends, block)
                    ends = [(block, "seq")]
                self.cfg.nodes[block].stmts.append(s)
                continue
            block = None
            if s.data == "if_stmt":
                cond, then_b, *else_b = s.children
                d = self.new("branch", label=f"if ({self.text(cond)})", tree=s)
                self.connect(ends, d)
                ends = self.stmts(then_b.children, [(d, "true")])
                ends += self.stmts(else_b[0].children, [(d, "false")]) if else_b else [(d, "false")]
            else:                    # repeat / circuit
                count, body = s.children
                head = (f"repeat {self.text(count)} times" if s.data == "repeat"
                        else f"circuit rounds {self.text(count)}")
                h = self.new("loop", label=head, tree=s)
                self.connect(ends, h)
                self.loops.append(h)
                self.connect(self.stmts(body.children, [(h, "body")]), h)
                self.loops.pop()
                ends = [(h, "exit")]
        return ends

    # ---- program and calendar ------------------------------------------
    def build(self, tree):
        name, *decls = tree.children
        self.cfg = CFG(str(name))
        self.cfg.start = self.new("start", label=f"program {name}")
        ends = [(self.cfg.start, "seq")]
        run = []                     # consecutive global declarations
        for d in decls + [None]:
            if d is not None and d.data != "routine_decl":
                if d.data != "exercise_decl":
                    run.append(d)
                continue
            ends, run = self.stmts(run, ends), []
            if d is not None:
                for sess, block in self.calendar(d):
                    ends = self.session_graph(sess, block, ends)
        self.cfg.end = self.new("end", label="end of program")
        self.connect(ends, self.cfg.end)
        return self.cfg

    def calendar(self, routine):
        rname, *weeks = routine.children
        for w in sorted(weeks, key=lambda w: int(w.children[0])):
            wnum, *days = w.children
            for d in sorted(days, key=lambda d: WEEKDAYS.index(str(d.children[0]))):
                dname, *sessions = d.children
                for s in sessions:
                    sname, block = s.children
                    yield Session(str(rname), int(wnum), str(dname), str(sname).strip('"')), block

    def session_graph(self, sess, block, ends):
        self.session = sess
        sess.entry = self.new("entry", label="entry")
        self.connect(ends, sess.entry)
        inner = self.stmts(block.children, [(sess.entry, "seq")])
        sess.exit = self.new("exit", label="exit")
        self.connect(inner, sess.exit)
        self.session = None
        self.cfg.sessions.append(sess)
        return [(sess.exit, "calendar")]


def build_cfg(source, tree=None):
    """CFG of a LiftPlan program (source text, optionally already parsed)."""
    if tree is None:
        from .checker import parser
        tree = parser.parse(source)
    return _Builder(source).build(tree)


# ---------------------------------------------------------------------
def metrics(cfg, session=None):
    """(N, E, decisions, M) of one session, or of the whole program."""
    ids = set(session.nodes) if session else set(cfg.nodes)
    n = len(ids)
    e = sum(1 for x in cfg.edges if x.src in ids and x.dst in ids)
    d = sum(1 for i in ids if cfg.nodes[i].kind in DECISIONS)
    return n, e, d, e - n + 2


def metrics_table(cfg):
    rows = [(s.title, *metrics(cfg, s)) for s in cfg.sessions]
    rows.append(("whole program", *metrics(cfg)))
    w = max(len(r[0]) for r in rows)
    lines = [f"{'session':<{w}}  {'N':>4} {'E':>4} {'dec':>4} {'M':>4}"]
    lines += [f"{t:<{w}}  {n:>4} {e:>4} {d:>4} {m:>4}" for t, n, e, d, m in rows]
    return "\n".join(lines)


# ---------------------------------------------------------------------
# Code is set in Courier: the SVG asks for "Courier,monospace", and every
# monospace font a viewer may substitute is at most as wide as Courier, so the
# text always fits its box (a proportional font may be replaced by a wider one).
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


def _esc(s):
    return s.replace("\\", "\\\\").replace('"', '\\"')


def _node_dot(source, node):
    if node.kind == "block":
        lines = [f"L{s.meta.line}  {source_text(source, s)}" for s in node.stmts]
        label = "".join(_esc(x) + "\\l" for x in lines)
    else:
        label = _esc(node.label)
    return f'n{node.id} [label="{label}", {NODE_STYLE[node.kind]}];'


# Nested frames drawn around the sessions: (level, grouping key, label).
# They only group the drawing; the graph itself is the same.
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


def _clusters(out, cfg, source, sessions, depth, counter):
    """Frames for routine > week > day > session; sessions are in calendar
    order, so each group is a run of consecutive sessions."""
    level, key, label = CLUSTER_LEVELS[depth]
    pad = "  " * (depth + 1)
    for _, group in groupby(sessions, key=key):
        group = list(group)
        out.append(f"{pad}subgraph cluster_{next(counter)} {{")
        out.append(f'{pad}  label="{_esc(label(group[0]))}"; labeljust=l; {CLUSTER_STYLE[level]}')
        if depth + 1 < len(CLUSTER_LEVELS):
            _clusters(out, cfg, source, group, depth + 1, counter)
        else:
            (s,) = group
            out += [f"{pad}  {_node_dot(source, cfg.nodes[i])}" for i in s.nodes]
        out.append(f"{pad}}}")


def to_dot(cfg, source):
    """Graphviz DOT text of the CFG, with nested routine/week/day/session frames."""
    out = ["digraph CFG {",
           '  graph [fontname="Helvetica", fontsize=11, nodesep=0.35, ranksep=0.35];',
           '  node  [fontname="Helvetica", fontsize=10, margin="0.14,0.10"];',
           '  edge  [fontname="Helvetica", fontsize=9];']
    _clusters(out, cfg, source, cfg.sessions, 0, count())
    out += [f"  {_node_dot(source, n)}" for n in cfg.nodes.values() if n.session is None]
    for e in cfg.edges:
        attrs = [a for a in (EDGE_STYLE[e.kind], "style=dashed" if e.back else "") if a]
        out.append(f"  n{e.src} -> n{e.dst}" + (f" [{', '.join(attrs)}]" if attrs else "") + ";")
    out.append("}")
    return "\n".join(out) + "\n"


def find_dot():
    """Path of Graphviz's dot: $GRAPHVIZ_DOT, the PATH, or the usual install folders
    (the Windows installer does not add Graphviz to the PATH by default)."""
    candidates = [os.environ.get("GRAPHVIZ_DOT"), shutil.which("dot")]
    for var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        if os.environ.get(var):
            candidates.append(os.path.join(os.environ[var], "Graphviz", "bin", "dot.exe"))
    return next((c for c in candidates if c and os.path.isfile(c)), None)


def write_graph(dot_text, path):
    """Write DOT text to path; .svg/.png/.pdf are rendered with Graphviz."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fmt = path.suffix.lstrip(".").lower()
    if fmt in ("dot", "gv", ""):
        path.write_text(dot_text, encoding="utf-8")
        return
    exe = find_dot()
    if exe is None:
        raise RuntimeError("Graphviz 'dot' not found: install Graphviz, add it to the PATH "
                           "or set GRAPHVIZ_DOT, or write a .dot file")
    dpi = ["-Gdpi=150"] if fmt in ("png", "jpg", "jpeg", "bmp") else []   # sharper bitmaps
    subprocess.run([exe, f"-T{fmt}", *dpi, "-o", str(path)], input=dot_text, text=True, check=True)

"""Walks the control-flow graph carrying what we know, for both analyses.

What we know at each point (a "state") is the possible values of every
variable and the volume done so far in the session. Starting at the top,
each node updates the state and passes it along its edges. Where two
paths meet, their states are merged. We stop when nothing changes.

Edges that can't be taken are skipped: the true edge of an if whose
condition is always false, the body of a loop that goes round 0 times.
Whatever is never reached is dead code (dead_code.py).

Loops are followed one round at a time, so round 1 and round 2 don't get
mixed up. Loops with more than LIMIT rounds go round once instead, with
everything they change set to "could be anything".

In course terms this is abstract interpretation over the CFG: the same
worklist / fixed-point scheme as the reaching definitions in data_flow.py,
but the facts are intervals (volume_range.py) instead of sets, and the join
is the interval hull instead of union. What makes it a bit unusual is that a
point is not just a CFG node but (node, which round of which loop): the same
node in round 1 and in round 2 gets its own state. That is "loop unrolling"
done inside the analysis, and it is what lets us know the exact weight in
every round of a `repeat` that adds 2.5 kg each time. It stays finite because
every loop count is known when the loop starts, and above LIMIT we fall back
to widening (forget what the loop changes) instead of unrolling.
"""
import math
from collections import deque

from .. import ast
from .volume_range import BUILTINS, LIMIT, TOP, ZERO, Interval, VolumeAnalysis, coerce, join, loop_count


class State:
    """What we know at one point of the program."""

    def __init__(self, values, volume):
        self.values = values        # variable -> (type, abstract value)
        self.volume = volume        # volume done so far in this session

    def copy(self):
        """A separate copy, so each path can change its own."""
        return State(dict(self.values), self.volume)

    def join(self, other):
        """Merge what two paths know when they meet."""
        # this is what keeps the result *safe*: the merged state allows
        # everything either path allowed, so no real run falls outside it
        # Only variables both paths know survive; the others were local to
        # one branch and are out of scope here anyway.
        values = {}
        for key, (typ, value) in self.values.items():
            if key in other.values:
                values[key] = (typ, join(value, other.values[key][1]))
        return State(values, self.volume.join(other.volume))

    def __eq__(self, other):
        """Are they the same? That's how we know when to stop."""
        return self.values == other.values and self.volume == other.volume


def key(decl):
    """Where a variable's value is kept in a State: by its declaration, so a
    session's own `w` and a global `w` are different variables. The builtins
    are kept by name."""
    return decl.name if isinstance(decl, ast.Builtin) else id(decl)


class GraphRun(VolumeAnalysis):
    """Runs the analysis over a control-flow graph. It borrows the rules
    for expressions and `do` from VolumeAnalysis; the walking is its own.

    After run():
      session_volumes  exit node id -> volume of that session
      reached          ids of the nodes some state got to
      taken            (node id, edge kind) of every edge that was followed
      loop_counts      loop node id -> the round counts it was started with
      seen             id(AST node) -> what it can be, joined over every visit:
                       the value read at each Name, the value a var/assignment
                       stores, the volume each `do` adds (shown by the editor
                       when the mouse is over them)
    """

    def __init__(self, graph):
        self.graph = graph
        self.edges_from = {node_id: [] for node_id in graph.nodes}
        for edge in graph.edges:
            self.edges_from[edge.src].append(edge)
        self.session_volumes = {}
        self.reached = set()
        self.taken = set()
        self.loop_counts = {}
        self.seen = {}

    def see(self, node, value):
        """Remember one more value for this node. A node is visited once per
        session it is in and per round of each loop around it, so join them."""
        old = self.seen.get(id(node))
        self.seen[id(node)] = value if old is None else join(old, value)

    def run(self):
        """Go from node to node, starting at the top, until nothing changes."""
        # a "point" is (node id, rounds): see the module docstring for why the
        # rounds are part of it. states[point] is what we know on arrival there.
        start = (self.graph.start, ())
        states = {start: State(dict(BUILTINS), ZERO)}
        todo = deque([start])
        while todo:
            point = todo.popleft()
            node_id, rounds = point
            self.reached.add(node_id)
            for edge, state, next_rounds in self.transfer(node_id, rounds, states[point].copy()):
                self.taken.add((edge.src, edge.kind))
                target = (edge.dst, self.arrive(edge, next_rounds))
                # join what we already knew there with the new state; only if that
                # changed something does the target need to be looked at again
                old = states.get(target)
                new = state if old is None else old.join(state)
                if old is None or not new == old:
                    states[target] = new
                    if target not in todo:
                        todo.append(target)
        return self

    # --- which round of which loop ---
    # `rounds` has one entry per loop we're inside, innermost last:
    # (loop node id, round, count, volume before the loop, widened?)

    def arrive(self, edge, rounds):
        """Keep track of which round we're in when an edge leads to a loop."""
        if self.graph.nodes[edge.dst].kind != "loop":
            return rounds
        if edge.back:
            # end of a round: same loop, next round
            loop, number, count, before, widened = rounds[-1]
            return rounds[:-1] + ((loop, number + 1, count, before, widened),)
        # first time in: the count is worked out at the header
        return rounds + ((edge.dst, 0, None, None, False),)

    # --- what each node does to a state ---

    def transfer(self, node_id, rounds, state):
        """[(edge, state after the node, rounds)] for the edges that can be followed."""
        node = self.graph.nodes[node_id]
        edges = self.edges_from[node_id]

        if node.kind == "entry":
            state.volume = ZERO                 # each session counts its own volume
        elif node.kind == "exit":
            old = self.session_volumes.get(node_id)
            self.session_volumes[node_id] = state.volume if old is None else old.join(state.volume)
        elif node.kind == "block":
            for stmt in node.stmts:
                self.statement(stmt, state)
        elif node.kind == "branch":
            # the condition's abstract value is the set of booleans it can be;
            # an edge whose value isn't in that set is never followed, and that is
            # exactly what dead_code.py looks for afterwards
            truth = self.value(node.stmt.cond, state)
            return [(edge, state.copy(), rounds) for edge in edges
                    if edge.kind == "true" and True in truth
                    or edge.kind == "false" and False in truth]
        elif node.kind == "loop":
            return self.loop_header(node, rounds, state, edges)
        return [(edge, state, rounds) for edge in edges]

    def statement(self, stmt, state):
        """Run one simple statement: change a variable or add to the volume."""
        if isinstance(stmt, ast.VarDecl):
            state.values[key(stmt)] = (stmt.type, coerce(stmt.type, self.value(stmt.value, state)))
            self.see(stmt, state.values[key(stmt)][1])
        elif isinstance(stmt, ast.Assign):
            typ = state.values[key(stmt.decl)][0]
            state.values[key(stmt.decl)] = (typ, coerce(typ, self.value(stmt.value, state)))
            self.see(stmt, state.values[key(stmt.decl)][1])
        elif isinstance(stmt, ast.Perform):
            volume = VolumeAnalysis.Perform(self, stmt, state)
            self.see(stmt, volume)
            state.volume = state.volume + volume
        # rest: nothing to do

    def loop_header(self, node, rounds, state, edges):
        """Decide if the loop goes round again, ends, or could do either."""
        loop, number, count, before, widened = rounds[-1]
        body = next(e for e in edges if e.kind == "body")
        out = next(e for e in edges if e.kind == "exit")

        if count is None:
            # first time here: work out how many rounds
            count = self.value(loop_count(node.stmt), state)
            old = self.loop_counts.get(node.id)
            self.loop_counts[node.id] = count if old is None else old.join(count)
            if max(0, count.hi) > LIMIT:
                fewest = max(0, math.ceil(count.lo))
                count = Interval(fewest, count.hi, True)
                inside = state.copy()
                self.forget_assigned(node, inside)
                inside.volume = ZERO            # the volume of one round
                return [(body, inside, rounds[:-1] + ((loop, 0, count, state.volume, True),))]
            rounds = rounds[:-1] + ((loop, 0, count, None, False),)

        if widened:
            # back from the one round: every round adds as much as that one did
            after = state.copy()
            self.forget_assigned(node, after)
            after.volume = before + count * state.volume
            return [(out, after, rounds[:-1])]

        # the count may itself be a range (e.g. depends on fatigue): we may go round
        # again while fewer than `most` rounds are done, and we may leave once at
        # least `fewest` are done. In between, both edges are followed.
        fewest = max(0, math.ceil(count.lo))
        most = max(0, count.hi)
        result = []
        if number < most:
            result.append((body, state.copy(), rounds))
        if number >= fewest:
            result.append((out, state.copy(), rounds[:-1]))
        return result

    def forget_assigned(self, node, state):
        """Everything the loop changes becomes "could be anything"."""
        for assign in ast.find_all(node.stmt.body, ast.Assign):
            if key(assign.decl) in state.values:
                typ = state.values[key(assign.decl)][0]
                state.values[key(assign.decl)] = (typ, TOP[typ])

    # --- expressions: names go by their declaration (a local w isn't the global w) ---

    def e_Name(self, name, state):
        """The current value of a variable."""
        value = state.values[key(name.decl)][1]
        self.see(name, value)
        return value

"""Forward data-flow analysis over the control-flow graph.

Both analyses (volume range and dead code) run on this. It's the usual
worklist algorithm: start with a state at the start node, push it through
each node, send the result along the outgoing edges, and where two paths
meet at the same node join their states. Keep going until nothing changes.

A state is what we know at a point of the program:
  - the value of every variable, as an interval (numbers) or a set of
    truth values (bools), the same abstract values as volume_range.py
  - the volume done so far in the current session

Two things are specific to LiftPlan:

Conditions cut edges. At an if node we work out the condition; if it can
only be false, the true edge is never followed (and the other way round).
At a loop header with 0 rounds the body edge is never followed. Nodes that
no state ever reaches are dead code (dead_code.py).

Loops are followed round by round. Every loop has a count, so instead of
joining all rounds at the loop header (and losing precision) each state
also says which round of each loop it's in. The same node in round 1 and
in round 2 are different points, so nothing is mixed up between rounds,
and the result is as exact as unrolling the loop. Paths only get joined
where they really meet: after an if, or after a loop that can stop after
a few different numbers of rounds. Loops with more than LIMIT rounds would
be too many points, so those go round once with every variable they change
set to "anything" (widening).
"""
import math
from collections import deque

from .volume_range import BUILTINS, LIMIT, TOP, ZERO, Interval, VolumeAnalysis, coerce, join


class State:
    def __init__(self, values, volume):
        self.values = values        # variable -> (type, abstract value)
        self.volume = volume        # volume done so far in this session

    def copy(self):
        return State(dict(self.values), self.volume)

    def join(self, other):
        # Only variables both paths know survive; the others were local to
        # one branch and are out of scope here anyway.
        values = {}
        for key, (typ, value) in self.values.items():
            if key in other.values:
                values[key] = (typ, join(value, other.values[key][1]))
        return State(values, self.volume.join(other.volume))

    def __eq__(self, other):
        return self.values == other.values and self.volume == other.volume


def resolve_names(tree):
    """Which declaration each name refers to, with the checker's scope rules
    (a session's own `w` hides a global `w`). Returns {id(var or assign
    node): declaration}. Builtins (last_rpe, fatigue) aren't in it."""
    found = {}
    scopes = [{}]

    def lookup(name):
        for scope in reversed(scopes):
            if name in scope:
                return scope[name]
        return None

    def visit(node):
        if not hasattr(node, "data"):
            return                              # a token
        if node.data == "block":
            scopes.append({})
            for child in node.children:
                visit(child)
            scopes.pop()
        elif node.data in ("var_decl", "const_decl"):
            name, _type, expr = node.children
            visit(expr)                         # `var x = x` reads the old x
            scopes[-1][str(name)] = node
        elif node.data == "assign":
            visit(node.children[1])
            found[id(node)] = lookup(str(node.children[0]))
        elif node.data == "var":
            decl = lookup(str(node.children[0]))
            if decl is not None:
                found[id(node)] = decl
        else:
            for child in node.children:
                visit(child)

    visit(tree)
    return found


class GraphRun(VolumeAnalysis):
    """Runs the analysis over a control-flow graph. We inherit from the tree
    version only to reuse how it works out expressions and the volume of a
    `do`; the walking is all done here, on the graph.

    After run():
      session_volumes  exit node id -> volume of that session
      reached          ids of the nodes some state got to
      taken            (node id, edge kind) of every edge that was followed
      loop_counts      loop node id -> the round counts it was started with
    """

    def __init__(self, graph, tree):
        self.graph = graph
        self.names = resolve_names(tree)
        self.edges_from = {node_id: [] for node_id in graph.nodes}
        for edge in graph.edges:
            self.edges_from[edge.src].append(edge)
        self.session_volumes = {}
        self.reached = set()
        self.taken = set()
        self.loop_counts = {}

    def run(self):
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
                old = states.get(target)
                new = state if old is None else old.join(state)
                if old is None or not new == old:
                    states[target] = new
                    if target not in todo:
                        todo.append(target)
        return self

    # --- which round of which loop ---
    #
    # `rounds` is a tuple with one entry per loop we're inside, innermost
    # last: (loop node id, round, count, volume before, widened)

    def arrive(self, edge, rounds):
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
            truth = self.value(node.tree.children[0], state)
            return [(edge, state.copy(), rounds) for edge in edges
                    if edge.kind == "true" and True in truth
                    or edge.kind == "false" and False in truth]
        elif node.kind == "loop":
            return self.loop_header(node, rounds, state, edges)
        return [(edge, state, rounds) for edge in edges]

    def statement(self, stmt, state):
        if stmt.data in ("var_decl", "const_decl"):
            _name, typ, expr = stmt.children
            state.values[id(stmt)] = (str(typ), coerce(str(typ), self.value(expr, state)))
        elif stmt.data == "assign":
            key = id(self.names[id(stmt)])
            typ = state.values[key][0]
            state.values[key] = (typ, coerce(typ, self.value(stmt.children[1], state)))
        elif stmt.data == "perform":
            state.volume = state.volume + VolumeAnalysis.perform(self, stmt, state)
        # rest: nothing to do

    def loop_header(self, node, rounds, state, edges):
        loop, number, count, before, widened = rounds[-1]
        body = next(e for e in edges if e.kind == "body")
        out = next(e for e in edges if e.kind == "exit")

        if count is None:
            # first time here: work out how many rounds
            count = self.value(node.tree.children[0], state)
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

        fewest = max(0, math.ceil(count.lo))
        most = max(0, count.hi)
        result = []
        if number < most:
            result.append((body, state.copy(), rounds))
        if number >= fewest:
            result.append((out, state.copy(), rounds[:-1]))
        return result

    def forget_assigned(self, node, state):
        for assign in node.tree.children[1].find_data("assign"):
            key = id(self.names[id(assign)])
            if key in state.values:
                typ = state.values[key][0]
                state.values[key] = (typ, TOP[typ])

    # --- expressions: names are looked up by declaration, not by name ---

    def e_var(self, tree, state):
        decl = self.names.get(id(tree))
        key = id(decl) if decl is not None else str(tree.children[0])
        return state.values[key][1]

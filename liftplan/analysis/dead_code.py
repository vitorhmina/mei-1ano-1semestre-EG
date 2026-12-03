"""Dead code: parts of a plan that can never run.

  - a branch of an if whose condition always comes out the same
    (e.g. `fatigue > 10`, when fatigue only goes up to 10)
  - a repeat or circuit that goes round 0 times

We find them with the volume analysis, which knows the possible values of
every variable and condition. An if can be checked many times (in a loop,
or once per round), so we join everything its condition was, and only
report it if it was always the same.

These are warnings, not errors: the program is still valid.
"""
from .volume_range import VolumeAnalysis, join


class _Tracker(VolumeAnalysis):
    """The volume analysis, also writing down every truth value an if
    condition had and every round count a loop had."""

    def __init__(self):
        self.conditions = {}    # id(if statement) -> (if statement, set of truth values)
        self.counts = {}        # id(loop statement) -> (loop statement, count interval)

    def if_stmt(self, tree, env):
        truth = self.value(tree.children[0], env)
        if id(tree) in self.conditions:
            truth = self.conditions[id(tree)][1] | truth
        self.conditions[id(tree)] = (tree, truth)
        return super().if_stmt(tree, env)

    def repeat(self, tree, env):
        count = self.value(tree.children[0], env)
        if id(tree) in self.counts:
            count = join(self.counts[id(tree)][1], count)
        self.counts[id(tree)] = (tree, count)
        return super().repeat(tree, env)

    circuit = repeat


def dead_code(tree):
    """Warnings for the code that can never run, as "line N: warning: ..."."""
    tracker = _Tracker()
    tracker.run(tree)
    found = []
    for stmt, truth in tracker.conditions.values():
        has_else = len(stmt.children) == 3
        if truth == {False}:
            if has_else:
                what = "the condition is always false, so only the else part runs"
            else:
                what = "the condition is always false, so this if never runs"
            found.append((stmt.meta.line, what))
        elif truth == {True} and has_else:
            found.append((stmt.meta.line,
                          "the condition is always true, so the else part never runs"))
    for stmt, count in tracker.counts.values():
        if count.hi <= 0:
            found.append((stmt.meta.line,
                          f"this {stmt.data} runs 0 times, so its body never runs"))
    return [f"line {line}: warning: {what}" for line, what in sorted(found)]

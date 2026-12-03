"""The training sheet: a session written out as plain workout directions,
the text that goes in each calendar event.

    Lat Pulldown: 4 × 10 @ 50 kg
    Rest 90 s
    Seated Row: 3 × 10 @ 45 kg

It's for people, not computers, so:

  - The numbers are worked out for an ordinary day: the athlete feels fine
    (tiredness 5 out of 10) and every set goes as planned (the RPE the plan
    asks for, or 8). Variables become the numbers they hold and loops are
    written out set by set.
  - The decisions that depend on how the athlete feels on the day become
    short notes about what to do differently: "If you're feeling tired
    today (more than 7 out of 10), skip these".
  - Identical sets in a row are written once: "Calf Raise: 2 × 15 @ 40 kg,
    30 s rest between sets".
  - RPE is explained as reps left: "leave about 2 reps in the tank".

A weight that an earlier note may have changed (week 2's bench, if week 1
felt easy) says so: "60 kg (62.5 kg if you went up last time)". For that we
also run the plain volume analysis, which knows every value it could have.
"""
import math
import re

from ..analysis.volume_range import Interval, VolumeAnalysis, join
from ..flow_graph.control_flow import source_text

INDENT = "   "

# an ordinary day: how the athlete feels when nothing is said
ORDINARY_TIREDNESS = 5
ORDINARY_RPE = 8.0

# 7 >= last_rpe is the same as last_rpe <= 7
FLIPPED = {"<": ">", "<=": ">=", ">": "<", ">=": "<=", "==": "==", "!=": "!="}
# not (a > b) is a <= b
NEGATED = {"<": ">=", "<=": ">", ">": "<=", ">=": "<", "==": "!=", "!=": "=="}
COMPARE_WORDS = {"<": "below {}", "<=": "{} or less", ">": "above {}", ">=": "{} or more",
                 "==": "exactly {}", "!=": "not {}"}
OPERATOR_SIGNS = {"+": "+", "-": "−", "*": "×", "/": "÷"}
BUILTIN_NAMES = {"last_rpe", "fatigue"}


# --- formatting numbers and names ---

def num(x):
    """A number the way a person writes it: 105.0 -> 105, 77.5 -> 77.5."""
    if math.isinf(x):
        return "?"
    return f"{round(x, 2):g}"


def show_range(interval, unit=""):
    if interval.lo == interval.hi:
        return num(interval.lo) + unit
    return f"{num(interval.lo)}–{num(interval.hi)}{unit}"


def thousands(interval, unit=""):
    """Like show_range but with thousands separators: 3,420 kg."""
    def one(x):
        if math.isinf(x) or x != round(x):
            return num(x)
        return f"{int(x):,}"

    if interval.lo == interval.hi:
        return one(interval.lo) + unit
    return f"{one(interval.lo)}–{one(interval.hi)}{unit}"


def words(name):
    """InclineDumbbellPress -> Incline Dumbbell Press, back_off -> back off."""
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(name))
    return spaced.replace("_", " ")


def lower_first(text):
    return text[:1].lower() + text[1:]


def known(value):
    return isinstance(value, Interval) and math.isfinite(value.lo) and math.isfinite(value.hi)


def is_one(value):
    return isinstance(value, Interval) and value.lo == value.hi == 1


def listing(items):
    """["100", "102.5", "105"] -> "100, 102.5 and 105"."""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def effort(rpe):
    """RPE explained as the reps you still have in you: 8 -> about 2 left."""
    left = 10 - rpe
    if left < 0 or left != round(left):
        return f"RPE {num(rpe)}"
    left = int(left)
    if left == 0:
        return "go until you can't do another rep"
    if left == 1:
        return "leave about 1 rep in the tank"
    return f"leave about {left} reps in the tank"


def how_the_set_felt(op, rpe):
    """`last_rpe op rpe` in words, e.g. <= 7 -> the last set felt easy (3 or more reps left)."""
    left = 10 - rpe
    if left < 0 or left != round(left):
        return f"the last set was {COMPARE_WORDS[op].format('RPE ' + num(rpe))}"
    left = int(left)
    if op == "<=":
        return f"the last set felt easy ({left} or more reps left)"
    if op == "<":
        return f"the last set felt easy (more than {left} reps left)"
    if op == ">" and left <= 1 or op == ">=" and left == 0:
        return "the last set was too hard (you couldn't have done another rep)"
    if op == ">":
        return f"the last set felt hard (fewer than {left} reps left)"
    if op == ">=":
        return f"the last set felt hard ({left} or fewer reps left)"
    return f"the last set was RPE {num(rpe)}"


def how_you_feel(op, level):
    """`fatigue op level` in words."""
    if op in (">", ">="):
        than = "more than" if op == ">" else "or more"
        amount = f"{than} {level}" if op == ">" else f"{level} {than}"
        return f"you're feeling tired today ({amount} out of 10)"
    if op in ("<", "<="):
        amount = f"less than {level}" if op == "<" else f"{level} or less"
        return f"you're not feeling tired today ({amount} out of 10)"
    return f"your tiredness today is {COMPARE_WORDS[op].format(level)} out of 10"


class _LoadRanges(VolumeAnalysis):
    """The plain volume analysis, writing down every load an exercise could
    have and how many times it runs."""

    def __init__(self):
        self.loads = {}         # id(perform) -> (load interval, times it ran)

    def perform(self, tree, env):
        for option in tree.children[3:]:
            if option.data == "load":
                value = self.value(option.children[0], env)
                if id(tree) in self.loads:
                    old, times = self.loads[id(tree)]
                    self.loads[id(tree)] = (join(old, value), times + 1)
                else:
                    self.loads[id(tree)] = (value, 1)
        return super().perform(tree, env)


class TrainingSheet(VolumeAnalysis):
    """Runs the program on an ordinary day, writing the directions of each
    session as it goes. After run(), `sessions` has the lines of every
    session, in calendar order."""

    def __init__(self, source, program):
        self.source = source
        ranges = _LoadRanges()
        ranges.run(program)
        self.load_ranges = ranges.loads
        self.sessions = []
        self.out = []               # the lines being written
        self.block_depth = 0        # 0 = the next block is a whole session
        self.in_note = 0            # > 0 while writing what to do differently
        self.last_rpe = ORDINARY_RPE
        self.last_perform = None
        # a bool variable set from how the athlete feels (var tired : bool =
        # fatigue > 7) is written as that condition
        self.meanings = {}
        # variables used as a load are the athlete's "weights"
        self.weights = set()
        for load in program.find_data("load"):
            for var in load.find_data("var"):
                self.weights.add(str(var.children[0]))

    def emit(self, line):
        self.out.append(line)

    def capture(self, run):
        """Run something and return (the lines it wrote, its result),
        without adding those lines to the sheet."""
        saved = self.out
        self.out = []
        try:
            result = run()
            return self.out, result
        finally:
            self.out = saved

    # --- an ordinary day ---

    def e_var(self, tree, env):
        name = str(tree.children[0])
        if name in BUILTIN_NAMES and env.lookup(name) is env.scopes[0].get(name):
            if name == "last_rpe":
                return Interval.point(self.last_rpe)
            return Interval.point(ORDINARY_TIREDNESS, integer=True)
        return super().e_var(tree, env)

    def about_the_athlete(self, expr):
        """Does the expression depend on how the athlete feels?"""
        for var in expr.find_data("var"):
            name = str(var.children[0])
            if name in BUILTIN_NAMES or name in self.meanings:
                return True
        return False

    # --- the athlete's words for values and conditions ---

    def label(self, name):
        """What the athlete calls a variable: bench -> "bench weight"."""
        text = words(name).lower()
        if str(name) in self.weights and not re.search(r"weight|load", text):
            text += " weight"
        return text

    def say(self, expr):
        kind = expr.data
        if kind in ("int_lit", "float_lit"):
            return num(float(expr.children[0]))
        if kind == "str_lit":
            return str(expr.children[0]).strip('"')
        if kind == "true":
            return "yes"
        if kind == "false":
            return "no"
        if kind == "var":
            name = str(expr.children[0])
            if name in self.meanings:
                return self.say(self.meanings[name])
            if name == "last_rpe":
                return "the last set's RPE"
            if name == "fatigue":
                return "your tiredness today (0–10)"
            return self.label(name)
        if kind in ("plus", "minus", "times", "divide"):
            left, op, right = expr.children
            return f"{self.say(left)} {OPERATOR_SIGNS[str(op)]} {self.say(right)}"
        if kind == "neg":
            return "-" + self.say(expr.children[1])
        if kind == "not_":
            return self.say_not(expr.children[0])
        if kind == "and_":
            return " and ".join(self.say(child) for child in expr.children)
        if kind == "or_":
            return " or ".join(self.say(child) for child in expr.children)
        if kind == "rel":
            return self.comparison(*expr.children)
        return source_text(self.source, expr)

    def say_not(self, expr):
        """The opposite of a condition, in words: not (a > 7) -> a is 7 or less."""
        kind = expr.data
        if kind == "rel":
            left, op, right = expr.children
            return self.comparison(left, NEGATED[str(op)], right)
        if kind == "not_":
            return self.say(expr.children[0])
        if kind == "var" and str(expr.children[0]) in self.meanings:
            return self.say_not(self.meanings[str(expr.children[0])])
        if kind == "and_":
            return " or ".join(self.say_not(child) for child in expr.children)
        if kind == "or_":
            return " and ".join(self.say_not(child) for child in expr.children)
        return "not " + self.say(expr)

    def comparison(self, left, op, right):
        op = str(op)
        if left.data in ("int_lit", "float_lit") and right.data == "var":
            left, right, op = right, left, FLIPPED[op]
        name = str(left.children[0]) if left.data == "var" else None
        if right.data in ("int_lit", "float_lit"):
            number = float(right.children[0])
            if name == "last_rpe":
                return how_the_set_felt(op, number)
            if name == "fatigue":
                return how_you_feel(op, num(number))
        return f"{self.say(left)} is " + COMPARE_WORDS[op].format(self.say(right))

    def show(self, value, unit=""):
        return show_range(value, unit) if known(value) else "?"

    # --- sessions ---

    def block(self, tree, env):
        whole_session = self.block_depth == 0
        if whole_session:
            self.out = []
            self.last_rpe = ORDINARY_RPE
        self.block_depth += 1
        try:
            volume = super().block(tree, env)
        finally:
            self.block_depth -= 1
        if whole_session:
            self.sessions.append(self.out)
        return volume

    # --- statements ---

    def perform(self, tree, env):
        name, sets_expr, reps_expr, *options = tree.children
        sets = self.value(sets_expr, env)
        reps = self.value(reps_expr, env)
        load = None
        notes = []              # what goes in brackets after the line
        for option in options:
            value = self.value(option.children[0], env)
            if option.data == "load":
                unit = str(option.children[1]) if len(option.children) > 1 else "kg"
                load = self.show(value, " " + unit)
                note = self.other_weights(tree, value, unit)
                if note:
                    notes.append(note)
            elif known(value) and value.lo == value.hi:
                notes.append(effort(value.lo))
                self.last_rpe = value.lo            # the set goes as planned
        self.last_perform = (words(name), sets, reps, load, notes)
        self.emit(self.perform_line(words(name), sets, reps, load, notes))
        return super().perform(tree, env)

    def perform_line(self, name, sets, reps, load, notes, rounds=None, rest=None):
        if rounds is not None:
            line = f"{name}: {rounds} × {self.show(reps)}"
        elif is_one(sets):
            line = f"{name}: {self.show(reps)} reps"
        else:
            line = f"{name}: {self.show(sets)} × {self.show(reps)}"
        if load:
            line += f" @ {load}"
        if rest:
            line += f", {rest} rest between sets"
        if notes:
            line += f" ({'; '.join(notes)})"
        return line

    def other_weights(self, tree, planned, unit):
        """If an earlier note may have changed this weight, what it could be."""
        possible, times = self.load_ranges.get(id(tree), (None, 0))
        if times != 1 or not known(possible) or possible.lo == possible.hi or not known(planned):
            return None
        if planned.lo == possible.lo:
            return f"{num(possible.hi)} {unit} if you went up last time"
        if planned.hi == possible.hi:
            return f"{num(possible.lo)} {unit} if you went down last time"
        return f"{show_range(possible, ' ' + unit)} depending on earlier sessions"

    def rest(self, tree, env):
        expr, *unit = tree.children
        unit = str(unit[0]) if unit else "s"
        self.emit(f"Rest {self.show(self.value(expr, env), ' ' + unit)}")
        return super().rest(tree, env)

    def var_decl(self, tree, env):
        name, typ, expr = tree.children
        self.meanings.pop(str(name), None)
        if str(typ) == "bool" and self.about_the_athlete(expr):
            self.meanings[str(name)] = expr
        if self.in_note:
            self.emit(self.setting(name, expr, self.value(expr, env)))
        return super().var_decl(tree, env)

    const_decl = var_decl

    def assign(self, tree, env):
        name, expr = tree.children
        self.meanings.pop(str(name), None)
        if self.in_note:
            self.emit(self.setting(name, expr, self.value(expr, env)))
        return super().assign(tree, env)

    def setting(self, name, expr, value):
        """A variable changed in a note, e.g. "add 2.5 kg to your bench weight"."""
        label = self.label(name)
        if str(name) in self.weights:
            # x = x + 2.5 and x = x - 5 read better as "add" / "take off"
            is_step = (expr.data in ("plus", "minus")
                       and expr.children[0].data == "var"
                       and str(expr.children[0].children[0]) == str(name)
                       and expr.children[2].data in ("int_lit", "float_lit"))
            if not is_step:
                return f"Use {self.show(value, ' kg')} as your {label} instead"
            step = num(float(expr.children[2].children[0]))
            if expr.data == "plus":
                return f"Add {step} kg to your {label}"
            return f"Take {step} kg off your {label}"
        if isinstance(value, frozenset) and len(value) == 1:
            return f"Set {label} to {'yes' if True in value else 'no'}"
        return f"Set {label} to {self.show(value)}"

    def if_stmt(self, tree, env):
        cond, then_block, *else_block = tree.children
        if not self.about_the_athlete(cond):
            # we know which way it goes: only the branch that runs is written
            return super().if_stmt(tree, env)

        # On an ordinary day it goes one way. That way is written as usual,
        # and the other way becomes a note: "If you're feeling tired today: ..."
        truth = self.value(cond, env)
        goes_then = truth == {True}
        taken = then_block if goes_then else (else_block[0] if else_block else None)
        other = (else_block[0] if else_block else None) if goes_then else then_block
        when_other = self.say_not(cond) if goes_then else self.say(cond)

        other_lines = []
        if other is not None:
            self.in_note += 1
            try:
                other_lines, _ = self.capture(lambda: self.block(other, env.copy()))
            finally:
                self.in_note -= 1
        taken_lines, volume = [], Interval.point(0)
        if taken is not None:
            taken_lines, volume = self.capture(lambda: self.block(taken, env))

        changes_weights = taken is not None and any(taken.find_data("assign"))
        has_exercises = taken is not None and any(taken.find_data("perform"))
        other_has_exercises = other is not None and (any(other.find_data("perform"))
                                                     or any(other.find_data("rest")))
        if other_has_exercises and has_exercises:
            # two different workouts: the usual one first, then the other
            when_taken = self.say(cond) if goes_then else self.say_not(cond)
            self.emit(f"If {when_taken}:")
            for line in taken_lines:
                self.emit(INDENT + line)
            self.emit("Otherwise:")
            for line in other_lines:
                self.emit(INDENT + line)
            return volume
        if other_lines:
            if len(other_lines) == 1 and not any(other.find_data("perform")):
                # a change of weight or an extra rest fits on one line
                instead = " instead" if changes_weights else ""
                self.emit(f"If {when_other}: {lower_first(other_lines[0])}{instead}")
            else:
                self.emit(f"If {when_other}:")
                for line in other_lines:
                    self.emit(INDENT + line)
        if has_exercises and not other_lines:
            self.emit(f"If {when_other}, skip these:")
            for line in taken_lines:
                self.emit(INDENT + line)
        else:
            for line in taken_lines:
                self.emit(line)
        return volume

    def repeat(self, tree, env):
        count_expr, body = tree.children
        count = self.value(count_expr, env)
        has_notes = any(self.about_the_athlete(s.children[0]) for s in body.find_data("if_stmt"))
        rounds = int(count.hi) if known(count) and count.lo == count.hi else None
        if rounds is None or rounds <= 0:
            return super().repeat(tree, env)

        # write it out round by round, keeping each round's lines and sets
        round_lines = []
        round_sets = []
        volume = Interval.point(0)
        for _ in range(rounds):
            sets = []
            lines, round_volume = self.capture(lambda: self.one_round(body, env, sets))
            round_lines.append(lines)
            round_sets.append(sets)
            volume = volume + round_volume

        rests = [s for s in body.children if s.data == "rest"]
        simple = all(s.data in ("perform", "rest", "if_stmt", "assign", "var_decl")
                     for s in body.children)
        one_set_a_round = (simple and len(list(body.find_data("perform"))) == 1
                           and len(round_sets[0]) == 1 and is_one(round_sets[0][0][1]))
        if one_set_a_round and (has_notes or all(lines == round_lines[0] for lines in round_lines)):
            self.as_sets(rounds, round_lines, round_sets, rests)
        else:
            for lines in round_lines:
                for line in lines:
                    self.emit(line)
        return volume

    circuit = repeat

    def one_round(self, body, env, sets):
        """Run the body once, collecting the sets it does."""
        env.scopes.append({})
        volume = Interval.point(0)
        for stmt in body.children:
            self.last_perform = None
            volume = volume + self.stmt(stmt, env)
            if stmt.data == "perform":
                sets.append(self.last_perform)
        env.scopes.pop()
        return volume

    def as_sets(self, rounds, round_lines, round_sets, rests):
        """Rounds of one set each, written as sets of one exercise:
        "Squat: 3 sets of 8 reps @ 100, 102.5 and 105 kg"."""
        name, _, reps, load, notes = round_sets[0][0]
        loads = [one[0][3] for one in round_sets]
        if load and len(set(loads)) > 1:
            unit = load.split()[-1]
            load = listing([l.rsplit(" ", 1)[0] for l in loads]) + " " + unit
        rest_lines = [l for l in round_lines[0] if l.startswith("Rest ")]
        rest = rest_lines[0][5:] if len(rests) == 1 and len(rest_lines) == 1 else None
        self.emit(self.perform_line(name, None, reps, load, notes, rounds=rounds, rest=rest))
        # the notes (from the first round) are about what to do after a set
        for l in round_lines[0]:
            if l.startswith("If the last set"):
                # "If the last set was too hard (...): take 5 kg off ... instead"
                # -> "If a set was too hard (...), take 5 kg off ... for the next set instead"
                l = re.sub(r"^If the last set(.*?\)): ", r"If a set\1, ", l)
                if l.endswith(" instead"):
                    l = l[:-len(" instead")] + " for the next set instead"
                self.emit(INDENT + l)
            elif not l.startswith(name + ":") and not l.startswith("Rest "):
                self.emit(INDENT + l)

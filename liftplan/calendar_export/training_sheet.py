"""Training sheet: the text of each calendar event.

Whoever reads this is at the gym, not debugging a program, so we want
something like

    Lat Pulldown: 4 × 10 @ 50 kg
    Rest 90 s
    Seated Row: 3 × 10 @ 45 kg

and not ifs and loops. The trick is to run the program for an "ordinary
day" (you feel fine, every set goes as planned), which turns every variable
into a number and every loop into a list of sets. The few things that
really depend on how you feel on the day (last_rpe, fatigue) are kept, but
as short notes: "If you're feeling tired today (...), skip these".

In course terms this is close to *partial evaluation*: everything we can
compute before the workout (the variables, the loop rounds, the ifs on
constants) is computed away, and only the part that depends on run-time input
(the athlete's last_rpe and fatigue) is left in the output, as notes.

How it's built: TrainingSheet is a subclass of the volume analysis
(VolumeAnalysis, which walks the AST). We reuse its interpreter and override
two things: names of builtins give the "ordinary day" numbers instead of
their full range (e_Name), and every statement also writes a line of text.
The AST version of the analysis is used (and not the CFG one) because the
sheet needs to know where an if or a loop starts and ends to write it out.
"""
import math
import re

from ..analysis.volume_range import Interval, VolumeAnalysis, join, loop_count
from .. import ast
from ..checker import elaborate

INDENT = "   "

# what we assume when nobody tells us how the day went
ORDINARY_TIREDNESS = 5
ORDINARY_RPE = 8.0

FLIPPED = {"<": ">", "<=": ">=", ">": "<", ">=": "<=", "==": "==", "!=": "!="}
NEGATED = {"<": ">=", "<=": ">", ">": "<=", ">=": "<", "==": "!=", "!=": "=="}
COMPARE_WORDS = {"<": "below {}", "<=": "{} or less", ">": "above {}", ">=": "{} or more",
                 "==": "exactly {}", "!=": "not {}"}
OPERATOR_SIGNS = {"+": "+", "-": "−", "*": "×", "/": "÷"}


# --- small text helpers ---

def num(x):
    # 105.0 -> "105", 77.5 -> "77.5"
    if math.isinf(x):
        return "?"
    return f"{round(x, 2):g}"


def show_range(interval, unit=""):
    """"60 kg", or "60–62.5 kg" when it can vary."""
    if interval.lo == interval.hi:
        return num(interval.lo) + unit
    return f"{num(interval.lo)}–{num(interval.hi)}{unit}"


def thousands(interval, unit=""):
    # same as show_range, but 3420 -> "3,420" (used for the totals)
    def one(x):
        if math.isinf(x) or x != round(x):
            return num(x)
        return f"{int(x):,}"

    if interval.lo == interval.hi:
        return one(interval.lo) + unit
    return f"{one(interval.lo)}–{one(interval.hi)}{unit}"


def words(name):
    # InclineDumbbellPress -> "Incline Dumbbell Press", bench_weight -> "bench weight"
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(name))
    return spaced.replace("_", " ")


def lower_first(text):
    """"Add 5 kg" -> "add 5 kg", to go in the middle of a sentence."""
    return text[:1].lower() + text[1:]


def known(value):
    """Is it a number (or range) we can show?"""
    return isinstance(value, Interval) and math.isfinite(value.lo) and math.isfinite(value.hi)


def is_one(value):
    """Is it exactly 1?"""
    return isinstance(value, Interval) and value.lo == value.hi == 1


def listing(items):
    # ["100", "102.5", "105"] -> "100, 102.5 and 105"
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def effort(rpe):
    # Most people don't know what RPE 8 means, but "2 reps left" they get.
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
    # last_rpe <= 7 -> "the last set felt easy (3 or more reps left)"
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
    # fatigue > 7 -> "you're feeling tired today (more than 7 out of 10)"
    if op in (">", ">="):
        than = "more than" if op == ">" else "or more"
        amount = f"{than} {level}" if op == ">" else f"{level} {than}"
        return f"you're feeling tired today ({amount} out of 10)"
    if op in ("<", "<="):
        amount = f"less than {level}" if op == "<" else f"{level} or less"
        return f"you're not feeling tired today ({amount} out of 10)"
    return f"your tiredness today is {COMPARE_WORDS[op].format(level)} out of 10"


class _LoadRanges(VolumeAnalysis):
    """Normal volume analysis that also remembers every load each exercise
    could get. Used for "60 kg (62.5 kg if you went up last time)"."""
    # This one runs with the *full* ranges of last_rpe and fatigue, so it sees
    # every weight the athlete could have reached by then; the sheet itself only
    # follows the ordinary day. Comparing the two gives the note in brackets.

    def __init__(self):
        self.loads = {}         # id(perform) -> (possible loads, how many times it ran)

    def Perform(self, perform, env):
        """Remember the load, then work out the volume as usual."""
        if perform.load is not None:
            value = self.value(perform.load.value, env)
            if id(perform) in self.loads:
                old, times = self.loads[id(perform)]
                self.loads[id(perform)] = (join(old, value), times + 1)
            else:
                self.loads[id(perform)] = (value, 1)
        return super().Perform(perform, env)


class TrainingSheet(VolumeAnalysis):
    """Runs the program for an ordinary day and writes down each exercise
    and rest as it happens. After run(), self.sessions has the lines of
    every session, in calendar order."""

    def __init__(self, program):
        # the same AST for everything: the load ranges are kept by node
        self.program = elaborate(program)
        ranges = _LoadRanges()
        ranges.run(self.program)
        self.load_ranges = ranges.loads
        self.sessions = []
        self.out = []               # lines of the session we're writing
        self.block_depth = 0        # 0 means the next block is a whole session
        self.in_note = 0            # > 0 while writing a note ("If ...: do this")
        self.last_rpe = ORDINARY_RPE
        self.last_perform = None
        # `var tired : bool = fatigue > 7;` -> we write "you're feeling tired"
        # instead of "tired", so we keep what each such variable means
        self.meanings = {}
        # any variable used as a load is one of the athlete's weights
        self.weights = set()
        for perform in ast.find_all(self.program, ast.Perform):
            if perform.load is not None:
                for name in ast.find_all(perform.load.value, ast.Name):
                    self.weights.add(name.name)

    def run(self, program=None):
        """Write every session's sheet."""
        return super().run(self.program)

    def emit(self, line):
        """Add a line to the sheet."""
        self.out.append(line)

    def capture(self, run):
        # Runs something but keeps its lines aside, so we can decide later
        # where (and if) they go.
        saved = self.out
        self.out = []
        try:
            result = run()
            return self.out, result
        finally:
            self.out = saved

    # --- the ordinary day ---

    def e_Name(self, name, env):
        # last_rpe and fatigue get the ordinary day's values instead of 1–10 / 0–10
        if isinstance(name.decl, ast.Builtin):
            if name.name == "last_rpe":
                return Interval.point(self.last_rpe)
            return Interval.point(ORDINARY_TIREDNESS, integer=True)
        return super().e_Name(name, env)

    def about_the_athlete(self, expr):
        # only these conditions become notes; the rest we can just work out
        return any(isinstance(name.decl, ast.Builtin) or name.name in self.meanings
                   for name in ast.find_all(expr, ast.Name))

    # --- putting conditions into words ---

    def label(self, name):
        # bench -> "bench weight", so "add 2.5 kg to your bench weight" makes sense
        text = words(name).lower()
        if name in self.weights and not re.search(r"weight|load", text):
            text += " weight"
        return text

    def say(self, expr):
        """Put an expression into words."""
        if isinstance(expr, (ast.IntLit, ast.FloatLit)):
            return num(float(expr.value))
        if isinstance(expr, ast.StrLit):
            return expr.value
        if isinstance(expr, ast.BoolLit):
            return "yes" if expr.value else "no"
        if isinstance(expr, ast.Name):
            if expr.name in self.meanings:
                return self.say(self.meanings[expr.name])
            if expr.name == "last_rpe":
                return "the last set's RPE"
            if expr.name == "fatigue":
                return "your tiredness today (0–10)"
            return self.label(expr.name)
        if isinstance(expr, ast.Unary):
            if expr.op == "not":
                return self.say_not(expr.operand)
            return "-" + self.say(expr.operand)
        if isinstance(expr, ast.Binary):
            if expr.op in OPERATOR_SIGNS:
                return f"{self.say(expr.left)} {OPERATOR_SIGNS[expr.op]} {self.say(expr.right)}"
            if expr.op in ("and", "or"):
                return f" {expr.op} ".join([self.say(expr.left), self.say(expr.right)])
            return self.comparison(expr.left, expr.op, expr.right)
        return ast.expression(expr)

    def say_not(self, expr):
        # "not tired" reads badly, so we turn the comparison around instead:
        # not (fatigue > 7) -> "you're not feeling tired today (7 or less out of 10)"
        if isinstance(expr, ast.Binary) and expr.op in NEGATED:
            return self.comparison(expr.left, NEGATED[expr.op], expr.right)
        if isinstance(expr, ast.Unary) and expr.op == "not":
            return self.say(expr.operand)
        if isinstance(expr, ast.Name) and expr.name in self.meanings:
            return self.say_not(self.meanings[expr.name])
        if isinstance(expr, ast.Binary) and expr.op == "and":
            return " or ".join([self.say_not(expr.left), self.say_not(expr.right)])
        if isinstance(expr, ast.Binary) and expr.op == "or":
            return " and ".join([self.say_not(expr.left), self.say_not(expr.right)])
        return "not " + self.say(expr)

    def comparison(self, left, op, right):
        """Put a comparison into words, e.g. "the last set felt easy"."""
        numbers = (ast.IntLit, ast.FloatLit)
        # 7 < fatigue is the same as fatigue > 7, and the second one is easier to word
        if isinstance(left, numbers) and isinstance(right, ast.Name):
            left, right, op = right, left, FLIPPED[op]
        name = left.name if isinstance(left, ast.Name) else None
        if isinstance(right, numbers):
            number = float(right.value)
            if name == "last_rpe":
                return how_the_set_felt(op, number)
            if name == "fatigue":
                return how_you_feel(op, num(number))
        return f"{self.say(left)} is " + COMPARE_WORDS[op].format(self.say(right))

    def show(self, value, unit=""):
        """A value as text, or "?" if we don't know it."""
        return show_range(value, unit) if known(value) else "?"

    # --- sessions ---

    def Block(self, block, env):
        # the analysis calls Block() once per session, and again for every
        # if/loop body inside it; only the outermost one starts a new sheet
        whole_session = self.block_depth == 0
        if whole_session:
            self.out = []
            self.last_rpe = ORDINARY_RPE
        self.block_depth += 1
        try:
            volume = super().Block(block, env)
        finally:
            self.block_depth -= 1
        if whole_session:
            self.sessions.append(self.out)
        return volume

    # --- statements ---

    def Perform(self, perform, env):
        """Write an exercise, with its notes in brackets."""
        name = words(perform.exercise)
        sets = self.value(perform.sets, env)
        reps = self.value(perform.reps, env)
        load = None
        notes = []              # the bits in brackets at the end of the line
        if perform.load is not None:
            value = self.value(perform.load.value, env)
            unit = perform.load.unit or "kg"
            load = self.show(value, " " + unit)
            note = self.other_weights(perform, value, unit)
            if note:
                notes.append(note)
        if perform.rpe is not None:
            value = self.value(perform.rpe, env)
            if known(value) and value.lo == value.hi:
                notes.append(effort(value.lo))
                self.last_rpe = value.lo            # on an ordinary day the set feels as planned
        self.last_perform = (name, sets, reps, load, notes)
        self.emit(self.perform_line(name, sets, reps, load, notes))
        return super().Perform(perform, env)

    def perform_line(self, name, sets, reps, load, notes, rounds=None, rest=None):
        """The line of an exercise: "Squat: 3 × 8 @ 100 kg"."""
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

    def other_weights(self, perform, planned, unit):
        # Week 2's bench is 60 kg on an ordinary day, but if week 1 felt easy
        # you went up to 62.5. Only for exercises that run once, otherwise the
        # range mixes up different sets.
        possible, times = self.load_ranges.get(id(perform), (None, 0))
        if times != 1 or not known(possible) or possible.lo == possible.hi or not known(planned):
            return None
        if planned.lo == possible.lo:
            return f"{num(possible.hi)} {unit} if you went up last time"
        if planned.hi == possible.hi:
            return f"{num(possible.lo)} {unit} if you went down last time"
        return f"{show_range(possible, ' ' + unit)} depending on earlier sessions"

    def Rest(self, rest, env):
        """Write a rest: "Rest 90 s"."""
        unit = rest.time.unit or "s"
        self.emit(f"Rest {self.show(self.value(rest.time.value, env), ' ' + unit)}")
        return super().Rest(rest, env)

    # Declarations and assignments are bookkeeping, nobody needs to read
    # "squat weight = 100". They only show up inside a note, where they're
    # the thing to do ("use 80 kg as your squat weight instead").

    def VarDecl(self, decl, env):
        """Create the variable, and remember it if it's about how you feel."""
        self.meanings.pop(decl.name, None)
        if decl.type == "bool" and self.about_the_athlete(decl.value):
            self.meanings[decl.name] = decl.value
        if self.in_note:
            self.emit(self.setting(decl.name, decl.value, self.value(decl.value, env)))
        return super().VarDecl(decl, env)

    def Assign(self, assign, env):
        """Change the variable."""
        self.meanings.pop(assign.name, None)
        if self.in_note:
            self.emit(self.setting(assign.name, assign.value, self.value(assign.value, env)))
        return super().Assign(assign, env)

    def setting(self, name, expr, value):
        """Put a change of variable into words: "Add 2.5 kg to your bench weight"."""
        label = self.label(name)
        if name in self.weights:
            # w = w + 2.5 -> "add 2.5 kg", w = w - 5 -> "take 5 kg off"
            is_step = (isinstance(expr, ast.Binary) and expr.op in ("+", "-")
                       and isinstance(expr.left, ast.Name) and expr.left.name == name
                       and isinstance(expr.right, (ast.IntLit, ast.FloatLit)))
            if not is_step:
                return f"Use {self.show(value, ' kg')} as your {label} instead"
            step = num(float(expr.right.value))
            if expr.op == "+":
                return f"Add {step} kg to your {label}"
            return f"Take {step} kg off your {label}"
        if isinstance(value, frozenset) and len(value) == 1:
            return f"Set {label} to {'yes' if True in value else 'no'}"
        return f"Set {label} to {self.show(value)}"

    def If(self, stmt, env):
        """Write what to do on an ordinary day, and the other option as a note."""
        cond = stmt.cond
        if not self.about_the_athlete(cond):
            # nothing to decide on the day, just write the branch that runs
            return super().If(stmt, env)

        # The ordinary day takes one branch and that's what we write normally.
        # The other branch is what you'd do on a different day, so it becomes
        # a note. We run it on a copy of the state so it doesn't change anything.
        truth = self.value(cond, env)
        goes_then = truth == {True}
        taken = stmt.then if goes_then else stmt.otherwise
        other = stmt.otherwise if goes_then else stmt.then
        when_other = self.say_not(cond) if goes_then else self.say(cond)

        other_lines = []
        if other is not None:
            self.in_note += 1
            try:
                other_lines, _ = self.capture(lambda: self.Block(other, env.copy()))
            finally:
                self.in_note -= 1
        taken_lines, volume = [], Interval.point(0)
        if taken is not None:
            taken_lines, volume = self.capture(lambda: self.Block(taken, env))

        def has(block, *kinds):
            """Is there any of this in the block?"""
            return block is not None and bool(ast.find_all(block, *kinds))

        changes_weights = has(taken, ast.Assign)
        has_exercises = has(taken, ast.Perform)
        other_has_exercises = has(other, ast.Perform, ast.Rest)
        if other_has_exercises and has(taken, ast.Perform, ast.Rest):
            # two different workouts, so a note isn't enough: write both
            when_taken = self.say(cond) if goes_then else self.say_not(cond)
            self.emit(f"If {when_taken}:")
            for line in taken_lines:
                self.emit(INDENT + line)
            self.emit("Otherwise:")
            for line in other_lines:
                self.emit(INDENT + line)
            return volume
        if other_lines:
            if len(other_lines) == 1 and not has(other, ast.Perform):
                # short enough for one line, e.g. "If ...: add 2.5 kg to your bench weight"
                instead = " instead" if changes_weights and not other_lines[0].endswith(" instead") else ""
                self.emit(f"If {when_other}: {lower_first(other_lines[0])}{instead}")
            else:
                self.emit(f"If {when_other}:")
                for line in other_lines:
                    self.emit(INDENT + line)
        if has_exercises and not other_lines:
            # the other day does nothing here, i.e. you skip these exercises
            self.emit(f"If {when_other}, skip these:")
            for line in taken_lines:
                self.emit(INDENT + line)
        else:
            for line in taken_lines:
                self.emit(line)
        return volume

    def Repeat(self, loop, env):
        """Write a loop: one line if it's one exercise over and over. Otherwise
        a circuit is written once, under "3 rounds of:", and a repeat round by round."""
        body = loop.body
        count = self.value(loop_count(loop), env)
        has_notes = any(self.about_the_athlete(s.cond) for s in ast.find_all(body, ast.If))
        rounds = int(count.hi) if known(count) and count.lo == count.hi else None
        if rounds is None or rounds <= 0:
            return super().Repeat(loop, env)

        # Run every round, but keep the lines aside: if all the rounds are the
        # same single set we'd rather write one "2 × 15" line than repeat it.
        # (This is where the loop gets "unrolled" for the reader: on an ordinary
        # day the count is known, so a repeat becomes a list of rounds.)
        round_lines = []
        round_sets = []
        volume = Interval.point(0)
        for _ in range(rounds):
            sets = []
            lines, round_volume = self.capture(lambda: self.one_round(body, env, sets))
            round_lines.append(lines)
            round_sets.append(sets)
            volume = volume + round_volume

        rests = [s for s in body.stmts if isinstance(s, ast.Rest)]
        simple = all(isinstance(s, (ast.Perform, ast.Rest, ast.If, ast.Assign))
                     or isinstance(s, ast.VarDecl) and not s.const
                     for s in body.stmts)
        one_set_a_round = (simple and len(ast.find_all(body, ast.Perform)) == 1
                           and len(round_sets[0]) == 1 and is_one(round_sets[0][0][1]))
        same_every_round = all(lines == round_lines[0] for lines in round_lines)
        if one_set_a_round and (has_notes or same_every_round):
            self.as_sets(rounds, round_lines, round_sets, rests)
        elif isinstance(loop, ast.Circuit) and rounds > 1 and same_every_round:
            self.emit(f"{rounds} rounds of:")
            for line in round_lines[0]:
                self.emit(INDENT + line)
        else:
            for lines in round_lines:
                for line in lines:
                    self.emit(line)
        return volume

    Circuit = Repeat                # the same, except how it's written

    def one_round(self, body, env, sets):
        # like Block(), but we also want to know which sets were done
        env.scopes.append({})
        volume = Interval.point(0)
        for stmt in body.stmts:
            self.last_perform = None
            volume = volume + self.stmt(stmt, env)
            if isinstance(stmt, ast.Perform):
                sets.append(self.last_perform)
        env.scopes.pop()
        return volume

    def as_sets(self, rounds, round_lines, round_sets, rests):
        # "Squat: 3 × 8 @ 100, 102.5 and 105 kg, 2 min rest between sets"
        name, _, reps, load, notes = round_sets[0][0]
        loads = [one[0][3] for one in round_sets]
        if load and len(set(loads)) > 1:
            unit = load.split()[-1]
            load = listing([l.rsplit(" ", 1)[0] for l in loads]) + " " + unit
        rest_lines = [l for l in round_lines[0] if l.startswith("Rest ")]
        rest = rest_lines[0][5:] if len(rests) == 1 and len(rest_lines) == 1 else None
        self.emit(self.perform_line(name, None, reps, load, notes, rounds=rounds, rest=rest))
        # The notes are the same every round, so we take them from the first
        # one and reword them to talk about "a set" instead of "the last set".
        for l in round_lines[0]:
            if l.startswith("If the last set"):
                l = re.sub(r"^If the last set(.*?\)): ", r"If a set\1, ", l)
                if l.endswith(" instead"):
                    l = l[:-len(" instead")] + " for the next set instead"
                self.emit(INDENT + l)
            elif not l.startswith(name + ":") and not l.startswith("Rest "):
                self.emit(INDENT + l)

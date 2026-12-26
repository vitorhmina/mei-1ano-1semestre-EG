"""What the editor shows for a LiftPlan file, worked out from its text.

`analyze(text)` gives

    {"diagnostics": [...],   errors and warnings (dead code, unused values,
                             big weekly volume rises), with where they are and,
                             for some, a quick fix ("fixes")
     "symbols": [...],       the outline: program > routines > weeks > days > sessions
     "volumes": [...],       volume range of each session and week, shown above it
     "names": [...]}         every name in the file: what it refers to and what
                             to show when the mouse is over it (go to definition,
                             find references, highlight and hover all use this)

Lines and columns count from 1. The language server (server.py) turns this
into LSP for the editor.

This file knows nothing about LSP and server.py knows nothing about
LiftPlan: keeping them apart is what makes it easy to test the analysis on
its own, and to swap the editor side (we did, from a VS Code-only extension to
a language server) without touching this part.
"""
import re

from lark.exceptions import UnexpectedCharacters, UnexpectedInput, UnexpectedToken

from ..analysis.dead_code import dead_code_found, removal
from ..analysis.unused_values import unused_values_found
from ..analysis.volume_range import BUILTINS, Interval, fmt, volume_rises, volume_ranges, weekly_change
from .. import ast
from ..checker import check_with_places
from ..parser import parser


class Source:
    """The file's text, to work out where to underline."""

    def __init__(self, text):
        self.lines = text.split("\n")

    def line_end(self, line):
        """Column just past the end of a line (1-based)."""
        if 1 <= line <= len(self.lines):
            return len(self.lines[line - 1].rstrip("\r")) + 1
        return 1

    def text(self, line, column, end_column):
        """The characters of one line from column to end_column (1-based, end excluded)."""
        if 1 <= line <= len(self.lines):
            return self.lines[line - 1][column - 1:end_column - 1]
        return ""

    def span(self, where):
        """Where a token or tree node is, cut to its first line: underlining a
        whole `if` with everything inside it would be too much."""
        line, column = where.line, where.column
        end_line, end_column = where.end_line, where.end_column
        if end_line != line:
            end_line, end_column = line, self.line_end(line)
        return {"line": line, "column": column, "end_line": end_line, "end_column": end_column}


def diagnostic(span, message, phase, severity="error"):
    """One error or warning, the way the extension expects it."""
    return {**span, "message": message, "phase": phase, "severity": severity}


# ---- syntax errors ----------------------------------------------------------

def readable(terminal):
    """`SEMICOLON` -> `';'`, `ID` -> `a name`, ... for "expected ..." lists."""
    names = {"ID": "a name", "INT": "a whole number", "FLOAT": "a decimal number",
             "STRING": "a string", "DAY": "a day of the week", "UNIT": "a unit"}
    if terminal in names:
        return names[terminal]
    try:
        pattern = parser.get_terminal(terminal).pattern
    except KeyError:
        return terminal
    return f"'{pattern.value}'" if pattern.type == "str" else terminal


def syntax_error(error, source):
    """Turn Lark's error into a message people can read."""
    if isinstance(error, UnexpectedCharacters):
        span = {"line": error.line, "column": error.column,
                "end_line": error.line, "end_column": error.column + 1}
        message = f"unexpected character {error.char!r}"
        expected = error.allowed
    elif isinstance(error, UnexpectedToken) and error.token.type == "$END":
        line = len(source.lines)
        column = source.line_end(line)
        span = {"line": line, "column": column, "end_line": line, "end_column": column}
        message = "the program ends too early (a '}' missing?)"
        expected = error.expected
    elif isinstance(error, UnexpectedToken):
        span = source.span(error.token)
        message = f"unexpected '{error.token}'"
        expected = error.expected
    else:
        span = {"line": error.line, "column": error.column,
                "end_line": error.line, "end_column": error.column + 1}
        message, expected = "syntax error", None
    if expected:
        options = sorted({readable(t) for t in expected})
        if len(options) <= 6:
            message += "; expected " + ", ".join(options)
    return diagnostic(span, message, "syntax")


# ---- outline ----------------------------------------------------------------

def symbol(name, detail, kind, node, source, children=()):
    """One entry of the outline."""
    pos = node.pos
    return {"name": name, "detail": detail, "kind": kind,
            "range": {"line": pos.line, "column": pos.column,
                      "end_line": pos.end_line, "end_column": pos.end_column},
            "selection": source.span(node.name_pos),
            "children": list(children)}


def outline(program, source):
    """The program's structure, for VS Code's Outline panel."""
    found = []
    for decl in program.decls:
        if isinstance(decl, ast.VarDecl):
            kind = "constant" if decl.const else "variable"
            found.append(symbol(decl.name, decl.type, kind, decl, source))
        elif isinstance(decl, ast.Exercise):
            found.append(symbol(decl.name, "exercise", "class", decl, source))
        elif isinstance(decl, ast.Routine):
            weeks = []
            for week in decl.weeks:
                days = []
                for day in week.days:
                    sessions = [symbol(s.name, "session", "method", s, source) for s in day.sessions]
                    days.append(symbol(day.name, "", "event", day, source, sessions))
                weeks.append(symbol(f"week {week.number}", "", "namespace", week, source, days))
            found.append(symbol(decl.name, "routine", "module", decl, source, weeks))
    return [symbol(program.name, "program", "package", program, source, found)]


# ---- volume above each session ---------------------------------------------

def session_nodes(program):
    """(routine, week, day, session name) -> Session"""
    found = {}
    for routine in ast.find_all(program, ast.Routine):
        for week, day, session in ast.sessions_in_order(routine):
            found[(routine.name, week, day, session.name)] = session
    return found


def amount(x):
    """A volume as text."""
    return f"{x:g}" if x != float("inf") else "unbounded"


def kilos(volume):
    """`1800 kg` or `1800 to 5060 kg`."""
    lo, hi = volume.lo, volume.hi
    return f"{amount(lo)} kg" if lo == hi else f"{amount(lo)} to {amount(hi)} kg"


def volumes(program, report, source):
    """The volume shown above each session, and above each week with how much
    it changes on the week before (the same numbers the 10% warning uses)."""
    nodes = session_nodes(program)
    found = []
    for s in report.sessions:
        node = nodes.get((s.routine, s.week, s.day, s.name))
        if node is None:
            continue
        found.append({**source.span(node.pos), "text": f"Volume: {kilos(s.volume)}"})

    weeks = report.weeks()
    for routine in ast.find_all(program, ast.Routine):
        for week in routine.weeks:
            volume = weeks.get((routine.name, week.number))
            if volume is None:
                continue
            text_ = f"Week volume: {kilos(volume)}"
            previous = weeks.get((routine.name, week.number - 1))
            change = weekly_change(previous, volume) if previous is not None else None
            if change is not None:
                text_ += f" ({change:+.1%} on week {week.number - 1})"
            found.append({**source.span(week.pos), "text": text_})
    return found


# ---- names: definition, references, highlight and hover -----------------------
# The checker already links each use of a name to its declaration (`decl` on
# Name, Assign and Perform). Here we turn those links into a flat list with
# one entry per name in the file, so the server only has to find the entry
# under the cursor:
#
#   {line, column, end_line, end_column,   where the name is
#    "target": "12:9" or None,             where its declaration's name is
#                                          (None for last_rpe and fatigue)
#    "role": "definition" | "write" | "read",
#    "hover": "markdown"}
#
# Go to definition jumps to the target; find references and highlight list
# every entry with the same target. The values in the hover come from the
# volume analysis over the CFG (report.values): what a variable can be at
# that point, joined over every path, session and loop round.

def target(decl):
    """A short key for a declaration: where its name is."""
    if decl is None or isinstance(decl, ast.Builtin) or decl.name_pos is None:
        return None
    return f"{decl.name_pos.line}:{decl.name_pos.column}"


def value_text(value):
    """What the analysis knows about a value, in words."""
    if isinstance(value, Interval):
        lo, hi = fmt(value.lo, value.integer), fmt(value.hi, value.integer)
        return lo if lo == hi else f"{lo} to {hi}"
    if isinstance(value, frozenset):            # booleans: {True}, {False} or both
        return " or ".join(str(b).lower() for b in sorted(value, reverse=True))
    return None                                 # strings aren't tracked


def code(text):
    """A line of LiftPlan in a markdown code block."""
    return f"```liftplan\n{' '.join(text.split())}\n```"


def header(decl):
    """`var bench_weight : float`"""
    return f"{'const' if decl.const else 'var'} {decl.name} : {decl.type}"


def names(program, text, source, values):
    """Every name in the file, with what it refers to (see above)."""
    found = []

    def add(where, decl, role, *lines):
        if where is not None:
            found.append({**source.span(where), "target": target(decl), "role": role,
                          "hover": "\n\n".join(line for line in lines if line)})

    def known(node, what):
        """"Value here: 60.0 to 62.5", if the analysis ran and tracks it."""
        value = value_text(values.get(id(node)))
        return f"{what}: {value}" if value else ""

    uses = {}                                   # exercise -> how many `do` lines use it
    for perform in ast.find_all(program, ast.Perform):
        if perform.decl is not None:
            uses[id(perform.decl)] = uses.get(id(perform.decl), 0) + 1

    for node in ast.find_all(program, ast.VarDecl, ast.Assign, ast.Name, ast.Perform, ast.Exercise):
        if isinstance(node, ast.VarDecl):
            add(node.name_pos, node, "definition", code(node.pos.text(text)),
                known(node, "Starts at"))
        elif isinstance(node, ast.Assign) and node.decl is not None:
            add(node.name_pos, node.decl, "write", code(header(node.decl)),
                known(node, "After this line"))
        elif isinstance(node, ast.Name) and isinstance(node.decl, ast.Builtin):
            _, assumed = BUILTINS[node.name]
            add(node.pos, None, "read", code(f"{node.name} : {node.decl.type}"),
                f"Given by the athlete during the workout. The analyses assume {value_text(assumed)}.")
        elif isinstance(node, ast.Name) and node.decl is not None:
            add(node.pos, node.decl, "read", code(header(node.decl)), known(node, "Value here"))
        elif isinstance(node, ast.Perform) and node.decl is not None:
            volume = values.get(id(node))
            add(node.name_pos, node.decl, "read", code(node.decl.pos.text(text)),
                f"This line: {kilos(volume)}" if volume is not None else "")
        elif isinstance(node, ast.Exercise):
            count = uses.get(id(node), 0)
            add(node.name_pos, node, "definition", code(node.pos.text(text)),
                f"Used in {count} `do` line{'s' if count != 1 else ''}.")
    return found


# ---- quick fixes ---------------------------------------------------------------
# A fix is a title and the text edits that make it:
#   {"title": "...", "edits": [{line, column, end_line, end_column, "new_text"}]}

SUGGESTION = re.compile(r"'(?P<wrong>[^']+)'.*\(did you mean '(?P<right>[^']+)'\?\)")


def did_you_mean_fix(span, message, source):
    """For "... 'legz' ... (did you mean 'legs'?)": replace legz with legs.
    The error underlines a whole attribute or name, so look for the wrong word
    inside it (as a whole word, so 'leg' is never found inside 'legs')."""
    match = SUGGESTION.search(message)
    if not match or span["line"] != span["end_line"]:
        return None
    wrong, right = match["wrong"], match["right"]
    inside = source.text(span["line"], span["column"], span["end_column"])
    found = [m.start() for m in re.finditer(rf"(?<!\w){re.escape(wrong)}(?!\w)", inside)]
    if len(found) != 1:
        return None
    column = span["column"] + found[0]
    return {"title": f"Change '{wrong}' to '{right}'",
            "edits": [{"line": span["line"], "column": column, "end_line": span["line"],
                       "end_column": column + len(wrong), "new_text": right}]}


def remove_line_fix(stmt, source, title):
    """Delete a statement that is alone on its line(s), with a comment after
    it if there is one (it was about that statement). Otherwise no fix: cutting
    part of a line could leave something odd behind."""
    pos = stmt.pos
    before = source.text(pos.line, 1, pos.column)
    after = source.text(pos.end_line, pos.end_column, source.line_end(pos.end_line))
    if before.strip() or not (after.strip() == "" or after.strip().startswith("//")):
        return None
    return {"title": title,
            "edits": [{"line": pos.line, "column": 1, "end_line": pos.end_line + 1,
                       "end_column": 1, "new_text": ""}]}


def unused_value_fix(stmt, message, source):
    """Removing an assignment nobody reads is always safe. A declaration only
    when the variable is never read at all: otherwise the reads below would
    lose their declaration."""
    if isinstance(stmt, ast.Assign):
        return remove_line_fix(stmt, source, "Remove this assignment")
    if message.endswith("is never used"):
        return remove_line_fix(stmt, source, f"Remove '{stmt.name}'")
    return None


def dead_code_fix(stmt, message, source):
    """The same removal the `remove-dead-code` command makes, for one piece."""
    change = removal(stmt, message, [line.rstrip("\r") for line in source.lines])
    if change is None:
        return None
    first, last, new = change
    title = "Keep only the part that runs" if new else "Remove the code that never runs"
    return {"title": title,
            "edits": [{"line": first, "column": 1, "end_line": last + 1, "end_column": 1,
                       "new_text": "".join(line + "\n" for line in new)}]}


def with_fix(item, fix):
    """A diagnostic with its quick fix, if there is one."""
    if fix is not None:
        item["fixes"] = [fix]
    return item


# ---- everything together ----------------------------------------------------

def analyze(text):
    """Everything the extension shows, for one version of the file."""
    source = Source(text)
    result = {"diagnostics": [], "symbols": [], "volumes": [], "names": []}
    try:
        tree = parser.parse(text)
    except UnexpectedInput as error:
        result["diagnostics"].append(syntax_error(error, source))
        return result

    program = ast.to_ast(tree)
    result["symbols"] = outline(program, source)
    errors = check_with_places(program)
    for message, where in errors:
        if where is not None:
            span = source.span(where)
        else:
            span = {"line": 1, "column": 1, "end_line": 1, "end_column": source.line_end(1)}
        result["diagnostics"].append(with_fix(diagnostic(span, message, "semantic"),
                                              did_you_mean_fix(span, message, source)))
    if errors:
        # the analyses expect a valid program, but the checker has still linked
        # every name it could to its declaration, so definition and hover work
        result["names"] = names(program, text, source, {})
        return result

    # we just checked it ourselves, so tell the analyses not to check it again
    program.checked = True
    for node, message in dead_code_found(program):
        result["diagnostics"].append(with_fix(
            diagnostic(source.span(node.pos), message, "dead code", "warning"),
            dead_code_fix(node, message, source)))
    for node, message in unused_values_found(program):
        result["diagnostics"].append(with_fix(
            diagnostic(source.span(node.pos), message, "unused value", "warning"),
            unused_value_fix(node, message, source)))

    report = volume_ranges(program)
    weeks = {(routine.name, week.number): week
             for routine in ast.find_all(program, ast.Routine) for week in routine.weeks}
    for rise in volume_rises(report):
        week = weeks[(rise.routine, rise.week)]
        result["diagnostics"].append(diagnostic(source.span(week.pos), rise.message(),
                                                "volume", "warning"))
    result["volumes"] = volumes(program, report, source)
    result["names"] = names(program, text, source, report.values)
    return result


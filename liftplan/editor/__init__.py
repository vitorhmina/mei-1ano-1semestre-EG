"""What the VS Code extension (vscode-extension/) asks for.

The extension sends the text of the open file on stdin and gets JSON back:

    python -m liftplan editor < plan.lp

    {"diagnostics": [...],   errors and warnings, with where they are
     "symbols": [...],       the outline: program > routines > weeks > days > sessions
     "volumes": [...]}       volume range of each session, shown above it

Lines and columns count from 1; the extension converts them for VS Code.
"""
import json
import sys

from lark.exceptions import UnexpectedCharacters, UnexpectedInput, UnexpectedToken

from ..analysis.dead_code import dead_code_found
from ..analysis.volume_range import volume_ranges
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


def volumes(program, source):
    """The volume shown above each session."""
    nodes = session_nodes(program)
    found = []
    for s in volume_ranges(program).sessions:
        node = nodes.get((s.routine, s.week, s.day, s.name))
        if node is None:
            continue
        lo, hi = s.volume.lo, s.volume.hi
        text_ = f"{amount(lo)} kg" if lo == hi else f"{amount(lo)} to {amount(hi)} kg"
        found.append({**source.span(node.pos), "text": f"Volume: {text_}"})
    return found


# ---- everything together ----------------------------------------------------

def analyze(text):
    """Everything the extension shows, for one version of the file."""
    source = Source(text)
    result = {"diagnostics": [], "symbols": [], "volumes": []}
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
        result["diagnostics"].append(diagnostic(span, message, "semantic"))
    if errors:
        return result               # the analyses expect a valid program

    program.checked = True
    for node, message in dead_code_found(program):
        result["diagnostics"].append(diagnostic(source.span(node.pos), message,
                                                "dead code", "warning"))
    result["volumes"] = volumes(program, source)
    return result


def main():
    """Read the file's text and answer with JSON."""
    # utf-8-sig drops the BOM PowerShell adds when you pipe a file in
    text = sys.stdin.buffer.read().decode("utf-8-sig")
    sys.stdout.write(json.dumps(analyze(text)))

"""What the VS Code extension (vscode-extension/) asks for.

The extension sends the text of the open file on stdin and gets JSON back:

    python -m liftplan editor < plan.lp

    {"diagnostics": [...],   errors and warnings, with where they are
     "symbols": [...],       the outline: program > routines > weeks > days > sessions
     "volumes": [...]}       volume range of each session, shown above it

Positions are 1-based, like Lark's; the end column points just past the
last character. The extension turns them into VS Code's 0-based ones.
"""
import json
import sys

from lark import Token
from lark.exceptions import UnexpectedCharacters, UnexpectedInput, UnexpectedToken

from .analysis.dead_code import dead_code_found
from .analysis.volume_range import volume_ranges
from .language.checker import check_with_places
from .language.parser import parser


class Source:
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

def symbol(name, detail, kind, node, name_token, source, children=()):
    return {"name": name, "detail": detail, "kind": kind,
            "range": {"line": node.meta.line, "column": node.meta.column,
                      "end_line": node.meta.end_line, "end_column": node.meta.end_column},
            "selection": source.span(name_token),
            "children": list(children)}


def outline(tree, source):
    found = []
    for decl in tree.children[1:]:
        name = decl.children[0]
        if decl.data in ("var_decl", "const_decl"):
            kind = "constant" if decl.data == "const_decl" else "variable"
            found.append(symbol(str(name), str(decl.children[1]), kind, decl, name, source))
        elif decl.data == "exercise_decl":
            found.append(symbol(str(name), "exercise", "class", decl, name, source))
        elif decl.data == "routine_decl":
            weeks = []
            for week in decl.children[1:]:
                number, *days = week.children
                day_symbols = []
                for day in days:
                    day_name, *sessions = day.children
                    session_symbols = [symbol(str(s.children[0])[1:-1], "session", "method",
                                              s, s.children[0], source) for s in sessions]
                    day_symbols.append(symbol(str(day_name), "", "event", day, day_name,
                                              source, session_symbols))
                weeks.append(symbol(f"week {number}", "", "namespace", week, number,
                                    source, day_symbols))
            found.append(symbol(str(name), "routine", "module", decl, name, source, weeks))
    program = tree.children[0]
    return [symbol(str(program), "program", "package", tree, program, source, found)]


# ---- volume above each session ---------------------------------------------

def session_nodes(tree):
    """(routine, week, day, session name) -> session node"""
    found = {}
    for routine in tree.find_data("routine_decl"):
        for week in routine.children[1:]:
            for day in week.children[1:]:
                for session in day.children[1:]:
                    key = (str(routine.children[0]), int(week.children[0]),
                           str(day.children[0]), str(session.children[0])[1:-1])
                    found[key] = session
    return found


def amount(x):
    return f"{x:g}" if x != float("inf") else "unbounded"


def volumes(tree, text, source):
    nodes = session_nodes(tree)
    found = []
    for s in volume_ranges(tree, text).sessions:
        node = nodes.get((s.routine, s.week, s.day, s.name))
        if node is None:
            continue
        lo, hi = s.volume.lo, s.volume.hi
        text_ = f"{amount(lo)} kg" if lo == hi else f"{amount(lo)} to {amount(hi)} kg"
        found.append({**source.span(node.meta), "text": f"Volume: {text_}"})
    return found


# ---- everything together ----------------------------------------------------

def analyze(text):
    source = Source(text)
    result = {"diagnostics": [], "symbols": [], "volumes": []}
    try:
        tree = parser.parse(text)
    except UnexpectedInput as error:
        result["diagnostics"].append(syntax_error(error, source))
        return result

    result["symbols"] = outline(tree, source)
    errors = check_with_places(tree)
    for message, where in errors:
        if isinstance(where, Token) or getattr(where, "line", None) is not None:
            span = source.span(where)
        else:
            span = {"line": 1, "column": 1, "end_line": 1, "end_column": source.line_end(1)}
        result["diagnostics"].append(diagnostic(span, message, "semantic"))
    if errors:
        return result               # the analyses expect a valid program

    for node, message in dead_code_found(tree, text):
        result["diagnostics"].append(diagnostic(source.span(node.meta), message,
                                                "dead code", "warning"))
    result["volumes"] = volumes(tree, text, source)
    return result


def main():
    text = sys.stdin.buffer.read().decode("utf-8-sig")
    sys.stdout.write(json.dumps(analyze(text)))

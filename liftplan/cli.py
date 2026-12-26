"""Command line: python -m liftplan <command> FILE

    check      semantic errors and the guaranteed volume
    graph      control-flow graph (DOT, or SVG/PNG/PDF with Graphviz) and its metrics
    data-flow  data-flow graph: where each value comes from
    volume     volume range [min, max] per session, week and program, and
               weeks whose volume rises more than 10% on the week before
    dead-code  if branches and loops that never run
    remove-dead-code  the program without them (comments and layout kept)
    unused     values that are set but nothing reads (from the data-flow graph)
    analyze    every analysis, one after the other
    export     calendar file (.ics) for Google Calendar, Outlook, ...
    from-ics   rebuild the program from an exported calendar
    ast        abstract syntax tree (DOT, or SVG/PNG/PDF with Graphviz)
    format     the program laid out the standard way (through the AST)
    editor     language server (LSP) for VS Code and other editors
"""
import argparse
import os
import sys
from datetime import date, datetime

from lark.exceptions import UnexpectedInput

from .analysis.dead_code import dead_code, remove_dead_code
from .analysis.unused_values import unused_values
from .analysis.volume_range import BUILTINS, report_table, volume_ranges, volume_rises
from .calendar_export.ics import first_monday, from_ics, to_ics
from .intermediate_representations.control_flow import build_control_flow_graph, metrics_table, to_dot, write_graph
from .ast import Routine as AstRoutine, find_all as ast_find_all, to_ast
from .checker import check_program
from .parser import parser


class Failed(Exception):
    """Something went wrong and we've already told the user what."""


def load(path):
    """Read, parse and check a program. Returns (source, checked AST, checker).
    The Lark tree is only used here, to build the AST; every command after
    that works on the AST."""
    # Every command goes through here, so they all stop at the same point: a
    # program with syntax or semantic errors never reaches the graphs, analyses
    # or export, which can then assume a valid program.
    try:
        with open(path, encoding="utf-8") as f:
            source = f.read()
    except OSError as e:
        msg = f"{path}: cannot read file ({e.strerror})"
        # easy mistake: running it on "leg_day.lp" instead of "examples/leg_day.lp"
        example = os.path.join("examples", os.path.basename(path))
        if os.path.isfile(example):
            msg += f"; did you mean {example}?"
        print(msg, file=sys.stderr)
        raise Failed
    try:
        tree = parser.parse(source)
    except UnexpectedInput as e:
        print(f"{path}:{e.line}:{e.column}: syntax error\n{e.get_context(source)}", end="")
        raise Failed
    program = to_ast(tree)
    checker = check_program(program)
    if checker.errors:
        # Same "file:line:column:" form as the syntax errors (and as gcc), so
        # the VS Code terminal makes them clickable. The checker keeps its own
        # "line N: ..." form, which the tests read; the column comes from the
        # Pos it stores next to each error.
        for error, where in zip(checker.errors, checker.places):
            line, message = error.split(": ", 1)
            place = f"{where.line}:{where.column}" if where is not None else line.split()[1]
            print(f"{path}:{place}: {message}")
        raise Failed
    return source, program, checker


def cmd_check(args):
    """Show the errors, or the guaranteed volume of each session."""
    _, _, checker = load(args.file)
    print("OK - no semantic errors")
    for (week, day, name), vol in checker.sessions.items():
        print(f"  week {week}, {day}, session {name!r}: guaranteed volume {vol}")
    print(f"  program total: {checker.total}")


def cmd_graph(args):
    """Draw the control-flow graph and show its metrics."""
    _, program, _ = load(args.file)
    graph = build_control_flow_graph(program)
    dot = to_dot(graph)
    if args.output:
        write_graph(dot, args.output)
        print(f"Control-flow graph written to {args.output}")
        print(metrics_table(graph))
    else:
        # DOT on stdout and the table on stderr, so `... graph f.lp | dot -Tpng`
        # still gets a clean DOT file
        sys.stdout.write(dot)
        print(metrics_table(graph), file=sys.stderr)


def cmd_data_flow(args):
    """Draw the data-flow graph."""
    from .intermediate_representations import data_flow
    _, program, _ = load(args.file)
    dot = data_flow.to_dot(data_flow.build_data_flow_graph(program))
    if args.output:
        write_graph(dot, args.output)
        print(f"Data-flow graph written to {args.output}")
    else:
        sys.stdout.write(dot)


def show_volume(program):
    """Print the volume table, then any week that rises too much."""
    report = volume_ranges(program)
    assumed = ", ".join(f"{name} in {value}" for name, (_, value) in BUILTINS.items())
    print("Volume range [min, max] in kg, over every execution path")
    print(f"(assuming {assumed})")
    print()
    print(report_table(report))
    weeks = {(routine.name, week.number): week
             for routine in ast_find_all(program, AstRoutine) for week in routine.weeks}
    rises = volume_rises(report)
    if rises:
        print()
    for rise in rises:
        line = weeks[(rise.routine, rise.week)].pos.line
        print(f"line {line}: warning: routine {rise.routine}: {rise.message()}")


def show_dead_code(program):
    """Print the dead code warnings."""
    found = dead_code(program)
    print("\n".join(found) if found else "No dead code")


def show_unused_values(program):
    """Print the values that nothing reads."""
    found = unused_values(program)
    print("\n".join(found) if found else "No unused values")


def cmd_volume(args):
    """Show the volume ranges."""
    _, program, _ = load(args.file)
    show_volume(program)


def cmd_dead_code(args):
    """Show the code that never runs."""
    _, program, _ = load(args.file)
    show_dead_code(program)


def cmd_remove_dead_code(args):
    """Write the program without the code that never runs."""
    source, _, _ = load(args.file)          # stops here if the program has errors
    text, removed, left = remove_dead_code(source)
    for warning in left:
        print(warning, file=sys.stderr)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"{removed} piece{'s' if removed != 1 else ''} of dead code removed; "
              f"program written to {args.output}")
    else:
        sys.stdout.write(text)
        # the count goes to stderr, so `... > clean.lp` gets only the program
        print(f"{removed} piece{'s' if removed != 1 else ''} of dead code removed", file=sys.stderr)


def cmd_unused(args):
    """Show the values that nothing reads."""
    _, program, _ = load(args.file)
    show_unused_values(program)


def cmd_analyze(args):
    """Run every analysis."""
    _, program, _ = load(args.file)
    show_volume(program)
    print()
    show_dead_code(program)
    show_unused_values(program)


def cmd_export(args):
    """Write the program as a calendar."""
    source, program, _ = load(args.file)
    start = first_monday(args.start or date.today())
    text = to_ics(source, program, start, at=args.time, duration=args.duration)
    if args.output:
        os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
        with open(args.output, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        n = text.count("BEGIN:VEVENT")
        print(f"{n} sessions written to {args.output} (week 1 starts on {start:%A %Y-%m-%d})")
    else:
        # write bytes, otherwise Windows turns our CRLF line ends into CR CR LF
        sys.stdout.flush()
        sys.stdout.buffer.write(text.encode("utf-8"))


def cmd_from_ics(args):
    """Get the program back from a calendar."""
    try:
        with open(args.file, encoding="utf-8", newline="") as f:
            source = from_ics(f.read())
    except (OSError, KeyError, ValueError) as e:
        print(f"{args.file}: not a calendar exported by LiftPlan ({e})", file=sys.stderr)
        raise Failed
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(source)
        print(f"program written to {args.output}")
    else:
        sys.stdout.write(source)


def read_ast(path):
    """The AST of a file. Only the syntax has to be right: the AST of a
    program with semantic errors can still be printed or drawn."""
    from .ast import parse
    try:
        with open(path, encoding="utf-8") as f:
            source = f.read()
    except OSError as e:
        print(f"{path}: cannot read file ({e.strerror})", file=sys.stderr)
        raise Failed
    try:
        return parse(source)
    except UnexpectedInput as e:
        print(f"{path}:{e.line}:{e.column}: syntax error\n{e.get_context(source)}", end="")
        raise Failed


def cmd_format(args):
    """Write the program neatly laid out."""
    from .ast import pretty
    text = pretty(read_ast(args.file))
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"formatted program written to {args.output} (comments are not kept)")
    else:
        sys.stdout.write(text)


def cmd_ast(args):
    """Draw the syntax tree."""
    from .ast_graph import find_session, to_dot
    from .checker import check_program
    program = read_ast(args.file)
    check_program(program)          # fills in the types drawn on the expressions
    root = program
    if args.session:
        root = find_session(program, args.session)
        if root is None:
            print(f"{args.file}: no session called {args.session!r}", file=sys.stderr)
            raise Failed
    dot = to_dot(root)
    if args.output:
        write_graph(dot, args.output)
        print(f"AST written to {args.output}")
    else:
        sys.stdout.write(dot)


def cmd_editor(args):
    """Start the language server; the editor talks to it over stdin/stdout."""
    from .editor.server import main as server_main
    server_main()


def iso_date(text):
    """Read a date like 2026-12-07."""
    return datetime.strptime(text, "%Y-%m-%d").date()


def clock(text):
    """Read a time like 18:30."""
    return datetime.strptime(text, "%H:%M").time()


def main(argv=None):
    """Work out which command was typed and run it."""
    ap = argparse.ArgumentParser(prog="liftplan", description="LiftPlan toolchain")
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("check", help="semantic check and guaranteed volume")
    p.add_argument("file", help="LiftPlan program (.lp)")
    p.set_defaults(run=cmd_check)

    p = sub.add_parser("graph", aliases=["cfg"], help="control-flow graph and its metrics")
    p.add_argument("file", help="LiftPlan program (.lp)")
    p.add_argument("-o", "--output",
                   help="output file: .dot, or .svg/.png/.pdf (needs Graphviz); "
                        "default: DOT on stdout, metrics on stderr")
    p.set_defaults(run=cmd_graph)

    p = sub.add_parser("data-flow", help="data-flow graph: where each value comes from")
    p.add_argument("file", help="LiftPlan program (.lp)")
    p.add_argument("-o", "--output",
                   help="output file: .dot, or .svg/.png/.pdf (needs Graphviz); default: DOT on stdout")
    p.set_defaults(run=cmd_data_flow)

    p = sub.add_parser("volume", help="volume range [min, max] per session, week and program; "
                                      "warns of weekly rises over 10%%")
    p.add_argument("file", help="LiftPlan program (.lp)")
    p.set_defaults(run=cmd_volume)

    p = sub.add_parser("dead-code", help="if branches and loops that never run")
    p.add_argument("file", help="LiftPlan program (.lp)")
    p.set_defaults(run=cmd_dead_code)

    p = sub.add_parser("remove-dead-code", help="the program without the code that never runs")
    p.add_argument("file", help="LiftPlan program (.lp)")
    p.add_argument("-o", "--output", help="output .lp file (default: stdout)")
    p.set_defaults(run=cmd_remove_dead_code)

    p = sub.add_parser("unused", help="values that are set but nothing reads")
    p.add_argument("file", help="LiftPlan program (.lp)")
    p.set_defaults(run=cmd_unused)

    p = sub.add_parser("analyze", help="every analysis: volume range, dead code and unused values")
    p.add_argument("file", help="LiftPlan program (.lp)")
    p.set_defaults(run=cmd_analyze)

    p = sub.add_parser("export", help="calendar (.ics) for Google Calendar, Outlook, ...")
    p.add_argument("file", help="LiftPlan program (.lp)")
    p.add_argument("-o", "--output", help="output .ics file (default: stdout)")
    p.add_argument("--start", type=iso_date, metavar="YYYY-MM-DD",
                   help="first day of week 1, moved to the next monday if needed "
                        "(default: the next monday)")
    p.add_argument("--time", type=clock, metavar="HH:MM",
                   help="start time of the sessions (default: all-day events)")
    p.add_argument("--duration", type=int, default=60, metavar="MIN",
                   help="length of a timed session in minutes (default: 60)")
    p.set_defaults(run=cmd_export)

    p = sub.add_parser("from-ics", help="rebuild the program from an exported calendar")
    p.add_argument("file", help="calendar made by 'export' (.ics)")
    p.add_argument("-o", "--output", help="output .lp file (default: stdout)")
    p.set_defaults(run=cmd_from_ics)

    p = sub.add_parser("ast", help="the abstract syntax tree, as DOT or an image")
    p.add_argument("file", help="LiftPlan program (.lp)")
    p.add_argument("-o", "--output",
                   help="output file: .dot, or .svg/.png/.pdf (needs Graphviz); default: DOT on stdout")
    p.add_argument("--session", metavar="NAME", help="draw only this session (a whole program is wide)")
    p.set_defaults(run=cmd_ast)

    p = sub.add_parser("format", help="the program laid out the standard way (comments are dropped)")
    p.add_argument("file", help="LiftPlan program (.lp)")
    p.add_argument("-o", "--output", help="output .lp file (default: stdout)")
    p.set_defaults(run=cmd_format)

    p = sub.add_parser("editor", help="language server (LSP) for VS Code and other editors")
    p.set_defaults(run=cmd_editor)

    args = ap.parse_args(argv)
    try:
        args.run(args)
    except Failed:
        return 1
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0

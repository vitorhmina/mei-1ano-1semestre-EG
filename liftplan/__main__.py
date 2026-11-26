"""Command-line interface: python -m liftplan <command> FILE.lp

Commands:
    check   parse the program, report semantic errors and guaranteed volume
    cfg     build the control-flow graph (DOT, or SVG/PNG/PDF with Graphviz)
            and print its metrics
    analyze static analyses: volume range [min, max] per session, week and
            program
    export  transformation to iCalendar (.ics), for Google Calendar & co.
    from-ics
            rebuild the LiftPlan program from an exported calendar
"""
import argparse
from datetime import date, datetime
import os
import sys

from lark.exceptions import UnexpectedInput

from .cfg import build_cfg, metrics_table, to_dot, write_graph
from .checker import check_tree, parser
from .ical import first_monday, from_ics, to_ics
from .volume import BUILTINS, report_table, volume_ranges


class Failed(Exception):
    """The program has errors; they have already been printed."""


def load(path):
    """Read, parse and check a program; returns (source, tree, check result)."""
    try:
        with open(path, encoding="utf-8") as f:
            source = f.read()
    except OSError as e:
        msg = f"{path}: cannot read file ({e.strerror})"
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
    result = check_tree(tree)
    errors = result[0]
    if errors:
        print("\n".join(errors))
        raise Failed
    return source, tree, result


def cmd_check(args):
    _, _, (_, total, sessions) = load(args.file)
    print("OK - no semantic errors")
    for (week, day, name), vol in sessions.items():
        print(f"  week {week}, {day}, session {name!r}: guaranteed volume {vol}")
    print(f"  program total: {total}")


def cmd_cfg(args):
    source, tree, _ = load(args.file)
    cfg = build_cfg(source, tree)
    dot = to_dot(cfg, source)
    if args.output:
        write_graph(dot, args.output)
        print(f"CFG written to {args.output}")
        print(metrics_table(cfg))
    else:
        sys.stdout.write(dot)
        print(metrics_table(cfg), file=sys.stderr)


def cmd_analyze(args):
    _, tree, _ = load(args.file)
    report = volume_ranges(tree)
    assumed = ", ".join(f"{name} in {value}" for name, (_, value) in BUILTINS.items())
    print("Volume range [min, max] in kg, over every execution path")
    print(f"(assuming {assumed})")
    print()
    print(report_table(report))


def cmd_export(args):
    source, tree, _ = load(args.file)
    start = first_monday(args.start or date.today())
    text = to_ics(source, tree, start, at=args.time, duration=args.duration)
    if args.output:
        os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
        with open(args.output, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        n = text.count("BEGIN:VEVENT")
        print(f"{n} sessions written to {args.output} (week 1 starts on {start:%A %Y-%m-%d})")
    else:                                   # bytes: keep CRLF as is on Windows
        sys.stdout.flush()
        sys.stdout.buffer.write(text.encode("utf-8"))


def cmd_from_ics(args):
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


def iso_date(text):
    return datetime.strptime(text, "%Y-%m-%d").date()


def clock(text):
    return datetime.strptime(text, "%H:%M").time()


def main(argv=None):
    ap = argparse.ArgumentParser(prog="liftplan", description="LiftPlan toolchain")
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("check", help="semantic check and guaranteed volume")
    p.add_argument("file", help="LiftPlan program (.lp)")
    p.set_defaults(run=cmd_check)

    p = sub.add_parser("cfg", help="control-flow graph and its metrics")
    p.add_argument("file", help="LiftPlan program (.lp)")
    p.add_argument("-o", "--output",
                   help="output file: .dot, or .svg/.png/.pdf (needs Graphviz); "
                        "default: DOT on stdout, metrics on stderr")
    p.set_defaults(run=cmd_cfg)

    p = sub.add_parser("analyze", help="static analyses (volume range)")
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

    args = ap.parse_args(argv)
    try:
        args.run(args)
    except Failed:
        return 1
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

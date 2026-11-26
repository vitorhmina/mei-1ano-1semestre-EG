"""Command-line interface: python -m liftplan <command> FILE.lp

Commands:
    check   parse the program, report semantic errors and guaranteed volume
    cfg     build the control-flow graph (DOT, or SVG/PNG/PDF with Graphviz)
            and print its metrics
    analyze static analyses: volume range [min, max] per session, week and
            program
"""
import argparse
import os
import sys

from lark.exceptions import UnexpectedInput

from .cfg import build_cfg, metrics_table, to_dot, write_graph
from .checker import check_tree, parser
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

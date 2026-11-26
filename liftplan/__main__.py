"""Command-line interface: python -m liftplan <command> FILE.lp

Commands:
    check   parse the program, report semantic errors and guaranteed volume
"""
import argparse
import sys

from .checker import check


def cmd_check(path):
    with open(path, encoding="utf-8") as f:
        errors, total, sessions = check(f.read())
    if errors:
        print("\n".join(errors))
        return 1
    print("OK - no semantic errors")
    for (week, day, name), vol in sessions.items():
        print(f"  week {week}, {day}, session {name!r}: guaranteed volume {vol}")
    print(f"  program total: {total}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="liftplan", description="LiftPlan toolchain")
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("check", help="semantic check and guaranteed volume")
    p.add_argument("file", help="LiftPlan program (.lp)")
    args = ap.parse_args(argv)
    if args.command == "check":
        return cmd_check(args.file)


if __name__ == "__main__":
    sys.exit(main())

"""LiftPlan: a domain-specific language for strength-training programs.

    grammar.lark, parser.py   the grammar and the Lark parser
    ast.py, ast_graph.py      the AST, its pretty-printer and its drawing
    checker.py                semantic checks; fills in the AST
    intermediate_representations/   the control-flow and data-flow graphs
    analysis/                 static analyses: volume range and dead code
    calendar_export/          export to a calendar (.ics) and back
    cli.py                    the command line (python -m liftplan)
    editor/                   the language server (server.py, LSP) and the VS Code
                              extension that starts it (vscode-extension/)

The pipeline: source --parser--> Lark tree --to_ast--> AST --checker-->
checked AST (types, declarations), and every tool after that (graph,
analyses, export, editor) works on the checked AST. `elaborate` does the
whole front end in one call.

The idea behind this split: the parser only knows the *shape* of a program,
the checker knows what it *means* (names, types, units), and the tools after
it can assume the program is valid. So a tool never has to deal with
undeclared names or wrong types again; it just reads the annotations the
checker left on the AST (`type` on expressions, `decl` on names).
"""
from .analysis.volume_range import volume_ranges
from .intermediate_representations.control_flow import build_control_flow_graph
from . import ast
from .checker import check, elaborate
from .parser import parser

__all__ = ["ast", "build_control_flow_graph", "check", "elaborate", "parser", "volume_ranges"]

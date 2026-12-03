"""LiftPlan: a domain-specific language for strength-training programs.

    language/          grammar, parser, AST and semantic checker
    flow_graph/        flow graphs of a program (the control-flow graph)
    analysis/          static analyses: volume range and dead code
    calendar_export/   export to a calendar (.ics) and back
    editor.py          what the VS Code extension asks for
    cli.py             the command line (python -m liftplan)

The pipeline: source --parser--> Lark tree --to_ast--> AST --checker-->
checked AST (types, declarations), and every tool after that (graph,
analyses, export, editor) works on the checked AST. `elaborate` does the
whole front end in one call.
"""
from .analysis.volume_range import volume_ranges
from .flow_graph.control_flow import build_control_flow_graph
from .language import ast
from .language.checker import check, elaborate
from .language.parser import parser

__all__ = ["ast", "build_control_flow_graph", "check", "elaborate", "parser", "volume_ranges"]

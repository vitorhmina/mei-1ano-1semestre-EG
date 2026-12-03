"""LiftPlan: a domain-specific language for strength-training programs.

    language/          grammar, parser and semantic checker
    flow_graph/        flow graphs of a program (the control-flow graph)
    analysis/          volume range analysis
    calendar_export/   export to a calendar (.ics) and back
    cli.py             the command line (python -m liftplan)
"""
from .analysis.volume_range import volume_ranges
from .flow_graph.control_flow import build_control_flow_graph
from .language.checker import check
from .language.parser import parser

__all__ = ["build_control_flow_graph", "check", "parser", "volume_ranges"]

"""The LiftPlan parser: an LALR(1) parser that Lark builds from grammar.lark."""
from lark import Lark

# propagate_positions keeps line numbers and source positions on every node,
# which the error messages and the calendar export need.
parser = Lark.open("grammar.lark", rel_to=__file__, parser="lalr",
                   propagate_positions=True, debug=True)

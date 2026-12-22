"""The LiftPlan parser: an LALR(1) parser that Lark builds from grammar.lark."""
from lark import Lark

# Why LALR(1): it reads the program once, left to right, with one token of
# lookahead, so parsing is linear in the size of the file. Lark also checks the
# grammar when it builds the tables: a shift/reduce or reduce/reduce conflict
# would stop it here, so "it builds" already tells us the grammar is not
# ambiguous (report, chapter 4). With parser="lalr" Lark uses a *contextual*
# lexer by default: at each point it only tries the terminals the parser can
# accept there, which is what lets kg/lb/s/min and the day names still be used
# as ordinary names elsewhere (see grammar.lark).
#
# propagate_positions keeps line numbers and source positions on every node,
# which the error messages and the calendar export need.
# debug=True makes Lark print warnings about the grammar (e.g. collisions
# between terminals) instead of staying quiet.
parser = Lark.open("grammar.lark", rel_to=__file__, parser="lalr",
                   propagate_positions=True, debug=True)

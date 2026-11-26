"""Execution order of a LiftPlan program, shared by the CFG and the analyses.

A program runs its global declarations and its sessions in calendar order:
routines as written, weeks by number, days from monday to sunday, and the
sessions of a day as written. Exercise declarations are not executed.
"""
from collections import namedtuple

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

Decl = namedtuple("Decl", "tree")                               # global var / const
SessionRef = namedtuple("SessionRef", "routine week day name block")


def execution_order(tree):
    """Yield the executed parts of a program (a `start` tree) in order:
    Decl for global declarations, SessionRef for sessions."""
    for d in tree.children[1:]:                                 # children[0]: name
        if d.data in ("var_decl", "const_decl"):
            yield Decl(d)
        elif d.data == "routine_decl":
            yield from sessions(d)


def sessions(routine):
    """The sessions of a routine in calendar order."""
    rname, *weeks = routine.children
    for w in sorted(weeks, key=lambda w: int(w.children[0])):
        wnum, *days = w.children
        for d in sorted(days, key=lambda d: WEEKDAYS.index(str(d.children[0]))):
            dname, *sess = d.children
            for s in sess:
                sname, block = s.children
                yield SessionRef(str(rname), int(wnum), str(dname), str(sname).strip('"'), block)

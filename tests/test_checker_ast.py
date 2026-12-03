"""What the checker writes into the AST: types and declarations."""
from liftplan.language import ast
from liftplan.language.checker import check, check_program


def checked(src):
    program = ast.parse(src)
    checker = check_program(program)
    return program, checker


def session(program):
    (routine,) = [d for d in program.decls if isinstance(d, ast.Routine)]
    return routine.weeks[0].days[0].sessions[0]


SRC = '''program P {
    const base : float = 60.0;
    var w : float = base;
    exercise Squat { category: "legs" }
    routine R {
        week 1 {
            monday {
                session "A" {
                    var w : int = 2;
                    w = w + 1;
                    if (fatigue > 7 and last_rpe < 9.0) { rest 1 min; }
                    do Squat sets w reps 5 load base * 1.5 kg;
                }
            }
            friday {
                session "B" { w = w + 2.5; }
            }
        }
    }
}'''


def test_every_expression_gets_its_type():
    program, checker = checked(SRC)
    assert checker.errors == []
    decl, assign, if_, perform = session(program).body.stmts
    assert decl.value.type == "int"
    assert assign.value.type == "int" and assign.value.left.type == "int"
    assert if_.cond.type == "bool"
    assert (if_.cond.left.left.type, if_.cond.right.left.type) == ("int", "float")
    assert perform.load.value.type == "float"               # base * 1.5
    assert perform.sets.type == "int"


def test_names_point_to_their_declaration():
    program, _ = checked(SRC)
    const, global_w, squat, routine = program.decls
    local_w, assign, if_, perform = session(program).body.stmts
    assert assign.decl is local_w                           # the session's own w
    assert assign.value.left.decl is local_w
    assert perform.decl is squat
    assert perform.load.value.left.decl is const
    assert global_w.value.decl is const
    friday = routine.weeks[0].days[1].sessions[0]
    (friday_assign,) = friday.body.stmts
    assert friday_assign.decl is global_w                   # no local w on friday
    assert friday_assign.value.left.decl is global_w


def test_builtins():
    program, _ = checked(SRC)
    if_ = session(program).body.stmts[2]
    fatigue, last_rpe = if_.cond.left.left, if_.cond.right.left
    assert fatigue.decl is ast.BUILTINS["fatigue"] and fatigue.type == "int"
    assert last_rpe.decl is ast.BUILTINS["last_rpe"] and last_rpe.type == "float"


def test_errors_leave_no_declaration():
    program, checker = checked('program P { routine R { week 1 { monday { session "A" '
                               '{ x = 1; do Bench sets 1 reps 1; var y : int = z; } } } } }')
    assign, perform, decl = session(program).body.stmts
    assert len(checker.errors) == 3
    assert assign.decl is None and perform.decl is None and decl.value.decl is None
    assert decl.value.type == "error"


def test_checking_does_not_change_what_the_program_is():
    # the notes don't count when comparing, so a checked AST equals a fresh one
    program, _ = checked(SRC)
    assert program == ast.parse(SRC)


def test_a_text_rpe_is_an_error_not_a_crash():
    errors, _, _ = check('program P { exercise Squat { category: "legs" } routine R { week 1 { '
                         'monday { session "A" { do Squat sets 1 reps 1 rpe "hard"; } } } } }')
    assert errors == ["line 1: rpe must be numeric"]

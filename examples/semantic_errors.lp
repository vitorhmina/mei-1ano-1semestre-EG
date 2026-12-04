// The syntax is right, but every line with a comment breaks one semantic rule.
program Broken {
    const zero : int = 0;
    const zero : int = 0;                             // declared twice
    var goal : int = "a lot";                         // wrong type

    exercise Squat { category: "legs", equpment: "barbell" }     // unknown attribute
    exercise Row   { category: "bak" }                           // value not on the list
    exercise Plank { category: "core", category: "core" }        // attribute given twice
    exercise Curl  { category: 5 }                               // attribute isn't text
    exercise Curl  { category: "arms" }                          // exercise declared twice

    routine Gym {
        week 1 {
            monday {
                session "Names" {
                    do Deadlift sets 3 reps 10;       // exercise not declared
                    weight = 10;                      // variable not declared
                    last_rpe = 7.0;                   // built-in, read only
                    zero = 1;                         // constant
                    goal = 2.5;                       // a float in an int
                    rest pause;                       // name not declared
                    rest Squat;                       // an exercise isn't a value
                }
                session "Names" { }                   // same name on the same day
            }
            tuesday {
                session "Values" {
                    do Squat sets 2.5 reps 10;        // sets must be whole
                    do Squat sets 3 reps 10 rpe 15;   // RPE goes from 1 to 10
                    do Squat sets 3 reps 10 load "heavy";   // load isn't a number
                    do Squat sets 3 reps 10 load 60 min;    // wrong unit
                    rest 30 kg;                       // wrong unit
                    rest 60 / zero;                   // division by zero
                    rest 60 + "s";                    // adding text
                    rest -true;                       // minus something that isn't a number
                }
            }
            wednesday {
                session "Conditions" {
                    if (fatigue) { }                  // not true or false
                    if (fatigue and true) { }         // "and" needs true or false
                    if (fatigue > "high") { }         // can't compare these
                    repeat 2.5 times { }              // half a turn
                }
            }
            monday { session "Again" { } }            // monday twice in one week
        }
        week 3 { friday { session "Skipped" { } } }   // there is no week 2
    }
}

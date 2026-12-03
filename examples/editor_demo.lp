// Demo of the VS Code extension: open this file in the Extension Development Host.
// Colours, the Outline panel, the volume above each session and one dead-code
// warning are there from the start. Then try the edits at the bottom.
program EditorDemo {
    const bar : float = 20.0;
    var bench : float = 60.0;

    exercise BenchPress { category: "chest", equipment: "barbell" }
    exercise Squat      { category: "legs",  equipment: "barbell" }
    exercise Plank      { category: "core",  equipment: "bodyweight" }

    routine Strength {
        week 1 {
            monday {
                session "Push" {
                    repeat 3 times {
                        do BenchPress sets 1 reps 5 load bench kg rpe 8;
                        if (last_rpe < 7.0) {         // felt easy: go up
                            bench = bench + 2.5;
                        }
                        rest 2 min;
                    }
                    if (fatigue > 10) {               // fatigue only goes up to 10
                        do Plank sets 3 reps 1;
                    }
                }
            }
            thursday {
                session "Legs" {
                    var squat : float = bar + 80.0;
                    if (fatigue > 7) {
                        squat = squat * 0.9;
                    }
                    do Squat sets 5 reps 5 load squat kg rpe 8;
                    rest 3 min;
                    do Plank sets 3 reps 1;
                }
            }
        }
    }
}

// Things to try live:
//   1. line 17: change rpe 8 to rpe 12           -> error: out of range [1, 10]
//   2. line 9:  change "legs" to "leg"           -> error: did you mean 'legs'?
//   3. line 21: delete the ';' after 2 min       -> syntax error on the next line: expected ';'
//   4. line 23: change fatigue > 10 to > 5       -> the warning goes away
//   5. line 19: change 2.5 to 5.0                -> the Push volume above the session changes

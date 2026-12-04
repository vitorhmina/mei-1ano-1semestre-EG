// Uses everything the language has: every type and every statement.
program SummerPlan {
    // the four types
    const focus : string = "legs";
    const work_sets : int = 3;
    const plate : float = 20.0;
    const drop : float = -45.0;
    var bench : float = plate + 2 * plate;        // an expression works anywhere a value does
    var tired : bool = fatigue >= 8;

    exercise BenchPress { category: "chest", muscle: "chest", equipment: "barbell" }
    exercise Squat      { category: focus, muscle: "quads" }
    exercise Lunge      { category: focus }
    exercise PushUp     { category: "chest" }
    exercise Crunch     { category: "core" }

    routine Build {
        week 1 {
            monday {
                session "Push" {
                    do BenchPress sets work_sets reps 8 load bench kg rpe 8;
                    if (last_rpe <= 7.0) {                    // felt easy: go up
                        bench = bench + plate / 8;
                    } else {
                        bench = bench - 2.5;
                    }
                    rest 90 s;
                    do PushUp sets 3 reps 12;                 // no load: bodyweight
                }
                session "Core" {                              // a second session on the same day
                    circuit rounds 2 {
                        do Crunch sets 1 reps 20;
                        do PushUp sets 1 reps 10;
                        rest 30;                              // no unit: seconds
                    }
                }
            }
            thursday {
                session "Legs" {
                    var squat : float = 225.0;
                    var tired : bool = fatigue > 7;           // hides the global one in this session
                    if (tired) {
                        squat = squat + drop;
                    }
                    repeat 3 times {
                        do Squat sets 1 reps 5 load squat lb; // pounds are converted to kg
                        rest 2 min;
                    }
                }
            }
        }
        week 2 {
            monday {
                session "Push" {
                    do BenchPress sets work_sets reps 8 load bench kg rpe 8;
                    if (not tired and last_rpe < 9.0) {
                        do PushUp sets 2 reps 15;
                    }
                }
            }
        }
    }

    routine Deload {                                          // starts after Build ends
        week 1 {
            wednesday {
                session "Light Legs" {
                    do Lunge sets 2 reps 10 load plate / 2 kg;
                }
            }
        }
    }
}

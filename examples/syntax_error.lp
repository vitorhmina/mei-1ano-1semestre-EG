// One syntax error: the ';' is missing after "rpe 8".
program Typo {
    exercise Squat { category: "legs" }
    routine R {
        week 1 {
            monday {
                session "Legs" {
                    do Squat sets 3 reps 5 load 100 kg rpe 8
                    rest 2 min;
                }
            }
        }
    }
}

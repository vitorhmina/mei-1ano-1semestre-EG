program MyFirstPlan {
    exercise Squat { category: "legs", equpment: "barbell" }
    routine Gym {
        week 1 {
            monday {
                session "Legs" {
                    do Deadlift sets 3 reps 10;
                    do Squat sets 3 reps 10 rpe 15;
                    var goal : int = "a lot";
                    last_rpe = 7.0;
                }
            }
            monday { session "Abs" { rest 30 kg; } }
        }
        week 3 { tuesday { session "Abs" { rest 1 min; } } }
    }
}

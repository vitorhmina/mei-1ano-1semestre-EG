program Draft {
    const deload : bool = false;
    exercise Squat { category: "legs" }
    routine R {
        week 1 {
            monday {
                session "Legs" {
                    if (fatigue > 10) {          // fatigue only goes up to 10
                        rest 5 min;
                    }
                    if (deload) {
                        do Squat sets 3 reps 5 load 60 kg;
                    } else {
                        do Squat sets 5 reps 5 load 100 kg;
                    }
                    repeat 0 times {
                        do Squat sets 1 reps 10 load 40 kg;
                    }
                }
            }
        }
    }
}

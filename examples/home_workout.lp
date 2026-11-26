program HomeWorkout {
    exercise PushUp      { category: "chest" }
    exercise Squat       { category: "legs" }
    exercise PullUp      { category: "back", equipment: "door bar" }
    exercise DumbbellRow { category: "back", equipment: "dumbbells" }

    routine Home {
        week 1 {
            monday {
                session "Before Work" {
                    repeat 3 times {
                        do PushUp sets 1 reps 15;
                        do Squat sets 1 reps 20;
                        rest 1 min;
                    }
                }
                session "After Work" {
                    do PullUp sets 3 reps 6;
                    rest 2 min;
                    do DumbbellRow sets 3 reps 12 load 14.0 kg;
                }
            }
        }
    }
}

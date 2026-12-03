program MyGymPlan {
    // my current working weights
    var bench_weight : float = 60.0;
    var squat_weight : float = 70.0;

    exercise BenchPress     { category: "chest", equipment: "barbell" }
    exercise InclineDumbbellPress { category: "chest", equipment: "dumbbells" }
    exercise TricepPushdown { category: "arms", equipment: "cable" }
    exercise LatPulldown    { category: "back", equipment: "machine" }
    exercise SeatedRow      { category: "back", equipment: "cable" }
    exercise BicepCurl      { category: "arms", equipment: "dumbbells" }
    exercise Squat          { category: "legs", equipment: "barbell" }
    exercise LegPress       { category: "legs", equipment: "machine" }
    exercise ShoulderPress  { category: "shoulders", equipment: "dumbbells" }
    exercise Crunch         { category: "core" }
    exercise LegRaise       { category: "core" }

    routine Gym {
        week 1 {
            monday {
                session "Chest & Triceps" {
                    do BenchPress sets 4 reps 8 load bench_weight kg rpe 8;
                    if (last_rpe <= 7.0) {            // felt easy: go up next time
                        bench_weight = bench_weight + 2.5;
                    }
                    rest 2 min;
                    do InclineDumbbellPress sets 3 reps 10 load 20.0 kg;
                    rest 90 s;
                    do TricepPushdown sets 3 reps 12 load 25.0 kg;
                }
            }
            wednesday {
                session "Back & Biceps" {
                    do LatPulldown sets 4 reps 10 load 50.0 kg;
                    rest 90 s;
                    do SeatedRow sets 3 reps 10 load 45.0 kg;
                    rest 90 s;
                    do BicepCurl sets 3 reps 12 load 12.0 kg;
                }
            }
            friday {
                session "Legs & Shoulders" {
                    do Squat sets 4 reps 8 load squat_weight kg rpe 8;
                    if (last_rpe <= 7.0) {
                        squat_weight = squat_weight + 5.0;
                    }
                    rest 2 min;
                    do LegPress sets 3 reps 12 load 120.0 kg;
                    rest 90 s;
                    do ShoulderPress sets 3 reps 10 load 16.0 kg;
                    circuit rounds 3 {                // abs to finish
                        do Crunch sets 1 reps 20;
                        do LegRaise sets 1 reps 12;
                        rest 1 min;
                    }
                }
            }
        }
        week 2 {
            monday {
                session "Chest & Triceps" {
                    do BenchPress sets 4 reps 8 load bench_weight kg rpe 8;
                    if (last_rpe <= 7.0) {
                        bench_weight = bench_weight + 2.5;
                    }
                    rest 2 min;
                    do InclineDumbbellPress sets 3 reps 10 load 22.0 kg;
                    rest 90 s;
                    do TricepPushdown sets 3 reps 12 load 25.0 kg;
                }
            }
            wednesday {
                session "Back & Biceps" {
                    do LatPulldown sets 4 reps 10 load 52.5 kg;
                    rest 90 s;
                    do SeatedRow sets 3 reps 10 load 47.5 kg;
                    rest 90 s;
                    do BicepCurl sets 3 reps 12 load 12.0 kg;
                }
            }
            friday {
                session "Legs & Shoulders" {
                    do Squat sets 4 reps 8 load squat_weight kg rpe 8;
                    rest 2 min;
                    do LegPress sets 3 reps 12 load 130.0 kg;
                    rest 90 s;
                    do ShoulderPress sets 3 reps 10 load 16.0 kg;
                    circuit rounds 3 {
                        do Crunch sets 1 reps 20;
                        do LegRaise sets 1 reps 12;
                        rest 1 min;
                    }
                }
            }
        }
    }
}

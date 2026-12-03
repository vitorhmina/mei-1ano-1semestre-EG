program LegDay {
    const normal_weight : float = 100.0;

    exercise Squat        { category: "legs", equipment: "barbell" }
    exercise WalkingLunge { category: "legs", equipment: "dumbbells" }
    exercise CalfRaise    { category: "legs", equipment: "machine" }

    routine Saturdays {
        week 1 {
            saturday {
                session "Leg Day" {
                    var squat_weight : float = normal_weight;
                    var tired : bool = fatigue > 7;           // how you feel before you start
                    if (tired) {                              // rough week: go lighter
                        squat_weight = normal_weight * 0.8;
                    }
                    repeat 3 times {
                        do Squat sets 1 reps 8 load squat_weight kg rpe 8;
                        if (last_rpe > 9.0) {                 // too heavy: drop a bit
                            squat_weight = squat_weight - 5.0;
                        } else {
                            squat_weight = squat_weight + 2.5;
                        }
                        rest 2 min;
                    }
                    if (not tired) {
                        circuit rounds 2 {
                            do WalkingLunge sets 1 reps 10 load 10.0 kg;
                            repeat 2 times {
                                do CalfRaise sets 1 reps 15 load 40.0 kg;
                                rest 30 s;
                            }
                        }
                    }
                }
            }
        }
    }
}

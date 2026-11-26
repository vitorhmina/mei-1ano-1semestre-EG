program LegDay {
    const usual : float = 100.0;
    var tired : bool = false;

    exercise Squat        { category: "legs", equipment: "barbell" }
    exercise WalkingLunge { category: "legs", equipment: "dumbbells" }
    exercise CalfRaise    { category: "legs", equipment: "machine" }

    routine Saturdays {
        week 1 {
            saturday {
                session "Leg Day" {
                    var weight : float = usual;
                    if (fatigue > 7 and last_rpe >= 9.0) {    // rough week: go lighter
                        tired = true;
                        weight = usual * 0.8;
                    }
                    repeat 3 times {
                        do Squat sets 1 reps 8 load weight kg rpe 8;
                        if (last_rpe > 9.0) {                 // too heavy: drop a bit
                            weight = weight - 5.0;
                        } else {
                            weight = weight + 2.5;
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

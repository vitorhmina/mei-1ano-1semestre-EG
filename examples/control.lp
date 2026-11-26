program Adaptive {
    const top_set : float = 120.0;
    var deload : bool = false;

    exercise Deadlift { category: "lower", equipment: "barbell" }
    exercise Lunge    { category: "lower", equipment: "dumbbell" }
    exercise Plank    { category: "core" }

    routine Block {
        week 1 {
            tuesday {
                session "Pull" {
                    var load_now : float = top_set;
                    if (fatigue > 7 and last_rpe >= 9.0) {        // if sem else
                        deload = true;
                        load_now = top_set * 0.8;
                    }
                    repeat 3 times {                              // if dentro de ciclo
                        do Deadlift sets 1 reps 3 load load_now kg rpe 8;
                        if (last_rpe > 9.0) {
                            load_now = load_now - 5.0;
                        } else {
                            load_now = load_now + 2.5;
                        }
                        rest 3 min;
                    }
                    if (not deload) {                             // ciclos aninhados
                        circuit rounds 2 {
                            do Lunge sets 1 reps 10 load 20.0 kg;
                            repeat 2 times {
                                do Plank sets 1 reps 1;
                                rest 30 s;
                            }
                        }
                    }
                }
            }
        }
    }
}

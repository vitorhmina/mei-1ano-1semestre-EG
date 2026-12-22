// A valid program with three things a coach would want to hear about:
// a weight that is changed but never used, a constant nobody reads,
// and a week with far more volume than the week before.
program Warnings {
    var bench : float = 60.0;
    const warmup : int = 2;                    // never used
    exercise BenchPress { category: "chest" }
    routine Block {
        week 1 {
            monday {
                session "Push" {
                    do BenchPress sets 3 reps 8 load bench kg;
                    bench = 62.5;              // replaced before anyone reads it
                    bench = 65.0;
                }
            }
        }
        week 2 {
            monday {
                session "Push" {
                    // 3x8x60 = 1440 kg -> 5x8x65 = 2600 kg: +81%
                    do BenchPress sets 5 reps 8 load bench kg;
                }
            }
        }
    }
}

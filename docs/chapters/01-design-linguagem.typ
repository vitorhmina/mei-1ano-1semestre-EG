#import "util.typ": listing, snippet

= Conceção da Linguagem <cap:design>

== Domínio e propósito <sec:1-1>

A *LiftPlan* é uma linguagem específica de domínio (_Domain-Specific Language_, DSL) para definir *programas de treino de força*. Um programa descreve o que um atleta deve fazer ao longo de várias semanas, organizado em rotinas, semanas, dias e sessões. Indica os exercícios, as séries, as repetições, a carga, o esforço sentido pelo atleta (RPE) e os descansos.

Estes planos são hoje escritos em folhas de cálculo ou texto livre, que não detetam erros (um exercício nunca definido, um RPE fora da escala, uma semana em falta) nem calculam o volume de treino. A LiftPlan resolve isto: estrutura o plano, permite usar constantes e variáveis, adapta o treino com `last_rpe` e `fatigue`, verifica o plano antes de ser usado e calcula o seu volume.

O âmbito é só o treino de força, medido em séries, repetições e carga. Ficam de fora outros desportos e treinos medidos por tempo ou distância.

Destina-se a treinadores e atletas com conhecimentos básicos de programação, e a ferramentas que usam o plano (Parte II do projeto: representação, visualização e transformação dos programas).

== Conceitos e abstrações <sec:1-2>

A @tab:conceitos mostra os conceitos do domínio e a construção da linguagem que os representa.

#figure(
  table(
    columns: (2.6cm, 6.2cm, 1fr),
    align: left,
    table.header([Conceito], [Construção], [Descrição]),
    [Programa], [`program ID { ... }`], [Unidade de topo. Contém constantes, variáveis, exercícios e rotinas.],
    [Exercício], [`exercise ID { k: "v", ... }`], [Entrada de catálogo com texto descritivo (categoria, equipamento, ...). Tem pelo menos um atributo.],
    [Rotina, semana, dia, sessão], [`routine`, `week N`, `monday { ... }`, `session "nome"`], [Estrutura do plano, como um calendário. As semanas são numeradas 1, 2, 3, ... Cada dia aparece no máximo uma vez por semana e tem uma ou mais sessões, com nomes diferentes.],
    [Prescrição], [`do E sets S reps R load L kg rpe P;`], [Executa o exercício `E`. Carga e RPE são opcionais; sem carga, assume-se o peso corporal. A carga pode ter unidade, `kg` ou `lb` (por omissão, `kg`).],
    [Descanso], [`rest T s;`], [Pausa com duração numérica, em `s` ou `min` (por omissão, `s`).],
    [Estado], [`var`, `const`, atribuição], [Valores com nome. As variáveis podem mudar; as constantes têm valor conhecido antes de executar.],
    [Condição], [`if (c) { ... } else { ... }`], [Escolha entre dois caminhos, em geral com `last_rpe` ou `fatigue`.],
    [Repetição], [`repeat N times { ... }`], [Repete um bloco `N` vezes.],
    [Circuito], [`circuit rounds N { ... }`], [Repete um bloco de exercícios em `N` rondas. Corre como `repeat`, mas a ficha de treino escreve-o como um circuito (@sec:8-1).],
    [Predefinidos], [`last_rpe`, `fatigue`], [Valores só de leitura: `last_rpe` (`float`) e `fatigue` (`int`).],
  ),
  caption: [Conceitos do domínio e construções da LiftPlan.],
) <tab:conceitos>

A linguagem tem quatro tipos (`int`, `float`, `bool` e `string`). Um `int` pode ser usado onde se espera um `float`, mas não o contrário.

== Exemplos de programas válidos <sec:1-3>

O primeiro exemplo é o plano de ginásio de uma pessoa comum: três treinos por semana (peito e tríceps à segunda, costas e bíceps à quarta, pernas e ombros à sexta), durante duas semanas. As cargas de trabalho do supino e do agachamento são variáveis globais, e uma regra simples faz a progressão: se a série soube a pouco (`last_rpe <= 7.0`), a carga sobe para o treino seguinte. As outras cargas da semana 2 são aumentadas à mão (20 → 22 kg, 50 → 52,5 kg, ...), e os abdominais no fim do treino de pernas são um `circuit`.

#listing([Programa `MyGymPlan` (ficheiro `examples/gym_split.lp`).], size: 7.5pt, lbl: "lst:gym")[
```text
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
```
]

O volume de uma prescrição é `sets * reps * load` (sem `load`, vale 1). Diz-se "garantido" porque só conta o que se sabe antes de executar. As séries de supino e de agachamento usam as variáveis `bench_weight` e `squat_weight`, que podem mudar com o `if`, por isso não entram na conta; as outras cargas são literais. Cada sessão pertence a um dia da semana, o que permite exportar o plano para um calendário (@sec:8-1). Os volumes garantidos são:

#figure(
  table(
    columns: (auto, auto, 1fr, auto),
    align: (left, left, left, right),
    table.header([Semana], [Sessão], [Cálculo], [Volume]),
    [1], [Chest & Triceps (segunda)], [`3*10*20.0 + 3*12*25.0`], [`1500.0`],
    [1], [Back & Biceps (quarta)], [`4*10*50.0 + 3*10*45.0 + 3*12*12.0`], [`3782.0`],
    [1], [Legs & Shoulders (sexta)], [`3*12*120.0 + 3*10*16.0 + 3*(1*20 + 1*12)`], [`4896.0`],
    [2], [Chest & Triceps (segunda)], [`3*10*22.0 + 3*12*25.0`], [`1560.0`],
    [2], [Back & Biceps (quarta)], [`4*10*52.5 + 3*10*47.5 + 3*12*12.0`], [`3957.0`],
    [2], [Legs & Shoulders (sexta)], [`3*12*130.0 + 3*10*16.0 + 3*(1*20 + 1*12)`], [`5256.0`],
    [], [], [*Total do programa*], [`20951.0`],
  ),
  caption: [Volume garantido do programa `MyGymPlan`.],
) <tab:vol-exemplo>

O segundo exemplo é um treino em casa para quem só tem tempo antes e depois do trabalho: duas sessões no mesmo dia, exercícios de peso corporal (sem `load`) e um `repeat` com flexões e agachamentos.

#listing([Programa `HomeWorkout` (ficheiro `examples/home_workout.lp`).], size: 7.5pt, lbl: "lst:home")[
```text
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
```
]

Os volumes garantidos são `3*(1*15 + 1*20) = 105` antes do trabalho e `3*6 + 3*12*14.0 = 522.0` depois.

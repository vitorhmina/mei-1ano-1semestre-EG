# mei-1ano-1semestre-EG

# LiftPlan

**Uma linguagem específica de domínio para programas de treino**

Grupo 06

Vicente Silva, PG64042
Vítor Mina, PG64044

**Engenharia Gramatical**
Mestrado de Engenharia Informática
Universidade do Minho, Escola de Engenharia
4 de novembro de 2026

---

## Início rápido

Requer Python 3.8+.

```bash
pip install lark pytest
python -m liftplan check examples/gym_split.lp
```

```text
OK - no semantic errors
  week 1, monday, session 'Chest & Triceps': guaranteed volume 1500.0
  week 1, wednesday, session 'Back & Biceps': guaranteed volume 3782.0
  week 1, friday, session 'Legs & Shoulders': guaranteed volume 4896.0
  week 2, monday, session 'Chest & Triceps': guaranteed volume 1560.0
  week 2, wednesday, session 'Back & Biceps': guaranteed volume 3957.0
  week 2, friday, session 'Legs & Shoulders': guaranteed volume 5256.0
  program total: 20951.0
```

Um programa com erros termina com código 1 e lista os erros por linha:

```bash
python -m liftplan check examples/semantic_errors.lp
```

```text
line 4: 'zero' already declared in this scope
line 5: cannot initialise int 'goal' with string
line 7: unknown attribute 'equpment' (did you mean 'equipment'?)
...
```

Grafo de fluxo de controlo (CFG) em DOT, com as métricas de cada sessão:

```bash
python -m liftplan graph examples/leg_day.lp -o out/leg_day.dot
```

```text
session                                       N    E  dec    M
Saturdays / week 1 / saturday / "Leg Day"    16   21    6    7
whole program                                19   24    6    7
```

Com o [Graphviz](https://graphviz.org/) instalado, `-o out/leg_day.svg` (ou `.png`, `.pdf`) desenha logo o grafo. Sem `-o`, o DOT vai para o ecrã.

Grafo de fluxo de dados, que mostra de onde vem cada valor (Secção 6.4):

```bash
python -m liftplan data-flow examples/leg_day.lp -o out/leg_day_dfg.png
```

Análises estáticas: cada uma pode correr sozinha, ou as duas juntas com `analyze`:

```bash
python -m liftplan volume examples/gym_split.lp       # intervalo de volume (Secção 7.1)
python -m liftplan dead-code examples/dead_code.lp    # código morto (Secção 7.2)
python -m liftplan analyze examples/gym_split.lp      # as duas
```

Saída de `analyze`: o intervalo de volume [mín, máx] de cada sessão, semana e do programa, sobre todos os caminhos de execução, seguido do código morto, se houver:

```text
Volume range [min, max] in kg, over every execution path
(assuming last_rpe in [1.0, 10.0], fatigue in [0, 10])

                                                   min         max
Gym / week 1 / monday / "Chest & Triceps"       3420.0      3420.0
Gym / week 1 / wednesday / "Back & Biceps"      3782.0      3782.0
Gym / week 1 / friday / "Legs & Shoulders"      7136.0      7136.0
Gym / week 2 / monday / "Chest & Triceps"       3480.0      3560.0
Gym / week 2 / wednesday / "Back & Biceps"      3957.0      3957.0
Gym / week 2 / friday / "Legs & Shoulders"      7496.0      7656.0

Gym / week 1 (total)                           14338.0     14338.0
Gym / week 2 (total)                           14933.0     15173.0

whole program                                  29271.0     29511.0

No dead code
```

Exportação para calendário (`.ics`), para importar no Google Calendar, Outlook ou Apple Calendar (Secção 8.1):

```bash
python -m liftplan export examples/gym_split.lp -o out/gym_split.ics --start 2026-12-07
python -m liftplan export examples/gym_split.lp -o out/gym_split.ics --time 18:30 --duration 75
python -m liftplan from-ics out/gym_split.ics          # reconstrói o programa a partir do calendário
```

No Google Calendar: *Definições → Importar e exportar → Importar*, e escolher o ficheiro `.ics`.

O programa reescrito a partir da árvore de sintaxe abstrata (AST), com a disposição normal (os comentários perdem-se):

```bash
python -m liftplan format examples/leg_day.lp
```

A própria AST pode ser desenhada (com o Graphviz), toda ou só uma sessão:

```bash
python -m liftplan ast examples/leg_day.lp --session "Leg Day" -o out/leg_day_ast.png
```

Extensão para o VS Code, com realce de sintaxe, erros e avisos enquanto se escreve, a estrutura do programa e o volume de cada sessão (Secção 9.1). Requer Node.js:

```bash
cd liftplan/editor/vscode-extension
npm install
npm run compile
```

Depois, abrir essa pasta no VS Code e carregar em **F5**: abre-se uma segunda janela com a pasta `examples/`, onde os ficheiros `.lp` já têm o suporte da extensão.

Testes: `python -m pytest`

### Exemplos

Cada exemplo mostra uma parte da LiftPlan. Estão todos em `examples/`, e os comandos correm-se na raiz do repositório.

| Exemplo | O que mostra | Ferramentas a experimentar |
|---|---|---|
| `syntax_error.lp` | Inválido: falta um `;` | `check` |
| `semantic_errors.lp` | Inválido: todos os erros semânticos, um por linha comentada | `check` |
| `dead_code.lp` | Válido, mas com partes que nunca correm | `check`, `dead-code` |
| `home_workout.lp` | O mais simples: sem variáveis nem decisões | `check`, `volume`, `ast` |
| `gym_split.lp` | Plano real de duas semanas, com cargas que sobem | `volume`, `export` |
| `leg_day.lp` | Uma sessão com muitas decisões e ciclos | `graph`, `data-flow`, `volume` |
| `all_features.lp` | Todos os tipos e instruções, e duas rotinas | `analyze`, `export`, `format` |
| `editor_demo.lp` | Demo da extensão, com alterações para experimentar | VS Code |

**Programas inválidos**

```bash
python -m liftplan check examples/syntax_error.lp       # erro de sintaxe na linha 9
python -m liftplan check examples/semantic_errors.lp    # 29 erros semânticos
```

As outras ferramentas recusam estes programas e mostram os mesmos erros. As exceções são `ast` e `format`, que só precisam de sintaxe correta.

**Análises estáticas**

```bash
python -m liftplan check examples/dead_code.lp          # sem erros...
python -m liftplan dead-code examples/dead_code.lp      # ...mas com 3 avisos
python -m liftplan volume examples/home_workout.lp      # sem decisões: mínimo igual ao máximo (627 kg)
python -m liftplan volume examples/leg_day.lp           # com decisões: de 1800 a 5060 kg
```

**Representações intermédias**

As imagens precisam do Graphviz.

```bash
python -m liftplan ast examples/leg_day.lp --session "Leg Day" -o out/ast.png
python -m liftplan graph examples/leg_day.lp -o out/cfg.png
python -m liftplan data-flow examples/leg_day.lp -o out/dfg.png
```

**Transformação**

```bash
python -m liftplan export examples/gym_split.lp -o out/gym.ics    # para importar no calendário
python -m liftplan from-ics out/gym.ics -o out/gym.lp             # e de volta a programa
python -m liftplan check out/gym.lp                               # com o mesmo volume: 20951 kg
```

### Estrutura do repositório

```text
liftplan/                   pacote Python
  grammar.lark              gramática (Lark, LALR)
  attribute_grammar.lark    especificação completa da gramática de atributos
  parser.py                 analisador sintático gerado pelo Lark a partir da gramática
  ast.py                    árvore de sintaxe abstrata (AST): construída da árvore do Lark e escrita de volta como código
  ast_graph.py              desenho da AST (DOT)
  checker.py                análise semântica (gramática de atributos) e volume garantido
  cli.py                    linha de comandos (`python -m liftplan`)
  editor/                   integração com o VS Code
    __init__.py             o que a extensão pede: erros, avisos, estrutura e volumes em JSON
    vscode-extension/       a extensão (TypeScript e gramática TextMate)
  intermediate_representations/   grafos construídos a partir da AST
    control_flow.py         grafo de fluxo de controlo (CFG): ordem de execução, métricas e DOT
    data_flow.py            grafo de fluxo de dados (DFG): de onde vem cada valor
  analysis/                 análises estáticas
    graph_walk.py           análise de fluxo de dados sobre o CFG, usada pelas duas análises
    volume_range.py         intervalo de volume (interpretação abstrata)
    dead_code.py            código morto: ramos e ciclos que nunca correm
  calendar_export/          transformação: exportação para calendário
    ics.py                  ficheiro iCalendar (.ics) e reconstrução do programa
    training_sheet.py       ficha de treino: o texto de cada sessão, escrito como indicações
examples/                   programas LiftPlan (.lp) de exemplo, válidos e com erros
tests/                      testes (pytest)
docs/
  images/                   figuras deste README
  EG-Fase-2.pdf             relatório final
  main.typ                  código Typst do relatório (com template.typ, chapters/, figures/ e assets/)
TODO.md                     o que falta fazer na Parte II
```

---

## Conteúdo

1. Conceção da Linguagem
   - 1.1 Domínio e propósito
   - 1.2 Conceitos e abstrações
   - 1.3 Exemplos de programas válidos
2. Especificação Lexical e Sintática
   - 2.1 Estrutura lexical
   - 2.2 Gramática
   - 2.3 Decisões de desenho
3. Especificação Semântica
   - 3.1 Propriedades semânticas
   - 3.2 Gramática de atributos
   - 3.3 Ordem de cálculo
   - 3.4 Volume garantido
   - 3.5 Implementação
4. Qualidade da Linguagem e da Gramática
   - 4.1 Qualidade da linguagem
   - 4.2 Qualidade da gramática
   - 4.3 Limitações
5. Alterações à Linguagem (Parte II)
   - 5.1 Unidades
   - 5.2 Atributos dos exercícios
6. Representações Intermédias
   - 6.1 Arquitetura
   - 6.2 Árvore de sintaxe abstrata (AST)
   - 6.3 Grafo de fluxo de controlo (CFG)
   - 6.4 Grafo de fluxo de dados (DFG)
   - 6.5 Escolha das representações
7. Análise Estática
   - 7.1 Intervalo de volume
   - 7.2 Código morto
8. Transformação
   - 8.1 Exportação para calendário (iCalendar)
9. Integração com Ferramentas
   - 9.1 Extensão para o VS Code

---

# 1 Conceção da Linguagem

## 1.1 Domínio e propósito

A **LiftPlan** é uma linguagem específica de domínio (*Domain-Specific Language*, DSL) para definir **programas de treino de força**. Um programa descreve o que um atleta deve fazer ao longo de várias semanas, organizado em rotinas, semanas, dias e sessões. Indica os exercícios, as séries, as repetições, a carga, a intensidade percebida (RPE) e os descansos.

Estes planos são hoje escritos em folhas de cálculo ou texto livre, que não detetam erros (um exercício nunca definido, um RPE fora da escala, uma semana em falta) nem calculam o volume de treino. A LiftPlan resolve isto: estrutura o plano, permite usar constantes e variáveis, adapta o treino com `last_rpe` e `fatigue`, verifica o plano antes de ser usado e calcula o seu volume.

O âmbito é só o treino de força, medido em séries, repetições e carga. Ficam de fora outros desportos e treinos medidos por tempo ou distância.

Destina-se a treinadores e atletas com conhecimentos básicos de programação, e a ferramentas que usam o plano (Parte II do projeto: representação, visualização e transformação dos programas).

## 1.2 Conceitos e abstrações

A Tabela 1 mostra os conceitos do domínio e a construção da linguagem que os representa.

| Conceito | Construção | Descrição |
|---|---|---|
| Programa | `program ID { ... }` | Unidade de topo. Contém constantes, variáveis, exercícios e rotinas. |
| Exercício | `exercise ID { k: "v", ... }` | Entrada de catálogo com texto descritivo (categoria, equipamento, ...). Tem pelo menos um atributo. |
| Rotina, semana, dia, sessão | `routine`, `week N`, `monday { ... }`, `session "nome"` | Estrutura do plano, como um calendário. As semanas são numeradas 1, 2, 3, ... Cada dia aparece no máximo uma vez por semana e tem uma ou mais sessões, com nomes diferentes. |
| Prescrição | `do E sets S reps R load L kg rpe P;` | Executa o exercício `E`. Carga e RPE são opcionais; sem carga, assume-se o peso corporal. A carga pode ter unidade, `kg` ou `lb` (por omissão, `kg`). |
| Descanso | `rest T s;` | Pausa com duração numérica, em `s` ou `min` (por omissão, `s`). |
| Estado | `var`, `const`, atribuição | Valores com nome. As variáveis podem mudar; as constantes têm valor conhecido antes de executar. |
| Condição | `if (c) { ... } else { ... }` | Escolha entre dois caminhos, em geral com `last_rpe` ou `fatigue`. |
| Repetição | `repeat N times { ... }` | Repete um bloco `N` vezes. |
| Circuito | `circuit rounds N { ... }` | Repete um bloco de exercícios em `N` rondas. Funciona como `repeat`, mas indica a intenção (útil na Parte II). |
| Predefinidos | `last_rpe`, `fatigue` | Valores só de leitura: `last_rpe` (`float`) e `fatigue` (`int`). |

*Tabela 1: Conceitos do domínio e construções da LiftPlan.*

A linguagem tem quatro tipos (`int`, `float`, `bool` e `string`). Um `int` pode ser usado onde se espera um `float`, mas não o contrário.

## 1.3 Exemplos de programas válidos

O primeiro exemplo é o plano de ginásio de uma pessoa comum: três treinos por semana (peito e tríceps à segunda, costas e bíceps à quarta, pernas e ombros à sexta), durante duas semanas. As cargas de trabalho do supino e do agachamento são variáveis globais, e uma regra simples faz a progressão: se a série soube a pouco (`last_rpe <= 7.0`), a carga sobe para o treino seguinte. As outras cargas da semana 2 sobem à mão (20 → 22 kg, 50 → 52.5 kg, ...), e os abdominais no fim do treino de pernas são um `circuit`.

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

*Listagem 1: Programa `MyGymPlan` (ficheiro `examples/gym_split.lp`).*

O volume de uma prescrição é `sets * reps * load` (sem `load`, vale 1). Diz-se "garantido" porque só conta o que se sabe antes de executar. As séries de supino e de agachamento usam as variáveis `bench_weight` e `squat_weight`, que podem mudar com o `if`, por isso não entram na conta; as outras cargas são literais. Cada sessão pertence a um dia da semana, o que permite exportar o plano para um calendário (Secção 8.1). Os volumes garantidos são:

| Semana | Sessão | Cálculo | Volume |
|---|---|---|---:|
| 1 | Chest & Triceps (segunda) | `3*10*20.0 + 3*12*25.0` | `1500.0` |
| 1 | Back & Biceps (quarta) | `4*10*50.0 + 3*10*45.0 + 3*12*12.0` | `3782.0` |
| 1 | Legs & Shoulders (sexta) | `3*12*120.0 + 3*10*16.0 + 3*(1*20 + 1*12)` | `4896.0` |
| 2 | Chest & Triceps (segunda) | `3*10*22.0 + 3*12*25.0` | `1560.0` |
| 2 | Back & Biceps (quarta) | `4*10*52.5 + 3*10*47.5 + 3*12*12.0` | `3957.0` |
| 2 | Legs & Shoulders (sexta) | `3*12*130.0 + 3*10*16.0 + 3*(1*20 + 1*12)` | `5256.0` |
| | | **Total do programa** | `20951.0` |

*Tabela 2: Volume garantido do programa `MyGymPlan`.*

O segundo exemplo é um treino em casa para quem só tem tempo antes e depois do trabalho: duas sessões no mesmo dia, exercícios de peso corporal (sem `load`) e um `repeat` com flexões e agachamentos.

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

*Listagem 2: Programa `HomeWorkout` (ficheiro `examples/home_workout.lp`).*

Os volumes garantidos são `3*(1*15 + 1*20) = 105` antes do trabalho e `3*6 + 3*12*14.0 = 522.0` depois.

---

# 2 Especificação Lexical e Sintática

Este capítulo define as palavras e símbolos da LiftPlan (estrutura lexical) e as regras que dizem como se combinam num programa (gramática). A gramática está escrita em Lark e é analisada com LALR(1): o analisador lê o programa da esquerda para a direita, decide com uma só palavra de avanço e nunca volta atrás.

## 2.1 Estrutura lexical

A Tabela 3 mostra os tipos de elementos que a linguagem reconhece.

| Token | Padrão |
|---|---|
| Palavra-chave | `program var const int float bool string exercise routine week session do sets reps load rpe rest if else repeat times circuit rounds and or not true false` |
| `ID` | `[A-Za-z_][A-Za-z0-9_]*` |
| `DAY` | `monday tuesday wednesday thursday friday saturday sunday` |
| `UNIT` | `kg lb s min` (só depois do valor de `load` ou `rest`) |
| `INT` | `[0-9]+` |
| `FLOAT` | `[0-9]+\.[0-9]+` |
| `STRING` | `"[^"\n]*"` |
| Operadores | `== != <= >= < > + - * / =` |
| Pontuação | `{ } ( ) ; : ,` |
| Comentários e espaços | `//` até ao fim da linha, espaços e quebras de linha (ignorados) |

*Tabela 3: Elementos lexicais da LiftPlan.*

Decisões principais:

- As 28 palavras-chave são reservadas. `last_rpe` e `fatigue` não são: são nomes predefinidos.
- `80.0` é lido como um só número decimal. Não existem `.5` nem `5.`, e os números negativos usam o operador `-`.
- Os dias (`monday`, ...) só contam como dias no início de um bloco de dia. Noutros sítios são nomes normais.
- Escreve-se `sets 4 reps 8` em vez de `4 x 8`, porque `x` podia confundir-se com um nome.

## 2.2 Gramática

A Listagem 3 define a estrutura do programa e das instruções, e a Listagem 4 as expressões. Em Lark, `?regra` não cria um nó quando tem um só filho, e `-> nome` dá um nome a uma alternativa.

```text
start: "program" ID "{" decl* "}"

?decl: var_decl | const_decl | exercise_decl | routine_decl

var_decl: "var" ID ":" type "=" expr ";"
const_decl: "const" ID ":" type "=" expr ";"
?type: T_INT | T_FLOAT | T_BOOL | T_STRING

exercise_decl: "exercise" ID "{" attr ("," attr)* "}"
attr: ID ":" expr

routine_decl: "routine" ID "{" week+ "}"
week: "week" INT "{" day+ "}"
day: DAY "{" session+ "}"
session: "session" STRING block

block: "{" stmt* "}"

?stmt: var_decl | const_decl | assign | perform | rest
     | if_stmt | repeat | circuit

assign: ID "=" expr ";"
perform: "do" ID "sets" expr "reps" expr load? rpe? ";"
load: "load" expr UNIT?
rpe: "rpe" expr
rest: "rest" expr UNIT? ";"
if_stmt: "if" "(" expr ")" block ("else" block)?
repeat: "repeat" expr "times" block
circuit: "circuit" "rounds" expr block
```

*Listagem 3: Estrutura do programa e instruções.*

```text
?expr: or_e
?or_e: and_e | or_e "or" and_e -> or_
?and_e: not_e | and_e "and" not_e -> and_
?not_e: rel_e | "not" not_e -> not_
?rel_e: add_e | add_e (EQ | NE | LE | GE | LT | GT) add_e -> rel
?add_e: mul_e
      | add_e PLUS mul_e  -> plus
      | add_e MINUS mul_e -> minus
?mul_e: unary_e
      | mul_e STAR unary_e  -> times
      | mul_e SLASH unary_e -> divide
?unary_e: atom | MINUS unary_e -> neg
?atom: INT     -> int_lit
     | FLOAT   -> float_lit
     | STRING  -> str_lit
     | "true"  -> true
     | "false" -> false
     | ID      -> var
     | "(" expr ")"
```

*Listagem 4: Expressões, com a precedência definida por camadas.*

Os terminais com nome (`EQ`, `PLUS`, `T_INT`, ...) são definidos pelo seu símbolo, por exemplo `EQ: "=="`. As unidades são um só terminal, `UNIT: "kg" | "lb" | "s" | "min"`.

## 2.3 Decisões de desenho

A ordem das operações (Tabela 4) está definida na própria gramática, por camadas: quanto mais abaixo, mais cedo a operação é calculada. Assim, `1 + 2 * 3` dá `1 + (2 * 3)`. As comparações não podem ser encadeadas: `a < b < c` é um erro.

| Nível | Operadores | Agrupamento | Regra |
|---|---|---|---|
| 1 | `or` | Da esquerda | `or_e` |
| 2 | `and` | Da esquerda | `and_e` |
| 3 | `not` | Prefixo | `not_e` |
| 4 | `== != <= >= < >` | Sem encadeamento | `rel_e` |
| 5 | `+ -` | Da esquerda | `add_e` |
| 6 | `* /` | Da esquerda | `mul_e` |
| 7 | `-` (unário) | Prefixo | `unary_e` |

*Tabela 4: Ordem das operações, da menos prioritária para a mais prioritária.*

Outras decisões:

- **Chavetas obrigatórias.** Cada `else` pertence sempre ao `if` anterior, sem dúvidas.
- **Estrutura mínima.** Uma rotina tem pelo menos uma semana, uma semana pelo menos um dia, um dia pelo menos uma sessão e um exercício pelo menos um atributo.
- **O dia é um nível próprio** (`monday { ... }`). Espelha um calendário e permite várias sessões no mesmo dia.
- **A gramática só define a forma.** Declarações, tipos, ordem das semanas, dias e sessões repetidos e a escala do RPE são verificados à parte (Capítulo 3).

---

# 3 Especificação Semântica

A gramática do Capítulo 2 só verifica a **forma** de um programa. Não sabe, por exemplo, se um exercício foi declarado ou se um número é válido. Este capítulo lista essas verificações e define-as com uma gramática de atributos.

## 3.1 Propriedades semânticas

| Grupo | Propriedade |
|---|---|
| Nomes | Um nome tem de ser declarado antes de ser usado. |
| | Um nome não pode ser declarado duas vezes no mesmo bloco. Num bloco interior pode repetir-se um nome de fora. |
| | Só variáveis podem receber um novo valor. `do` só aceita exercícios, e um exercício não é um valor. |
| Tipos | O valor inicial ou atribuído tem o tipo da variável (um `int` serve onde se espera um `float`). |
| | `sets` e `reps` são inteiros; `load`, `rpe` e `rest` são números. |
| | A condição de um `if` é `bool`; o número de repetições de `repeat` e `circuit` é inteiro. |
| | Contas só com números, `and`/`or`/`not` só com `bool`, atributos de exercício são texto. |
| | `<`, `<=`, `>`, `>=` exigem números; `==` e `!=` aceitam também dois valores do mesmo tipo. |
| Unidades | A carga só aceita unidades de massa (`kg`, `lb`) e o descanso só unidades de tempo (`s`, `min`). |
| Valores | Não se divide por uma constante igual a zero. Um `rpe` conhecido está entre 1 e 10. |
| Estrutura | As semanas são numeradas 1, 2, 3, ... por ordem. |
| | Cada dia aparece no máximo uma vez por semana; os nomes das sessões de um dia são diferentes. |
| Exercícios | Um exercício só aceita as chaves `category`, `muscle` e `equipment`, cada uma no máximo uma vez; `category` e `muscle` só aceitam valores de uma lista (Secção 5.2). |
| Métrica | Volume garantido de cada sessão e do programa (Secção 3.4). |

*Tabela 5: Propriedades semânticas que a sintaxe não decide.*

## 3.2 Gramática de atributos

Uma gramática de atributos acrescenta informação aos nós da árvore. **Herdados** descem do pai para os filhos (por exemplo, os nomes já declarados); **sintetizados** sobem dos filhos para o pai (por exemplo, o tipo de uma expressão).

Atributos usados:

- `env`: lista dos nomes declarados e respetivos tipos. Cada bloco `{ ... }` cria uma lista nova. `env_in` é o ambiente à entrada e `env_out` à saída.
- `type`: tipo de uma expressão. O tipo `error` marca expressões com erro e é aceite em qualquer lugar, para não repetir erros.
- `cv`: valor de uma expressão, se já for conhecido antes de executar. Só as constantes o têm.
- `valid`: a parte do programa está correta.
- `vol`: volume de treino (Secção 3.4).

| Símbolos | Herdados | Sintetizados |
|---|---|---|
| `start` | | `valid`, `vol` |
| `decls`, `decl`, `var_decl`, `const_decl`, `exercise_decl`, `stmts`, `stmt` | `env_in` | `env_out`, `valid`, `vol` |
| `routine_decl` | `env_in` | `valid`, `vol` |
| `weeks` | `env_in` | `count`, `valid`, `vol` |
| `week` | `env_in`, `expected` | `valid`, `vol` |
| `days` | `env_in` | `names`, `valid`, `vol` |
| `day` | `env_in`, `seen` | `name`, `valid`, `vol` |
| `sessions` | `env_in` | `names`, `valid`, `vol` |
| `session` | `env_in`, `seen` | `name`, `valid`, `vol` |
| `block`, `assign`, `perform`, `rest`, `if_stmt`, `repeat`, `circuit` | `env_in` | `valid`, `vol` |
| `loadopt`, `rpeopt` | `env_in` | `cv`, `valid` |
| `expr`, ..., `atom` | `env_in` | `type`, `cv`, `valid` |

*Tabela 6: Atributos de cada símbolo.*

`count`, `expected`, `names` e `seen` servem para contar semanas e detetar dias e sessões repetidos.

As regras usam funções auxiliares com nomes descritivos: `declared` e `declared_here` (o nome existe?), `type_of`, `kind_of` e `cv_of` (tipo, papel e valor de um nome), `compat`, `numeric`, `integer`, `boolean` e `comparable` (verificam tipos), `arith` (tipo de uma conta) e `fold` (calcula uma conta se os operandos são conhecidos).

Cada regra tem as equações em `ER { ... }`. Quando um símbolo aparece várias vezes, `[1]` é o da esquerda e `[2]`, `[3]`, ... os da direita. As regras que só copiam atributos foram omitidas. A especificação completa de `valid` está em `liftplan/attribute_grammar.lark`.

```text
start : "program" ID "{" decls "}"
ER { decls.env_in = push(BUILTINS);       // começa com last_rpe e fatigue
     start.valid  = decls.valid; }

decls : decls decl
ER {
    decls[2].env_in  = decls[1].env_in;
    decl.env_in      = decls[2].env_out;  // cada declaração vê as anteriores
    decls[1].env_out = decl.env_out;
    decls[1].valid   = decls[2].valid and decl.valid;
}
| ER { decls.env_out = decls.env_in;  decls.valid = True; }

const_decl : "const" ID ":" type "=" expr ";"
ER {
    expr.env_in = const_decl.env_in;
    const_decl.valid = expr.valid
                       and not declared_here(const_decl.env_in, str(ID))  // nome novo
                       and compat(type.t, expr.type);                     // tipo certo
    const_decl.env_out = insert(const_decl.env_in, str(ID),
        (type.t, "const", expr.cv if compat(type.t, expr.type) else None));
}

block : "{" stmts "}"
ER { stmts.env_in = push(block.env_in);   // cada bloco tem os seus nomes
     block.valid  = stmts.valid; }

assign : ID "=" expr ";"
ER {
    expr.env_in  = assign.env_in;
    assign.valid = expr.valid
                   and declared(assign.env_in, str(ID))             // existe
                   and kind_of(assign.env_in, str(ID)) == "var"     // é variável
                   and compat(type_of(assign.env_in, str(ID)), expr.type);
}

perform : "do" ID "sets" expr "reps" expr loadopt rpeopt ";"
ER {
    perform.valid = (kind_of(perform.env_in, str(ID)) == "exercise")  // é exercício
                    and expr[1].valid and expr[2].valid
                    and integer(expr[1].type) and integer(expr[2].type)
                    and loadopt.valid and rpeopt.valid;
}

rpeopt : "rpe" expr
ER { rpeopt.cv = expr.cv;
     rpeopt.valid = expr.valid and numeric(expr.type)
                    and (expr.cv is None or (1 <= expr.cv and expr.cv <= 10)); }
| ER { rpeopt.cv = None;  rpeopt.valid = True; }
```

*Listagem 5: Atributos: declarações e instruções (excerto).*

```text
weeks : weeks week
ER {
    week.expected  = weeks[2].count + 1;   // a semana seguinte à última
    weeks[1].count = weeks[2].count + 1;
    weeks[1].valid = weeks[2].valid and week.valid;
}
| week ER { week.expected = 1;  weeks.count = 1;  weeks.valid = week.valid; }

week : "week" INT "{" days "}"
ER { days.env_in = push(week.env_in);
     week.valid  = (int(INT) == week.expected) and days.valid; }

days : days day
ER {
    day.seen      = days[2].names;                  // dias já usados nesta semana
    days[1].names = days[2].names | set([day.name]);
    days[1].valid = days[2].valid and day.valid;
}
| day ER { day.seen = set();  days.names = set([day.name]);  days.valid = day.valid; }

day : DAY "{" sessions "}"
ER { sessions.env_in = day.env_in;
     day.name  = str(DAY);
     day.valid = (day.name not in day.seen) and sessions.valid; }  // dia não repetido

mul_e : mul_e SLASH unary_e
ER {
    mul_e[1].type  = arith(mul_e[2].type, unary_e.type);
    mul_e[1].cv    = fold("/", mul_e[1].type, mul_e[2].cv, unary_e.cv);
    mul_e[1].valid = mul_e[2].valid and unary_e.valid
                     and numeric(mul_e[2].type) and numeric(unary_e.type)
                     and (unary_e.cv != 0);                              // não divide por zero
}

atom : ID
ER {
    atom.type  = type_of(atom.env_in, str(ID));   // procura o nome no ambiente
    atom.cv    = cv_of(atom.env_in, str(ID));
    atom.valid = declared(atom.env_in, str(ID))
                 and kind_of(atom.env_in, str(ID)) != "exercise";
}
```

*Listagem 6: Atributos: semanas, dias, sessões e expressões (excerto).*

## 3.3 Ordem de cálculo

Os atributos herdados só dependem do pai e dos irmãos à *esquerda* (a semana 2 só precisa de saber quantas semanas vieram antes). Uma gramática assim chama-se **L-atribuída**, e todos os atributos podem ser calculados numa só passagem pela árvore, da esquerda para a direita.

Exemplo, com `const a : int = 2; var b : float = a * 1.5;` num bloco:

1. O bloco cria um ambiente novo e passa-o a `const a`.
2. `const a` acrescenta `a` (tipo `int`, valor 2).
3. Em `var b`, a expressão `a * 1.5` tem tipo `float` e valor `3.0`.
4. `var b` acrescenta `b` *sem* valor conhecido, porque uma variável pode mudar.

## 3.4 Volume garantido

O `vol` calcula o volume de treino. O volume de um `do` é `sets * reps * load`, com a carga em kg (`lb` é convertido, 1 lb = 0.45359237 kg; sem `load`, usa-se 1). Conta só o que se sabe antes de executar, por isso é um **mínimo garantido**: valores que dependem de variáveis ou de `last_rpe` não entram. As suas equações estão aqui e em `liftplan/checker.py`, mas não em `liftplan/attribute_grammar.lark`.

```text
perform.vol  = expr[1].cv * expr[2].cv * loadopt.cv
               if None not in (expr[1].cv, expr[2].cv, loadopt.cv) else 0
assign.vol = 0;  rest.vol = 0;  var_decl.vol = 0;  const_decl.vol = 0
if_stmt.vol  = 0                                // if sem else
if_stmt.vol  = min(block[1].vol, block[2].vol)  // if com else: o menor dos ramos
repeat.vol   = expr.cv * block.vol if integer(expr.type) and expr.cv is not None else 0
stmts[1].vol = stmts[2].vol + stmt.vol          // soma das instruções
```

*Listagem 7: Equações de `vol` (excerto).*

Sessões, dias, semanas e o programa somam os volumes das suas partes.

## 3.5 Implementação

A gramática de atributos foi implementada em Python (`liftplan/checker.py`). Na Parte II, a verificação passou a percorrer a árvore de sintaxe abstrata (AST, `liftplan/ast.py`) em vez da árvore do Lark, uma vez, com uma função por tipo de nó:

- O ambiente é uma pilha: `push` ao entrar num bloco, `pop` ao sair.
- `type` e `cv` são o resultado da função de cada expressão, e `vol` o das instruções.
- Em vez de `valid`, guarda uma lista de erros com a posição de cada um (linha e coluna), o que mostra vários erros de uma vez.
- **Completa a AST**: cada expressão fica com o seu tipo (`type`), e cada nome, atribuição e `do` fica ligado à declaração a que se refere (`decl`), segundo as regras de âmbito (uma variável local esconde a global com o mesmo nome). As ferramentas seguintes usam estas ligações em vez de procurarem os nomes outra vez.

A nova versão dá os mesmos erros, nas mesmas posições, que a anterior sobre a árvore do Lark; isso foi comparado nos exemplos e em programas com cada tipo de erro. A comparação encontrou um erro antigo: `rpe "hard"` fazia a verificação falhar em vez de dar um erro, e agora dá `rpe must be numeric`.

---

# 4 Qualidade da Linguagem e da Gramática

## 4.1 Qualidade da linguagem

| Propriedade | Avaliação |
|---|---|
| Adequação ao domínio | Boa. As palavras da linguagem (`exercise`, `session`, `sets`, `reps`, `load`, `rpe`, `rest`) vêm do treino de força, e cargas e descansos têm unidades (`kg`, `lb`, `s`, `min`). |
| Legibilidade | Boa. Uma prescrição lê-se quase como uma frase (`do Squat sets 4 reps 5 load 100 kg rpe 7;`). Há chavetas, palavras-chave claras e comentários `//`. |
| Facilidade de escrita | Razoável. Constantes, `repeat` e `circuit` evitam repetição, mas não se pode reutilizar uma sessão noutra semana. |
| Simplicidade | Boa. Só há quatro tipos e 28 palavras-chave. Uma expressão pode ser usada em qualquer sítio que peça um valor. |
| Fiabilidade | Boa. A verificação deteta erros de nomes, tipos, valores e estrutura (Tabela 5) e indica a linha de cada um. |
| Expressividade | Moderada, de propósito. Todos os ciclos têm contagem fixa, por isso o programa termina sempre. Não há listas nem funções. |

*Tabela 7: Avaliação da qualidade da linguagem.*

## 4.2 Qualidade da gramática

| Propriedade | Avaliação |
|---|---|
| Sem ambiguidade | Cada programa tem uma só leitura possível. A precedência dos operadores está definida na gramática (Tabela 4) e as chavetas obrigatórias evitam dúvidas sobre a que `if` pertence um `else`. O Lark aceitou a gramática sem conflitos. |
| Análise simples | O programa é lido da esquerda para a direita, sem voltar atrás. Cada instrução começa por uma palavra-chave própria (ou por um nome seguido de `=`), por isso é sempre claro qual é. |
| Precedência | Correta: `1 + 2 * 3` é lido como `1 + (2 * 3)` e `a - b - c` como `(a - b) - c`. |
| Sem repetições | `var_decl` e `const_decl` são usadas em dois sítios, e `repeat` e `circuit` partilham a mesma forma. |
| Modularidade | Três partes separadas: estrutura, instruções e expressões. Acrescentar um operador só mexe nas expressões. |
| Sintaxe e semântica separadas | A gramática só define a forma. Declarações, tipos e repetições de dias ou sessões são verificados à parte (Capítulo 3), o que a mantém pequena. |
| Palavras-chave | Reservadas sem afetar nomes parecidos: `reps_base` é um nome válido. As unidades nem são reservadas: `s` ou `min` só são unidades logo a seguir ao valor de `load` ou `rest`, e noutros sítios são nomes normais. |

*Tabela 8: Avaliação da qualidade da gramática.*

## 4.3 Limitações

Na Parte I havia três limitações:

- Não se podem reutilizar sessões. Continua assim.
- As chaves dos atributos de `exercise` não eram verificadas. Agora são (Secção 5.2).
- O volume era só um mínimo, porque ignora valores conhecidos apenas na execução. Agora há também um intervalo com o mínimo e o máximo (Secção 7.1).

---

# 5 Alterações à Linguagem (Parte II)

Na Parte II, a linguagem foi melhorada para resolver algumas das limitações da Secção 4.3. Os programas da Parte I continuam válidos.

## 5.1 Unidades

A carga e o descanso podem ter unidade: `load 100 kg`, `load 225 lb`, `rest 90 s`, `rest 2 min`. Sem unidade, assume-se `kg` e `s`, como na Parte I.

```text
load: "load" expr UNIT?
rest: "rest" expr UNIT? ";"
UNIT: "kg" | "lb" | "s" | "min"
```

Decisões:

- **A unidade aplica-se à expressão inteira.** Em `load squat_1rm * 0.75 kg` é o resultado que está em kg. Assim as unidades não entram no sistema de tipos e as expressões ficam iguais.
- **Uma unidade errada é um erro semântico.** A gramática aceita qualquer unidade depois de qualquer valor. É a verificação semântica que exige uma unidade de massa na carga e uma de tempo no descanso, com uma mensagem clara (`rest needs a time unit (s, min), not kg`) em vez de um erro de sintaxe.
- **As unidades não são palavras reservadas.** O Lark usa um analisador léxico contextual: só aceita `UNIT` onde a gramática o espera, logo a seguir ao valor de `load` ou `rest`. Noutros sítios, `s`, `min`, `kg` e `lb` continuam a ser nomes válidos.
- **O volume é sempre em kg.** As cargas em `lb` são convertidas (1 lb = 0.45359237 kg). Nos descansos, 1 min = 60 s; por agora, a duração do descanso ainda não entra em nenhuma métrica.

Na gramática de atributos (`liftplan/attribute_grammar.lark`), um novo não-terminal `unitopt` sintetiza a unidade (`unit`), e `loadopt` e `rest` verificam-na:

```text
loadopt : "load" expr unitopt
ER { loadopt.cv    = expr.cv * factor(MASS, unitopt.unit) if expr.cv is not None else None;
     loadopt.valid = expr.valid and numeric(expr.type)
                     and (unitopt.unit is None or unitopt.unit in MASS); }

rest : "rest" expr unitopt ";"
ER { rest.valid = expr.valid and numeric(expr.type)
                  and (unitopt.unit is None or unitopt.unit in TIME); }
```

## 5.2 Atributos dos exercícios

Na Parte I, um exercício aceitava qualquer chave com qualquer texto, por isso um erro como `catgory: "chest"` passava despercebido. Agora as chaves e os valores são verificados:

| Chave | Valores aceites |
|---|---|
| `category` | `chest`, `back`, `shoulders`, `arms`, `legs`, `core`, `full body` |
| `muscle` | `chest`, `lats`, `upper back`, `lower back`, `traps`, `shoulders`, `biceps`, `triceps`, `forearms`, `abs`, `obliques`, `quads`, `hamstrings`, `glutes`, `calves` |
| `equipment` | qualquer texto |

Por exemplo, estas declarações:

```text
program P {
    exercise Squat { category: "legs", equpment: "barbell" }
    exercise Row   { category: "back" }
    exercise Lunge { category: "legz" }
    exercise Plank { category: "core", category: "abs" }
    ...
```

dão estes erros:

```text
line 2: unknown attribute 'equpment' (did you mean 'equipment'?)
line 4: 'legz' is not a valid category (did you mean 'legs'?)
line 5: attribute 'category' given twice
line 5: 'abs' is not a valid category
```

Decisões:

- **O equipamento é texto livre.** Há demasiados tipos de equipamento (barra, halteres, máquinas, elásticos, barra de porta, ...) para uma lista fixa ser útil; uma lista curta obrigaria a escrever o que não se tem.
- **Nenhuma chave é obrigatória.** Os programas da Parte I continuam válidos, desde que usem valores da lista.
- **A gramática não muda.** As chaves continuam a ser `ID` e os valores expressões; a verificação é semântica, para dar mensagens claras com uma sugestão (`did you mean ...?`) em vez de um erro de sintaxe.
- **Só se verifica um valor conhecido.** Um texto literal ou uma constante é verificado; uma variável só tem valor durante a execução, por isso é aceite. Para isso, um texto literal passa a ter valor constante (`cv`), tal como os números.

Na gramática de atributos, `attr` sintetiza a sua chave (`key`) e `attrs` o conjunto das chaves já vistas (`keys`), o que permite detetar chaves repetidas:

```text
attrs : attrs "," attr
ER { attrs[1].keys  = attrs[2].keys | {attr.key};
     attrs[1].valid = attrs[2].valid and attr.valid
                      and attr.key not in attrs[2].keys; }

attr : ID ":" expr
ER { attr.key   = str(ID);
     attr.valid = expr.valid and attr.key in ATTRS
                  and (expr.type == "string" or expr.type == "error")
                  and (ATTRS[attr.key] is None or expr.cv is None
                       or expr.cv in ATTRS[attr.key]); }
```

---

# 6 Representações Intermédias

Entre o texto de um programa e as ferramentas que o usam há quatro representações: a árvore do Lark, a árvore de sintaxe abstrata (AST), o grafo de fluxo de controlo (CFG) e o grafo de fluxo de dados (DFG). Cada uma serve uma parte do trabalho.

## 6.1 Arquitetura

![Arquitetura do LiftPlan](docs/images/architecture.png)

*Figura 1: Do programa aos resultados. A azul, a análise do programa; a amarelo, os grafos; a verde, as análises estáticas; a roxo, a transformação.*

- **Parser** (`liftplan/parser.py`): o Lark gera um analisador LALR(1) a partir da gramática (Capítulo 2). A árvore que devolve só é usada para construir a AST.
- **AST** (`liftplan/ast.py`): construída pela classe `ToAst`, um `Transformer` do Lark (Secção 6.2).
- **Verificação semântica** (`liftplan/checker.py`): percorre a AST, assinala os erros (Capítulo 3) e completa-a com os tipos e as declarações (Secção 3.5).
- **CFG** (`liftplan/intermediate_representations/control_flow.py`): construído a partir da AST verificada (Secção 6.3). As duas análises estáticas correm sobre ele (Capítulo 7).
- **DFG** (`liftplan/intermediate_representations/data_flow.py`): construído a partir do CFG (Secção 6.4).
- **Ferramentas**: a ficha de treino e a exportação para calendário (Capítulo 8) e o `format` partem da AST; a linha de comandos e a extensão do VS Code (Capítulo 9) mostram os resultados.

O comando `python -m liftplan` passa por estes passos pela mesma ordem, e a função `elaborate` faz numa só chamada a parte até à AST verificada.

## 6.2 Árvore de sintaxe abstrata (AST)

A árvore do Lark segue a gramática: cada nó é um `Tree(nome da regra, filhos)`, e o código que a usa tem de saber que a condição de um `if` é o primeiro filho, ou que um `do` tem carga se algum filho se chamar `load`. A AST diz o mesmo com campos com nome (`stmt.cond`, `stmt.then`, `perform.load`) e deixa de fora o que só a sintaxe precisa: palavras reservadas, `;`, chavetas e as camadas de precedência das expressões.

| Camada | Nós |
|---|---|
| Programa | `Program`, `Exercise` e `Attribute`, `Routine`, `Week`, `Day`, `Session` |
| Instruções | `VarDecl` (também `const`), `Assign`, `Perform`, `Rest`, `If`, `Repeat`, `Circuit`, `Block` |
| Expressões | `IntLit`, `FloatLit`, `StrLit`, `BoolLit`, `Name`, `Binary` (`op`, `left`, `right`), `Unary` |

*Tabela 9: Nós da AST.*

Cada nó guarda a sua posição no ficheiro, para as mensagens de erro, o editor e a exportação (que copia o código de cada sessão, com os comentários). A verificação semântica acrescenta duas anotações: o tipo de cada expressão (`type`) e, em cada nome, atribuição e `do`, a declaração a que se refere (`decl`). As posições e as anotações não contam quando dois nós são comparados, por isso dois programas escritos da mesma forma têm ASTs iguais, onde quer que estejam no ficheiro.

A Figura 2 mostra a AST da sessão "Leg Day", com o tipo de cada expressão (`python -m liftplan ast examples/leg_day.lp --session "Leg Day" -o leg_day_ast.png`).

![AST da sessão "Leg Day"](docs/images/leg_day_ast.png)

*Figura 2: AST verificada da sessão "Leg Day" (`examples/leg_day.lp`). A azul, a estrutura do programa; a laranja, as instruções; a verde, as expressões, cada uma com o seu tipo; a cinzento, os blocos e as quantidades (carga ou descanso com a unidade).*

O *pretty-printer* (`pretty`, comando `format`) escreve uma AST de volta como código LiftPlan. As expressões só levam parênteses onde a precedência os exige. Os comentários não fazem parte da AST e perdem-se no `format`.

## 6.3 Grafo de fluxo de controlo (CFG)

O CFG mostra a ordem pela qual as instruções podem correr. O programa corre como um calendário: primeiro as declarações globais, depois cada sessão pela ordem do calendário (semana a semana, de segunda a domingo). Cada sessão tem um nó de entrada e um de saída, e a saída de uma liga à entrada da seguinte, por isso as variáveis globais passam de sessão para sessão.

| Nó | Representa |
|---|---|
| `start`, `end` | Início e fim do programa |
| `entry`, `exit` | Início e fim de uma sessão |
| `block` | Instruções seguidas que não mudam o fluxo (`var`, `const`, atribuições, `do`, `rest`) |
| `branch` | Um `if`, com as arestas `true` e `false` |
| `loop` | O cabeçalho de um `repeat` ou `circuit`, com as arestas `body` (mais uma volta) e `exit` (acabou) |

*Tabela 10: Nós do CFG.*

As arestas `seq` ligam instruções seguidas, e as `calendar` ligam uma sessão à seguinte. O fim do corpo de um ciclo volta ao cabeçalho por uma **aresta de retorno**. Depois de um `if` não há nó de junção: a instrução seguinte liga-se diretamente às pontas soltas dos dois ramos (ou do ramo `true` e da aresta `false`, se não houver `else`).

Para cada sessão calcula-se o número de nós `N`, de arestas `E`, de decisões (nós `branch` e `loop`) e a complexidade ciclomática `M = E − N + 2`. Na sessão "Leg Day" (Figura 3), `N = 16`, `E = 21`, há 6 decisões e `M = 7`: há sete caminhos independentes, um a mais do que o número de decisões.

![CFG do programa LegDay](docs/images/leg_day_cfg.png)

*Figura 3: CFG de `examples/leg_day.lp` (`python -m liftplan graph examples/leg_day.lp -o leg_day_cfg.png`). As molduras agrupam rotina, semana, dia e sessão; as arestas tracejadas voltam ao cabeçalho de um ciclo.*

**Evidência.** Os testes (`tests/test_control_flow.py`) verificam, para todos os exemplos, que `M` é sempre o número de decisões mais um, que todos os nós de uma sessão estão num caminho da entrada à saída, e que as arestas de retorno vão sempre para o cabeçalho de um ciclo. Verificam também a forma do grafo em casos pequenos: instruções seguidas num só bloco, um `if` sem `else` e as declarações globais antes da primeira sessão.

## 6.4 Grafo de fluxo de dados (DFG)

O CFG mostra a ordem das instruções; o DFG mostra de onde vem cada valor. Há uma aresta de uma instrução que dá um valor a uma variável para cada instrução que pode ler esse valor. Se houver um `if` ou um ciclo pelo meio, o valor pode vir de vários sítios, e há uma aresta de cada um.

Para o construir, percorre-se o CFG e guarda-se, em cada ponto, que instrução deu o último valor a cada variável (definições que chegam, *reaching definitions*). Uma nova atribuição substitui a anterior, e onde dois caminhos se encontram ficam as atribuições dos dois. Repete-se até nada mudar, porque um ciclo leva valores de uma volta para a seguinte.

![DFG do programa LegDay](docs/images/leg_day_dfg.png)

*Figura 4: DFG de `examples/leg_day.lp` (`python -m liftplan data-flow examples/leg_day.lp -o leg_day_dfg.png`). A branco, as instruções que dão valores; a verde, os exercícios; a amarelo, as decisões; a azul, os valores que o atleta dá durante o treino.*

Na Figura 4, a carga do agachamento (linha 18) pode vir de quatro sítios: o peso normal (linha 12), o peso mais leve para quem está cansado (linha 15), ou o ajuste feito na volta anterior, para baixo (linha 20) ou para cima (linha 22).

**Limitações.** O grafo conta com todos os caminhos do CFG, mesmo os que têm uma condição impossível, por isso pode ter arestas a mais.

## 6.5 Escolha das representações

- **A AST serve para tudo o que depende da estrutura do programa.** A verificação semântica segue os âmbitos (blocos dentro de blocos); a ficha de treino escreve cada `if` e cada ciclo como texto, por isso precisa de saber que instruções formam cada ramo e cada corpo; o *pretty-printer* reescreve o programa.
- **O CFG serve para as análises que dependem do fluxo.** O intervalo de volume depende de que ramo corre e de quantas voltas dá cada ciclo, e o código morto é, por definição, uma pergunta sobre as arestas que nunca podem ser seguidas. As duas são análises de fluxo de dados para a frente sobre o CFG (Capítulo 7).
- **O DFG serve para perguntas sobre os valores**, como "de onde vem a carga deste exercício?". A AST só liga cada variável à sua declaração, e não à atribuição que lhe deu o valor. As duas análises não usam o DFG, porque ele não guarda as condições nem o número de voltas dos ciclos, de que elas precisam.
- **Não há grafo de dependências do programa (PDG).** Juntaria as dependências de dados às de controlo, mas nenhuma das ferramentas precisa das duas ao mesmo tempo.

---

# 7 Análise Estática

## 7.1 Intervalo de volume

**Propósito.** O volume garantido da Parte I (Secção 3.4) é só um mínimo e é pessimista: uma carga que depende de uma variável conta como 0, e um `if` sem `else` também. Esta análise calcula, para cada sessão, semana e para o programa, um intervalo **[mín, máx]** que contém o volume de *qualquer* execução. Com ele, um treinador sabe quanto trabalho o plano pode pedir no melhor e no pior caso, consoante o `last_rpe` e a `fatigue` do atleta.

**Abordagem.** O programa é percorrido com **intervalos em vez de números**: se uma carga pode ser 60 ou 62.5, vale `[60.0, 62.5]`. A esta técnica chama-se interpretação abstrata. O percurso segue o CFG, do início ao fim do programa, com as sessões pela ordem do calendário (`liftplan/analysis/graph_walk.py`); os valores e as regras estão em `liftplan/analysis/volume_range.py`.

Em cada ponto guarda-se um **estado**: o que cada variável pode valer e o volume feito até ali na sessão. Uma variável local e uma global com o mesmo nome são variáveis diferentes.

| Valor | Abstração |
|---|---|
| Número | Intervalo `[lo, hi]` dos valores possíveis (`int` ou `float`) |
| `bool` | Conjunto dos valores possíveis: `{true}`, `{false}` ou ambos |
| `string` | Não é seguida |

| Nó do CFG | O que faz ao estado |
|---|---|
| `block` | Cada instrução, por ordem: `var`/`const` e atribuições mudam o valor da variável; `do E sets S reps R load L` soma `S * R * L` ao volume, com `L` em kg (sem `load`, 1). Nas expressões usa-se aritmética de intervalos, por exemplo `[a, b] + [c, d] = [a + c, b + d]`; dividir por um intervalo que contém 0 dá `[-inf, inf]` |
| `branch` (`if`) | Calcula a condição. A aresta `true` só é seguida se a condição puder ser verdadeira, e a `false` só se puder ser falsa |
| `loop` | Na primeira chegada, calcula o número de voltas `N`. A aresta do corpo só é seguida enquanto ainda pode haver mais uma volta, e a de saída a partir do mínimo de voltas |
| `entry` / `exit` | O volume começa em 0 em cada sessão; à saída, é o volume da sessão |

Cada nó atualiza o estado e passa-o aos nós seguintes. Onde dois caminhos se encontram, os estados **juntam-se**: se num a carga é 60 e no outro 62.5, fica `[60.0, 62.5]`. Repete-se até nada mudar.

**Os ciclos são seguidos volta a volta.** Num agachamento que sobe 2.5 kg por volta, sabe-se assim a carga de cada volta, em vez de um só intervalo largo para todas. Isto é possível porque todos os ciclos da LiftPlan têm contagem. Acima de 1000 voltas seria demasiado: o corpo é percorrido uma só vez, as variáveis que nele mudam passam a "qualquer valor" (*widening*) e o volume dessa volta é multiplicado pelo número de voltas.

O volume de cada semana e do programa é a soma dos intervalos das sessões.

**Pressupostos.** Os valores predefinidos são desconhecidos antes do treino, mas limitados: `last_rpe` em [1, 10] (a escala de RPE) e `fatigue` em [0, 10]. Podem mudar a cada leitura. O programa já passou na verificação semântica (Capítulo 3).

**Resultados.** No programa `MyGymPlan` (`examples/gym_split.lp`), o volume garantido não contava as séries de supino e de agachamento, porque as cargas são variáveis. A análise sabe que na semana 1 `bench_weight` vale 60.0 e `squat_weight` 70.0, por isso essas sessões ficam com um valor exato ("Chest & Triceps": `1500 + 4*8*60.0` = **3420.0**). Depois do `if`, cada carga pode ter subido ou não, e na semana 2 a série vale `4*8*[60.0, 62.5]`: a sessão fica em **[3480.0, 3560.0]**, e a de pernas em `5256 + 4*8*[70.0, 75.0]` = **[7496.0, 7656.0]**. No exemplo `leg_day.lp`, a carga do agachamento muda dentro de um `repeat` consoante o `last_rpe`, e há um `circuit` dentro de um `if` sem `else` (só se faz quando o atleta não está cansado, `tired` falso). O resultado, **[1800.0, 5060.0]**, é exato: o mínimo é o caminho cansado, com a carga a descer (`8 * (80 + 75 + 70)`), e o máximo o caminho normal, com a carga a subir e o circuito (`8 * (100 + 102.5 + 105) + 2600`).

**Evidência.** Além de testes com valores calculados à mão, `tests/test_volume_range.py` executa o programa com valores concretos aleatórios de `last_rpe` e `fatigue` (300 execuções por exemplo, cada uma um só caminho) e verifica que o volume de cada execução fica sempre dentro do intervalo calculado sobre o CFG. A ficha de treino (Secção 8.1) aplica as mesmas regras percorrendo a AST, porque precisa de saber que instruções formam cada ramo e cada ciclo para os escrever como texto.

**Limitações.**

- O resultado é seguro (nenhuma execução sai do intervalo), mas pode ser mais largo do que o exato, porque cada variável é seguida sozinha. Depois de um `if`, perde-se a relação entre variáveis: se um ramo faz `a = 1; b = 2` e o outro `a = 2; b = 1`, a análise considera também `a = b = 2`.
- A condição de um `if` não restringe as variáveis dentro do ramo: em `if (x > 5) { ... }`, `x` continua com o intervalo todo.
- Ciclos com mais de 1000 voltas não são desenrolados. As variáveis que mudam no corpo passam a "qualquer valor", e o máximo pode ficar infinito (`inf`).
- Os limites de `last_rpe` e `fatigue` são uma escolha; outros limites dariam outros intervalos.

## 7.2 Código morto

**Propósito.** Encontrar partes de um plano que nunca correm. Num plano de treino, isso quer dizer exercícios que o atleta nunca vai fazer, quase sempre por engano do treinador:

- um ramo de um `if` cuja condição dá sempre o mesmo resultado, por exemplo `fatigue > 10` quando a fadiga vai de 0 a 10, ou uma condição sobre uma constante;
- um `repeat` ou `circuit` que dá 0 voltas.

São **avisos**, não erros: o programa continua válido. O comando `dead-code` mostra só estes avisos; `analyze` mostra-os depois da tabela de volumes.

**Abordagem.** Usa a mesma análise de fluxo de dados sobre o CFG (`liftplan/analysis/dead_code.py`). Como essa análise só segue uma aresta quando ela pode ser tomada, uma aresta que nunca é seguida leva a código que nunca corre:

- num nó `branch`, se a aresta `true` nunca é seguida, o ramo `then` nunca corre; se a aresta `false` nunca é seguida e há `else`, é o `else` que nunca corre;
- num nó `loop`, se a aresta do corpo nunca é seguida, o corpo nunca corre.

Uma aresta conta como seguida se o for em pelo menos uma das vezes que o nó é visitado (em qualquer sessão ou volta de ciclo). Um `if` sempre verdadeiro sem `else` não é código morto: tudo corre, a condição é só desnecessária. Os nós por trás de uma aresta cortada nunca são alcançados, por isso cada caso dá um só aviso, no `if` ou ciclo onde começa.

**Pressupostos.** Os mesmos da Secção 7.1: `last_rpe` em [1, 10], `fatigue` em [0, 10], e um programa sem erros semânticos.

**Resultados.** Os exemplos `gym_split`, `home_workout` e `leg_day` não têm código morto. O rascunho `examples/dead_code.lp` tem três casos (`python -m liftplan dead-code examples/dead_code.lp`):

```text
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
```

```text
line 8: warning: the condition is always false, so this if never runs
line 11: warning: the condition is always false, so only the else part runs
line 16: warning: this repeat runs 0 times, so its body never runs
```

Como a análise segue o calendário, também apanha casos que dependem da ordem: um `if (heavy)` na segunda-feira, antes de `heavy` ser alterado pela primeira vez, nunca corre, mesmo que o mesmo teste na sexta-feira já possa correr.

**Evidência.** `tests/test_dead_code.py`: condições impossíveis e constantes, uma condição que depende do atleta (não é aviso), uma condição falsa na primeira volta de um ciclo mas verdadeira na segunda (não é aviso), o caso da segunda-feira acima, `repeat` e `circuit` com 0 voltas, e código morto dentro de código morto (um só aviso).

**Limitações.**

- A análise herda a imprecisão dos intervalos (Secção 7.1). Pode deixar escapar código morto, por exemplo quando a condição depende da relação entre duas variáveis, mas nunca dá um aviso falso: se diz que um ramo nunca corre, é verdade para qualquer execução.
- Os ciclos com mais de 1000 voltas usam *widening*, o que pode esconder código morto dentro deles.
- Um aviso diz onde está o problema, mas não o corrige: apagar o ramo ou mudar a condição é uma decisão do treinador.

---

# 8 Transformação

## 8.1 Exportação para calendário (iCalendar)

**Propósito.** Um plano de treino é usado no dia a dia, e o sítio natural para o consultar é o calendário do telemóvel. Esta transformação converte um programa LiftPlan num ficheiro **iCalendar** (`.ics`, RFC 5545), o formato que o Google Calendar, o Apple Calendar e o Outlook importam. Cada sessão passa a ser um evento no seu dia, com a ficha de treino na descrição.

**Abordagem** (`liftplan/calendar_export/ics.py` e `liftplan/calendar_export/training_sheet.py`, comando `export`):

- **Datas.** `--start` indica a semana 1 (se não for segunda-feira, passa para a segunda-feira seguinte). A sessão da semana `w` no dia `d` fica em `início + 7(w − 1) + d` dias. As rotinas sucedem-se: uma rotina começa na segunda-feira a seguir à última semana da anterior. É a mesma ordem do calendário que o CFG usa.
- **Eventos.** Por omissão, de dia inteiro. Com `--time 18:00 --duration 75`, ficam com hora, e as sessões do mesmo dia ficam seguidas. O `UID` de cada evento é estável (programa, rotina, semana, dia, sessão), por isso importar de novo atualiza os eventos em vez de os duplicar.
- **Título.** O nome da sessão e a semana (`Legs & Shoulders (week 1)`). O nome da rotina só aparece quando o programa tem várias.
- **Ficha de treino.** Quem treina não é um computador: quer uma lista de exercícios para seguir, não condições e ciclos para processar. A descrição é escrita como um treinador a escreveria (`liftplan/calendar_export/training_sheet.py`):
  - **Os números são os de um dia normal**: o atleta sente-se bem (cansaço 5 em 10) e cada série corre como planeado (o RPE pedido, ou 8). O programa é executado com esses valores, reutilizando a análise de volume da Secção 7.1, e cada exercício e descanso é escrito à medida que corre. As variáveis dão lugar aos números que guardam, e os ciclos são escritos série a série, cada uma com o seu peso.
  - **As decisões do dia ficam como notas** sobre o que fazer de diferente. Só o atleta sabe, no dia, como se sente (`fatigue`) e como correu uma série (`last_rpe`), por isso um `if` sobre esses valores segue o caminho do dia normal, e o outro caminho fica como nota: `If you're feeling tired today (more than 7 out of 10), skip these:`. Uma variável `bool` definida a partir deles (`var tired : bool = fatigue > 7;`) é escrita como essa condição.
  - **Sem jargão**: o RPE é explicado pelas repetições que ficam por fazer (`leave about 2 reps in the tank`; `the last set felt easy (3 or more reps left)`), e o cansaço como uma nota de 0 a 10.
  - **Séries iguais seguidas ficam numa linha**: `Calf Raise: 2 × 15 @ 40 kg, 30 s rest between sets`. Um ciclo de uma só série com uma nota lá dentro fica como séries de um exercício, com a nota sobre o que fazer depois de cada série.
  - Um `if` que vai sempre pelo mesmo lado dá lugar ao ramo que corre; um ramo que nunca corre (e um `repeat 0 times`) não aparece.
  - Um peso que uma nota anterior pode ter mudado diz isso: `Bench Press: 4 × 8 @ 60 kg (62.5 kg if you went up last time; ...)`, na semana 2. O intervalo vem da análise de volume normal.
  - No fim vem o volume da sessão num dia normal (`Total volume: 3,782 kg`), ou o total de repetições se a sessão for só de peso corporal.

```text
Lat Pulldown: 4 × 10 @ 50 kg
Rest 90 s
Seated Row: 3 × 10 @ 45 kg
Rest 90 s
Bicep Curl: 3 × 12 @ 12 kg

Total volume: 3,782 kg
```

*Listagem 8: Descrição do evento "Back & Biceps" da semana 1 (`examples/gym_split.lp`), uma sessão sem decisões.*

```text
If you're feeling tired today (more than 7 out of 10): use 80 kg as your squat weight instead
Squat: 3 × 8 @ 100, 102.5 and 105 kg, 2 min rest between sets (leave about 2 reps in the tank)
   If a set was too hard (you couldn't have done another rep), take 5 kg off your squat weight for the next set instead
If you're feeling tired today (more than 7 out of 10), skip these:
   Walking Lunge: 10 reps @ 10 kg
   Calf Raise: 2 × 15 @ 40 kg, 30 s rest between sets
   Walking Lunge: 10 reps @ 10 kg
   Calf Raise: 2 × 15 @ 40 kg, 30 s rest between sets

Total volume: 5,060 kg
```

*Listagem 9: Descrição do evento "Leg Day" (`examples/leg_day.lp`), com decisões que o atleta toma no dia.*

**Evidência de que o significado se mantém.** Além da ficha legível, o calendário guarda o próprio programa em propriedades `X-LIFTPLAN-*`, que o RFC 5545 permite e que as aplicações ignoram: o nome do programa, a data de início, as declarações globais e de exercícios (com a sua posição entre as rotinas) e, em cada evento, a rotina, o nome da sessão e o código da sessão. A função inversa, `from_ics` (comando `from-ics`), reconstrói um programa LiftPlan a partir do calendário. A **semana e o dia de cada sessão vêm da data do evento**, e não de uma cópia, por isso a reconstrução também verifica as datas. Os testes (`tests/test_calendar_export.py`) mostram, para todos os exemplos, com eventos de dia inteiro e com hora:

1. o programa reconstruído passa na verificação semântica;
2. tem a mesma AST que o original (comparada sem as posições), pela ordem de execução: declarações e sessões pela ordem do calendário, com rotina, semana, dia, nome e bloco, e ainda o catálogo de exercícios;
3. tem os mesmos intervalos de volume por sessão.

A ficha de treino tem testes próprios (o texto exato das sessões das Listagens 8 e 9, ramos mortos omitidos, ciclos escritos série a série, séries iguais numa linha e as duas formas de uma escolha entre exercícios), e o ficheiro é validado contra o formato: linhas com CRLF e no máximo 75 octetos (dobradas sem partir caracteres UTF-8), texto escapado, `UID` únicos e as propriedades obrigatórias em cada evento.

**Limitações.**

- As horas são "flutuantes" (sem fuso horário): a aplicação usa o fuso do calendário. A duração é fixa (`--duration`), e não estimada a partir das séries e dos descansos.
- O que depende de `last_rpe` e `fatigue` só se sabe durante o treino, por isso fica como instrução condicional e não como valor.
- A reconstrução só funciona com o ficheiro gerado por `export`. As aplicações de calendário descartam as propriedades `X-LIFTPLAN-*` quando exportam de novo.

---

# 9 Integração com Ferramentas

A LiftPlan usa-se pela linha de comandos, que faz tudo, ou no VS Code, que mostra os erros, os avisos e os volumes enquanto se escreve. As duas formas usam o mesmo código, por isso dão os mesmos resultados. Na linha de comandos (`python -m liftplan <comando> ficheiro.lp`), há um comando para cada parte do projeto:

| Para | Comandos |
|---|---|
| Verificar e arrumar o programa | `check`, `format` |
| Ver as representações intermédias | `ast`, `graph` (CFG), `data-flow` (DFG) |
| Correr as análises | `volume`, `dead-code`, `analyze` (as duas) |
| Exportar para o calendário e voltar | `export`, `from-ics` |

O início rápido, no princípio deste documento, tem um exemplo de cada um.

## 9.1 Extensão para o VS Code

**Propósito.** A linha de comandos só mostra os erros depois de se gravar e correr o ficheiro. Num editor, quem escreve o plano vê logo o que está mal, onde está, e quanto volume cada sessão vai ter. A extensão (`liftplan/editor/vscode-extension/`) dá ao VS Code:

- **realce de sintaxe** das palavras reservadas, tipos, dias, unidades, texto e comentários;
- **erros e avisos enquanto se escreve**: erros de sintaxe, erros semânticos (Tabela 5) e o código morto (Secção 7.2), sublinhados no sítio certo e listados no painel *Problems*. O código morto aparece como aviso e esbatido;
- **a estrutura do programa** no painel *Outline*: programa, rotinas, semanas, dias e sessões, e ainda as variáveis globais e os exercícios;
- **o volume de cada sessão** por cima dela (`Volume: 1800 to 5060 kg`), vindo da análise da Secção 7.1.

**Abordagem.** A extensão parte do modelo dado nas aulas, sem *Language Server*, e tem duas partes:

- **Realce** (`syntaxes/liftplan.tmLanguage.json`): uma gramática TextMate, que o VS Code aplica sozinho. É só lexical: reconhece palavras e padrões, sem saber se o programa é válido.
- **Análise** (`src/extension.ts`): quando o ficheiro muda, a extensão espera que se pare de escrever (300 ms), envia o texto a `python -m liftplan editor` e mostra o JSON que recebe. Esse comando (`liftplan/editor/__init__.py`) usa o mesmo parser, a mesma verificação semântica e as mesmas análises da linha de comandos, por isso o editor e o CLI dão sempre os mesmos resultados. A extensão não analisa nada sozinha.

Para o editor sublinhar o sítio exato do erro, não basta a linha. A verificação semântica passou a guardar, para cada erro, o nó ou *token* onde ele está (linha e coluna de início e de fim), e a análise de código morto devolve o `if` ou o ciclo a que cada aviso se refere. Um erro sobre uma construção que ocupa várias linhas (um `if`, uma sessão) fica sublinhado só na primeira. Nos erros de sintaxe, a mensagem diz o que se esperava naquele ponto (`unexpected '}'; expected ';', 'load', 'rpe'`). Se o programa tem erros, as análises não correm, porque partem de um programa válido; a estrutura continua a aparecer.

**Limitações.**

- Cada alteração corre um processo Python novo. Para os exemplos é instantâneo; para programas muito grandes, um *Language Server* que fique a correr seria melhor.
- A extensão não está publicada: corre a partir do repositório (F5), porque precisa do pacote `liftplan` ao lado.

# LiftPlan

**Uma linguagem para escrever planos de treino de força, com as ferramentas que os verificam, analisam e põem no calendário do telemóvel.**

Um plano numa folha de cálculo não avisa quando tem erros nem se adapta ao atleta. Em LiftPlan, o plano é um programa:

```text
program PushDay {
    var bench : float = 60.0;
    exercise BenchPress { category: "chest", equipment: "barbell" }

    routine Gym {
        week 1 {
            monday {
                session "Push" {
                    repeat 3 times {
                        do BenchPress sets 1 reps 8 load bench kg rpe 8;
                        if (last_rpe <= 7.0) {        // felt easy: go up
                            bench = bench + 2.5;
                        }
                        rest 2 min;
                    }
                }
            }
        }
    }
}
```

A partir dele, a LiftPlan:

- **encontra erros** antes do treino: `rpe 12 out of range [1, 10]`;
- **calcula o volume** mínimo e máximo, seja qual for o esforço do atleta: de 1440 a 1500 kg;
- **avisa do que nunca corre**, como um exercício atrás de uma condição impossível;
- **exporta para o calendário** uma ficha que se lê sem saber programar:

```text
Bench Press: 3 × 8 @ 60 kg, 2 min rest between sets (leave about 2 reps in the tank)
   If a set felt easy (3 or more reps left), add 2.5 kg to your bench weight
```

📄 **[Relatório completo (PDF)](docs/EG-Fase-2.pdf)**: a gramática, a semântica, as análises e as decisões tomadas.

## Como funciona

![Do programa aos resultados](docs/figures/architecture.png)

Feito em Python, com o [Lark](https://github.com/lark-parser/lark) para a análise sintática. O editor liga-se por LSP a um servidor em Python ([pygls](https://github.com/openlawlibrary/pygls)) que usa o mesmo código; a extensão para o VS Code é em TypeScript.

## Começar

Requer Python 3.9+. As imagens dos grafos precisam também do [Graphviz](https://graphviz.org/).

```bash
git clone https://github.com/vitorhmina/mei-1ano-1semestre-EG.git
cd mei-1ano-1semestre-EG
pip install lark pygls pytest
python -m liftplan check examples/gym_split.lp
```

| Comando | O que faz | Experimentar com |
|---|---|---|
| `check` | erros e volume garantido | `examples/semantic_errors.lp` |
| `volume` | volume mínimo e máximo, e aviso das semanas que sobem mais de 10% | `examples/warnings.lp` |
| `dead-code` | partes que nunca correm | `examples/dead_code.lp` |
| `remove-dead-code` | o programa sem essas partes (mantém os comentários) | `examples/dead_code.lp -o out/limpo.lp` |
| `unused` | valores que nada chega a ler | `examples/warnings.lp` |
| `analyze` | todas as análises anteriores | `examples/gym_split.lp` |
| `ast` | árvore de sintaxe abstrata | `examples/home_workout.lp -o out/ast.png` |
| `graph` | grafo de fluxo de controlo | `examples/leg_day.lp -o out/cfg.png` |
| `data-flow` | grafo de fluxo de dados | `examples/leg_day.lp -o out/dfg.png` |
| `export` | calendário (`.ics`) | `examples/gym_split.lp -o out/gym.ics` |
| `from-ics` | programa de volta a partir do calendário | `out/gym.ics` |
| `format` | programa bem formatado | `examples/all_features.lp` |

Há ainda um exemplo com um erro de sintaxe (`syntax_error.lp`) e um para a extensão (`editor_demo.lp`).

**Editor:** `python -m liftplan editor` arranca um _Language Server_ (LSP) que mostra os erros e os avisos (com correções rápidas), a estrutura e o volume de cada sessão e semana enquanto se escreve. Permite também ir para a declaração de um nome, encontrar onde é usado e ver, ao passar o rato, o valor que uma variável pode ter naquele ponto. Serve para qualquer editor com cliente LSP, associando-lhe os ficheiros `.lp`. Para o VS Code há uma extensão (requer Node.js):

```bash
cd liftplan/editor/vscode-extension
npm install
npm run compile
```

No Windows PowerShell, se aparecer "running scripts is disabled", usar `npm.cmd` em vez de `npm`. Depois, abrir essa pasta no VS Code e carregar em **F5**.

**Testes:** `python -m pytest`

## Estrutura

```text
liftplan/                       gramática, AST, verificação semântica e linha de comandos
  intermediate_representations/ grafos de fluxo de controlo e de dados
  analysis/                     intervalo de volume e código morto
  calendar_export/              exportação para o calendário
  editor/                       Language Server e extensão para o VS Code
examples/                       programas de exemplo
tests/                          testes
docs/                           relatório (PDF e Typst)
```

---

Projeto de Engenharia Gramatical, Mestrado em Engenharia Informática, Universidade do Minho, 2026/27.
Grupo 06: Vicente Silva (PG64042) e Vítor Mina (PG64044).

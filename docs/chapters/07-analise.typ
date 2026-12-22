#import "util.typ": listing, snippet

= Análise Estática <cap:analise>

== Intervalo de volume <sec:7-1>

A análise do intervalo de volume calcula, para cada sessão, semana e para o programa, um intervalo *[mín, máx]* que contém o volume de _qualquer_ execução. Vai além do volume garantido da Parte I (@sec:3-4), que é só um mínimo e é pessimista: uma carga que depende de uma variável conta como 0, e um `if` sem `else` também. Com o intervalo, um treinador sabe quanto trabalho o plano pode pedir no melhor e no pior caso, consoante o `last_rpe` e a `fatigue` do atleta.

O programa é percorrido com *intervalos em vez de números*: se uma carga pode ser 60 ou 62,5, vale `[60.0, 62.5]`. A esta técnica chama-se interpretação abstrata. O percurso segue o CFG, do início ao fim do programa, com as sessões pela ordem do calendário (`liftplan/analysis/graph_walk.py`); os valores e as regras estão em `liftplan/analysis/volume_range.py`.

Em cada ponto guarda-se um *estado*: o que cada variável pode valer e o volume feito até ali na sessão. Uma variável local e uma global com o mesmo nome são variáveis diferentes.

#figure(
  table(
    columns: (auto, 1fr),
    align: left,
    table.header([Valor], [Abstração]),
    [Número], [Intervalo `[lo, hi]` dos valores possíveis (`int` ou `float`)],
    [`bool`], [Conjunto dos valores possíveis: `{true}`, `{false}` ou ambos],
    [`string`], [Não é seguida],
  ),
  caption: [O que se guarda de cada valor.],
) <tab:abstracao>

#figure(
  table(
    columns: (auto, 1fr),
    align: left,
    table.header([Nó do CFG], [O que faz ao estado]),
    [`block`], [Cada instrução, por ordem: `var`/`const` e atribuições mudam o valor da variável; `do E sets S reps R load L` soma `S * R * L` ao volume, com `L` em kg (sem `load`, 1). Nas expressões usa-se aritmética de intervalos, por exemplo `[a, b] + [c, d] = [a + c, b + d]`; dividir por um intervalo que contém 0 dá `[-inf, inf]`],
    [`branch` (`if`)], [Calcula a condição. A aresta `true` só é seguida se a condição puder ser verdadeira, e a `false` só se puder ser falsa],
    [`loop`], [Na primeira chegada, calcula o número de voltas `N`. A aresta do corpo só é seguida enquanto ainda pode haver mais uma volta, e a de saída a partir do mínimo de voltas],
    [`entry` / `exit`], [O volume começa em 0 em cada sessão; à saída, é o volume da sessão],
  ),
  caption: [O que cada nó do CFG faz ao estado.],
) <tab:regras-cfg>

Cada nó atualiza o estado e passa-o aos nós seguintes. Onde dois caminhos se encontram, os estados *juntam-se*: se num a carga é 60 e no outro 62,5, fica `[60.0, 62.5]`. Repete-se até nada mudar.

Os ciclos são seguidos volta a volta. Num agachamento que sobe 2,5 kg por volta, sabe-se assim a carga de cada volta, em vez de um só intervalo largo para todas. Isto é possível porque o número de voltas de cada ciclo é conhecido quando o ciclo começa. Acima de 1000 voltas seria demasiado: o corpo é percorrido uma só vez, as variáveis que nele mudam passam a "qualquer valor" (_widening_) e o volume dessa volta é multiplicado pelo número de voltas.

O volume de cada semana e do programa é a soma dos intervalos das sessões.

A análise parte de dois pressupostos. Os valores predefinidos são desconhecidos antes do treino, mas limitados: `last_rpe` em [1, 10] (a escala de RPE) e `fatigue` em [0, 10], e podem mudar a cada leitura. Além disso, o programa já passou na verificação semântica (@cap:semantica).

Nos exemplos, o intervalo diz bastante mais do que o volume garantido. No programa `MyGymPlan` (`examples/gym_split.lp`), o volume garantido não contava as séries de supino e de agachamento, porque as cargas são variáveis. A análise sabe que na semana 1 `bench_weight` vale 60 kg e `squat_weight` 70 kg, por isso essas sessões ficam com um valor exato ("Chest & Triceps": `1500 + 4*8*60.0` = *3420 kg*). Depois do `if`, cada carga pode ter subido ou não, e na semana 2 a série vale `4*8*[60.0, 62.5]`: a sessão fica em *[3480, 3560] kg*, e a de pernas em `5256 + 4*8*[70.0, 75.0]` = *[7496, 7656] kg*. No exemplo `leg_day.lp`, a carga do agachamento muda dentro de um `repeat` consoante o `last_rpe`, e há um `circuit` dentro de um `if` sem `else` (só se faz quando o atleta não está cansado, `tired` falso). O resultado, *[1800, 5060] kg*, é exato: o mínimo é o caminho cansado, com a carga a descer (`8 * (80 + 75 + 70)`), e o máximo o caminho normal, com a carga a subir e o circuito (`8 * (100 + 102.5 + 105) + 2600`).

Os testes (`tests/test_volume_range.py`) comparam a análise com valores calculados à mão e verificam também que o intervalo é seguro: executam o programa com valores concretos aleatórios de `last_rpe` e `fatigue` (300 execuções por exemplo, cada uma um só caminho) e confirmam que o volume de cada execução fica sempre dentro do intervalo calculado sobre o CFG. A ficha de treino (@sec:8-1) aplica as mesmas regras, mas percorre a AST, porque precisa de saber que instruções formam cada ramo e cada ciclo para os escrever como texto.

A análise tem estas limitações:

- O resultado é seguro (nenhuma execução sai do intervalo), mas pode ser mais largo do que o exato, porque cada variável é seguida sozinha. Depois de um `if`, perde-se a relação entre variáveis: se um ramo faz `a = 1; b = 2` e o outro `a = 2; b = 1`, a análise considera também `a = b = 2`.
- A condição de um `if` não restringe as variáveis dentro do ramo: em `if (x > 5) { ... }`, `x` continua com o intervalo todo.
- Ciclos com mais de 1000 voltas não são desenrolados. As variáveis que mudam no corpo passam a "qualquer valor", e o máximo pode ficar infinito (`inf`).
- Os limites de `last_rpe` e `fatigue` são uma escolha; outros limites dariam outros intervalos.

== Código morto <sec:7-2>

A análise de código morto encontra as partes de um plano que nunca correm. Num plano de treino, isso quer dizer exercícios que o atleta nunca vai fazer, quase sempre por engano do treinador:

- um ramo de um `if` cuja condição dá sempre o mesmo resultado, por exemplo `fatigue > 10` quando a fadiga vai de 0 a 10, ou uma condição sobre uma constante;
- um `repeat` ou `circuit` que dá 0 voltas.

São *avisos*, não erros: o programa continua válido. O comando `dead-code` mostra só estes avisos; `analyze` mostra-os depois da tabela de volumes.

A deteção usa a mesma análise de fluxo de dados sobre o CFG (`liftplan/analysis/dead_code.py`). Como essa análise só segue uma aresta quando ela pode ser tomada, uma aresta que nunca é seguida leva a código que nunca corre:

- num nó `branch`, se a aresta `true` nunca é seguida, o ramo `then` nunca corre; se a aresta `false` nunca é seguida e há `else`, é o `else` que nunca corre;
- num nó `loop`, se a aresta do corpo nunca é seguida, o corpo nunca corre.

Uma aresta conta como seguida se o for em pelo menos uma das vezes que o nó é visitado (em qualquer sessão ou volta de ciclo). Um `if` sempre verdadeiro sem `else` não é código morto: tudo corre, a condição é só desnecessária. Os nós por trás de uma aresta cortada nunca são alcançados, por isso cada caso dá um só aviso, no `if` ou ciclo onde começa.

Os pressupostos são os mesmos da @sec:7-1: `last_rpe` em [1, 10], `fatigue` em [0, 10], e um programa sem erros semânticos.

Os exemplos `gym_split`, `home_workout`, `leg_day` e `all_features` não têm código morto. O rascunho `examples/dead_code.lp` tem três casos (`python -m liftplan dead-code examples/dead_code.lp`):

#snippet(size: 8.5pt)[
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
]

#snippet(size: 8.5pt)[
```text
line 8: warning: the condition is always false, so this if never runs
line 11: warning: the condition is always false, so only the else part runs
line 16: warning: this repeat runs 0 times, so its body never runs
```
]

Como a análise segue o calendário, também apanha casos que dependem da ordem. Se uma variável global `heavy` começa a `false` e só passa a `true` depois de um `if (heavy)` na segunda-feira, esse `if` nunca corre, mas o mesmo teste na sexta-feira já pode correr.

Os testes (`tests/test_dead_code.py`) cobrem condições impossíveis e constantes, uma condição que depende do atleta (não é aviso), uma condição falsa na primeira volta de um ciclo mas verdadeira na segunda (não é aviso), o caso da segunda-feira acima, `repeat` e `circuit` com 0 voltas, e código morto dentro de código morto (um só aviso).

A análise tem estas limitações:

- A análise herda a imprecisão dos intervalos (@sec:7-1). Pode deixar escapar código morto, por exemplo quando a condição depende da relação entre duas variáveis, mas nunca dá um aviso falso: se diz que um ramo nunca corre, é verdade para qualquer execução.
- Os ciclos com mais de 1000 voltas usam _widening_, o que pode esconder código morto dentro deles.
- Um aviso diz onde está o problema, mas não o corrige: apagar o ramo ou mudar a condição é uma decisão do treinador.

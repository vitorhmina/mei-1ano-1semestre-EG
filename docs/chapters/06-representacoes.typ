#import "util.typ": listing, snippet, short-caption

// A full-page figure turned sideways (read with the page turned clockwise),
// as a float: it goes to the top of the next page with room for it, and the
// text carries on around it instead of leaving a gap. The block is the text
// area turned round (25.3 x 16 cm), a little smaller to be safe.
#let sideways(body) = place(top, float: true, clearance: 0pt,
  rotate(-90deg, reflow: true, block(width: 24.6cm, height: 15.8cm, body)))

= Representações Intermédias <cap:representacoes>

Entre o texto de um programa e as ferramentas que o usam há quatro representações: a árvore do Lark, a árvore de sintaxe abstrata (AST), o grafo de fluxo de controlo (CFG) e o grafo de fluxo de dados (DFG). Cada uma serve uma parte do trabalho.

== Arquitetura <sec:6-1>

#figure(image("../figures/architecture.pdf", width: 100%),
  caption: short-caption([Arquitetura da LiftPlan.], [Do programa aos resultados. A cinzento, as ferramentas que correm estes passos e mostram os resultados; a azul, a análise do programa; a amarelo, os grafos; a verde, as análises estáticas; a roxo, a transformação.]),
) <fig:arquitetura>

A @fig:arquitetura mostra o caminho de um programa, do texto até aos resultados:

- O Lark gera o analisador sintático (`liftplan/parser.py`), do tipo LALR(1), a partir da gramática (@cap:sintaxe). A árvore que ele devolve só serve para construir a AST.
- A AST (`liftplan/ast.py`) é construída pela classe `ToAst`, um `Transformer` do Lark (@sec:6-2).
- A verificação semântica (`liftplan/checker.py`) percorre a AST, assinala os erros (@cap:semantica) e completa-a com os tipos e as declarações (@sec:3-5).
- O CFG (`liftplan/intermediate_representations/control_flow.py`) é construído a partir da AST verificada (@sec:6-3), e o intervalo de volume e o código morto correm sobre ele (@cap:analise).
- O DFG (`liftplan/intermediate_representations/data_flow.py`) é construído a partir do CFG (@sec:6-4), e o aviso de valores nunca usados corre sobre ele (@sec:7-4).
- As ferramentas usam estas representações: a ficha de treino e a exportação para calendário (@cap:transformacao) e o `format` partem da AST, e a linha de comandos e o _Language Server_ (@cap:integracao) mostram os resultados.

Todos os comandos de `python -m liftplan` seguem estes passos pela mesma ordem.

== Árvore de sintaxe abstrata (AST) <sec:6-2>

A árvore do Lark segue a gramática: cada nó é um `Tree(nome da regra, filhos)`, e o código que a usa tem de saber que a condição de um `if` é o primeiro filho, ou que um `do` tem carga se algum filho se chamar `load`. A AST diz o mesmo com campos com nome (`stmt.cond`, `stmt.then`, `perform.load`) e deixa de fora aquilo de que só a sintaxe precisa: palavras reservadas, `;`, chavetas e as camadas de precedência das expressões.

#[
#show figure: set block(breakable: false)  // short table: keep it on one page
#figure(
  table(
    columns: (auto, 1fr),
    align: left,
    table.header([Camada], [Nós]),
    [Programa], [`Program`, `Exercise` e `Attribute`, `Routine`, `Week`, `Day`, `Session`],
    [Instruções], [`VarDecl` (também `const`), `Assign`, `Perform`, `Rest`, `Quantity` (carga ou descanso com a unidade), `If`, `Repeat`, `Circuit`, `Block`],
    [Expressões], [`IntLit`, `FloatLit`, `StrLit`, `BoolLit`, `Name`, `Binary` (`op`, `left`, `right`), `Unary`],
  ),
  caption: [Nós da AST.],
) <tab:ast>

Cada nó guarda a sua posição no ficheiro, para as mensagens de erro, o editor e a exportação (que copia o código de cada sessão, com os comentários). A verificação semântica acrescenta duas anotações: o tipo de cada expressão (`type`) e, em cada nome, atribuição e `do`, a declaração a que se refere (`decl`). As posições e as anotações não contam quando dois nós são comparados, por isso dois excertos de código iguais têm ASTs iguais, mesmo em sítios diferentes do ficheiro.

A @fig:ast mostra a AST da sessão "Leg Day", com o tipo de cada expressão (`python -m liftplan ast examples/leg_day.lp --session "Leg Day" -o leg_day_ast.png`).


// sideways, on the next page after this paragraph (a float: the text keeps going)
#sideways[
  #figure(image("../figures/ast.pdf", width: 100%, height: 13.4cm, fit: "contain"),
    caption: short-caption([AST da sessão "Leg Day".], [AST verificada da sessão "Leg Day" (`examples/leg_day.lp`). A azul, a estrutura do programa; a laranja, as instruções; a verde, as expressões, cada uma com o seu tipo; a cinzento, os blocos e as quantidades (carga ou descanso com a unidade).]),
  ) <fig:ast>
]

O _pretty-printer_ (`pretty`, comando `format`) escreve uma AST de volta como código LiftPlan. As expressões só levam parênteses onde a precedência os exige. Os comentários não fazem parte da AST e perdem-se no `format`.

== Grafo de fluxo de controlo (CFG) <sec:6-3>

O CFG mostra a ordem pela qual as instruções podem correr. O programa corre como um calendário: primeiro as declarações globais, depois cada sessão pela ordem do calendário (semana a semana, de segunda a domingo). Cada sessão tem um nó de entrada e um de saída, e a saída de uma liga à entrada da seguinte, por isso as variáveis globais passam de sessão para sessão.

#figure(
  table(
    columns: (auto, 1fr),
    align: left,
    table.header([Nó], [Representa]),
    [`start`, `end`], [Início e fim do programa],
    [`entry`, `exit`], [Início e fim de uma sessão],
    [`block`], [Instruções seguidas que não mudam o fluxo (`var`, `const`, atribuições, `do`, `rest`)],
    [`branch`], [Um `if`, com as arestas `true` e `false`],
    [`loop`], [O cabeçalho de um `repeat` ou `circuit`, com as arestas `body` (mais uma volta, desenhada como _iterate_) e `exit` (acabou, desenhada como _done_)],
  ),
  caption: [Nós do CFG.],
) <tab:cfg>

As arestas `seq` ligam instruções seguidas, e as `calendar` ligam uma sessão à seguinte. O fim do corpo de um ciclo volta ao cabeçalho por uma *aresta de retorno*. Depois de um `if` não há nó de junção: a instrução seguinte liga-se diretamente às pontas soltas dos dois ramos (ou do ramo `true` e da aresta `false`, se não houver `else`).

Para cada sessão calcula-se o número de nós `N`, de arestas `E`, de decisões (nós `branch` e `loop`) e a complexidade ciclomática `M = E − N + 2`. Na sessão "Leg Day" (@fig:cfg), `N = 16`, `E = 21`, há 6 decisões e `M = 7`: há sete caminhos independentes, um a mais do que o número de decisões. A @tab:cfg-exemplos mostra o tamanho do grafo de cada exemplo válido, para o programa inteiro.


// sideways, on the next page after this paragraph (a float: the text keeps going)
#sideways[
  #figure(image("../figures/cfg.pdf", width: 100%, height: 13.4cm, fit: "contain"),
    caption: short-caption([CFG de `leg_day.lp`.], [CFG de `examples/leg_day.lp` (`python -m liftplan graph examples/leg_day.lp -o leg_day_cfg.png`). As molduras agrupam rotina, semana, dia e sessão; as arestas tracejadas voltam ao cabeçalho de um ciclo.]),
  ) <fig:cfg>
]

#figure(
  table(
    columns: (1fr, auto, auto, auto, auto, auto),
    align: (left, right, right, right, right, right),
    table.header([Exemplo], [Sessões], [`N`], [`E`], [Decisões], [`M`]),
    [`home_workout.lp`], [2], [9], [9], [1], [2],
    [`leg_day.lp`], [1], [19], [24], [6], [7],
    [`all_features.lp`], [5], [29], [33], [5], [6],
    [`gym_split.lp`], [6], [34], [38], [5], [6],
  ),
  caption: short-caption([Tamanho do CFG de cada exemplo válido.], [Tamanho do CFG de cada exemplo válido (`python -m liftplan graph`).]),
) <tab:cfg-exemplos>
]

Os testes do CFG (`tests/test_control_flow.py`) verificam, para todos os exemplos, que `M` é sempre o número de decisões mais um, que todos os nós de uma sessão estão num caminho da entrada à saída, e que as arestas de retorno vão sempre para o cabeçalho de um ciclo. Verificam também a forma do grafo em casos pequenos: instruções seguidas num só bloco, um `if` sem `else` e as declarações globais antes da primeira sessão.

== Grafo de fluxo de dados (DFG) <sec:6-4>

O CFG mostra a ordem das instruções; o DFG mostra de onde vem cada valor. Há uma aresta de uma instrução que dá um valor a uma variável para cada instrução que pode ler esse valor. Se houver um `if` ou um ciclo pelo meio, o valor pode vir de vários sítios, e há uma aresta de cada um.

Para o construir, percorre-se o CFG e guarda-se, em cada ponto, que instrução deu o último valor a cada variável (definições que chegam, _reaching definitions_). Uma nova atribuição substitui a anterior, e onde dois caminhos se encontram ficam as atribuições dos dois. Repete-se até nada mudar, porque um ciclo leva valores de uma volta para a seguinte.


Na @fig:dfg, a carga do agachamento (linha 18) pode vir de quatro sítios: o peso normal (linha 12), o peso mais leve para quem está cansado (linha 15), ou o ajuste feito na volta anterior, para baixo (linha 20) ou para cima (linha 22).


// sideways, on the next page after this paragraph (a float: the text keeps going)
#sideways[
  #figure(image("../figures/dfg.pdf", width: 100%, height: 13.4cm, fit: "contain"),
    caption: short-caption([DFG de `leg_day.lp`.], [DFG de `examples/leg_day.lp` (`python -m liftplan data-flow examples/leg_day.lp -o leg_day_dfg.png`). A branco, as instruções que dão valores; a verde, os exercícios; a amarelo, as decisões; a azul, os valores que o atleta dá durante o treino.]),
  ) <fig:dfg>
]

O DFG tem uma limitação: conta com todos os caminhos do CFG, mesmo os que têm uma condição impossível, por isso pode ter arestas a mais. É a partir dele que se avisa de valores que nada lê (@sec:7-4); uma aresta a mais pode esconder um desses valores, mas nunca inventa um.

== Escolha das representações <sec:6-5>

Cada representação responde a um tipo de pergunta:

- A AST serve para tudo o que depende da estrutura do programa. A verificação semântica segue os âmbitos (blocos dentro de blocos); a ficha de treino escreve cada `if` e cada ciclo como texto, por isso precisa de saber que instruções formam cada ramo e cada corpo; o _pretty-printer_ reescreve o programa.
- O CFG serve para as análises que dependem do fluxo. O intervalo de volume depende de que ramo corre e de quantas voltas dá cada ciclo, e o código morto é, por definição, uma pergunta sobre as arestas que nunca podem ser seguidas. As duas são análises de fluxo de dados para a frente sobre o CFG (@cap:analise).
- O DFG serve para perguntas sobre os valores, como "de onde vem a carga deste exercício?". A AST só liga cada variável à sua declaração, e não à atribuição que lhe deu o valor. O aviso de valores nunca usados (@sec:7-4) é a mesma pergunta ao contrário: uma instrução que dá um valor e de onde não sai nenhuma aresta. O intervalo de volume e o código morto não usam o DFG, porque ele não guarda as condições nem o número de voltas dos ciclos, de que precisam.
- Não há grafo de dependências do programa (PDG). Juntaria as dependências de dados às de controlo, mas nenhuma das ferramentas precisa das duas ao mesmo tempo.

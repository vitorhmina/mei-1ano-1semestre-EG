#import "util.typ": listing, snippet

= Especificação Lexical e Sintática <cap:sintaxe>

Este capítulo define as palavras e símbolos da LiftPlan (estrutura lexical) e as regras que dizem como se combinam num programa (gramática). A gramática está escrita em Lark e é analisada com LALR(1): o analisador lê o programa da esquerda para a direita, decide cada passo olhando só para o símbolo seguinte e nunca volta atrás.

== Estrutura lexical <sec:2-1>

A @tab:tokens mostra os tipos de elementos que a linguagem reconhece.

#figure(
  table(
    columns: (auto, 1fr),
    align: left,
    table.header([Elemento], [Padrão]),
    [Palavra-chave], [`program var const int float bool string exercise routine week session do sets reps load rpe rest if else repeat times circuit rounds and or not true false`],
    [`ID`], [`[A-Za-z_][A-Za-z0-9_]*`],
    [`DAY`], [`monday tuesday wednesday thursday friday saturday sunday`],
    [`UNIT`], [`kg lb s min` (só depois do valor de `load` ou `rest`)],
    [`INT`], [`[0-9]+`],
    [`FLOAT`], [`[0-9]+\.[0-9]+`],
    [`STRING`], [`"[^"\n]*"`],
    [Operadores], [`== != <= >= < > + - * / =`],
    [Pontuação], [`{ } ( ) ; : ,`],
    [Comentários e espaços], [`//` até ao fim da linha, espaços e quebras de linha (ignorados)],
  ),
  caption: [Elementos lexicais da LiftPlan.],
) <tab:tokens>

Na estrutura lexical, as principais decisões são estas:

- As 28 palavras-chave são reservadas. `last_rpe` e `fatigue` não são: são nomes predefinidos.
- `80.0` é lido como um só número decimal. Não existem `.5` nem `5.`, e os números negativos usam o operador `-`.
- Os dias (`monday`, ...) só contam como dias no início de um bloco de dia. Noutros sítios são nomes normais.
- Escreve-se `sets 4 reps 8` em vez de `4 x 8`, porque `x` podia confundir-se com um nome.

== Gramática <sec:2-2>

A @lst:gram-prog define a estrutura do programa e das instruções, e a @lst:gram-expr as expressões. Em Lark, `?regra` não cria um nó quando tem um só filho, e `-> nome` dá um nome a uma alternativa.

#listing([Estrutura do programa e instruções.], size: 8.5pt, lbl: "lst:gram-prog")[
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
]

#listing([Expressões, com a precedência definida por camadas.], size: 8.5pt, lbl: "lst:gram-expr")[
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
]

Os terminais com nome (`EQ`, `PLUS`, `T_INT`, ...) são definidos pelo seu símbolo, por exemplo `EQ: "=="`. As unidades são um só terminal, `UNIT: "kg" | "lb" | "s" | "min"`.

== Decisões de desenho <sec:2-3>

A ordem das operações (@tab:prec) está definida na própria gramática, por camadas: quanto mais abaixo, mais cedo a operação é calculada. Assim, `1 + 2 * 3` dá `1 + (2 * 3)`. As comparações não podem ser encadeadas: `a < b < c` é um erro.

#figure(
  table(
    columns: (auto, auto, auto, 1fr),
    align: left,
    table.header([Nível], [Operadores], [Associatividade], [Regra]),
    [1], [`or`], [À esquerda], [`or_e`],
    [2], [`and`], [À esquerda], [`and_e`],
    [3], [`not`], [Prefixo], [`not_e`],
    [4], [`== != <= >= < >`], [Sem encadeamento], [`rel_e`],
    [5], [`+ -`], [À esquerda], [`add_e`],
    [6], [`* /`], [À esquerda], [`mul_e`],
    [7], [`-` (unário)], [Prefixo], [`unary_e`],
  ),
  caption: [Ordem das operações, da menos prioritária para a mais prioritária.],
) <tab:prec>

A gramática segue ainda outras decisões:

- As chavetas são obrigatórias, por isso cada `else` pertence sempre ao `if` anterior, sem ambiguidade.
- Há uma estrutura mínima: uma rotina tem pelo menos uma semana, uma semana pelo menos um dia, um dia pelo menos uma sessão e um exercício pelo menos um atributo.
- O dia é um nível próprio (`monday { ... }`), que espelha um calendário e permite várias sessões no mesmo dia.
- A gramática só define a forma. Declarações, tipos, ordem das semanas, dias e sessões repetidos e a escala do RPE são verificados à parte (@cap:semantica).

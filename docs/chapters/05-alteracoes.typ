#import "util.typ": listing, snippet

= Alterações à Linguagem <cap:alteracoes>

Na Parte II, a linguagem foi melhorada para resolver algumas das limitações da @sec:4-3. Os programas da Parte I continuam válidos, desde que os atributos dos exercícios usem as chaves e os valores da @sec:5-2.

== Unidades <sec:5-1>

A carga e o descanso podem ter unidade: `load 100 kg`, `load 225 lb`, `rest 90 s`, `rest 2 min`. Sem unidade, assume-se `kg` e `s`, como na Parte I.

#snippet(size: 8.5pt)[
```text
load: "load" expr UNIT?
rest: "rest" expr UNIT? ";"
UNIT: "kg" | "lb" | "s" | "min"
```
]

As unidades seguem quatro decisões:

- A unidade aplica-se à expressão inteira: em `load squat_1rm * 0.75 kg` é o resultado que está em kg. Assim as unidades não entram no sistema de tipos e as expressões ficam iguais.
- Uma unidade errada é um erro semântico. A gramática aceita qualquer unidade depois de qualquer valor. É a verificação semântica que exige uma unidade de massa na carga e uma de tempo no descanso, com uma mensagem clara (`rest needs a time unit (s, min), not kg`) em vez de um erro de sintaxe.
- As unidades não são palavras reservadas. O Lark usa um analisador léxico contextual: só aceita `UNIT` onde a gramática o espera, logo a seguir ao valor de `load` ou `rest`. Noutros sítios, `s`, `min`, `kg` e `lb` continuam a ser nomes válidos.
- O volume é sempre em kg, e as cargas em `lb` são convertidas (1 lb = 0,45359237 kg). Nos descansos, 1 min = 60 s; por agora, a duração do descanso ainda não entra em nenhuma métrica.

Na gramática de atributos (`liftplan/attribute_grammar.lark`), um novo não-terminal `unitopt` sintetiza a unidade (`unit`), e `loadopt` e `rest` verificam-na:

#snippet(size: 7.9pt)[
```text
loadopt : "load" expr unitopt
ER { loadopt.cv    = expr.cv * factor(MASS, unitopt.unit)
                     if expr.cv is not None and numeric(expr.type) else None;
     loadopt.valid = expr.valid and numeric(expr.type)
                     and (unitopt.unit is None or unitopt.unit in MASS); }

rest : "rest" expr unitopt ";"
ER { rest.valid = expr.valid and numeric(expr.type)
                  and (unitopt.unit is None or unitopt.unit in TIME); }
```
]

== Atributos dos exercícios <sec:5-2>

Na Parte I, um exercício aceitava qualquer chave com qualquer texto, por isso um erro como `catgory: "chest"` passava despercebido. Agora as chaves e os valores são verificados:

#[
#show figure: set block(breakable: false)  // short table: keep it on one page
#figure(
  table(
    columns: (auto, 1fr),
    align: left,
    table.header([Chave], [Valores aceites]),
    [`category`], [`chest`, `back`, `shoulders`, `arms`, `legs`, `core`, `full body`],
    [`muscle`], [`chest`, `lats`, `upper back`, `lower back`, `traps`, `shoulders`, `biceps`, `triceps`, `forearms`, `abs`, `obliques`, `quads`, `hamstrings`, `glutes`, `calves`],
    [`equipment`], [qualquer texto],
  ),
  caption: [Chaves dos exercícios e valores aceites.],
) <tab:chaves>
]

Por exemplo, estas declarações:

#snippet(size: 8.5pt)[
```text
program P {
    exercise Squat { category: "legs", equpment: "barbell" }
    exercise Row   { category: "back" }
    exercise Lunge { category: "legz" }
    exercise Plank { category: "core", category: "abs" }
    ...
```
]

dão estes erros (num ficheiro `attrs.lp`, com a linha e a coluna de cada um):

#snippet(size: 8.5pt)[
```text
attrs.lp:2:40: unknown attribute 'equpment' (did you mean 'equipment'?)
attrs.lp:4:32: 'legz' is not a valid category (did you mean 'legs'?)
attrs.lp:5:40: attribute 'category' given twice
attrs.lp:5:50: 'abs' is not a valid category
```
]

A verificação dos atributos segue quatro decisões:

- O equipamento é texto livre, porque há demasiados tipos de equipamento (barra, halteres, máquinas, elásticos, barra de porta, ...) para uma lista fixa ser útil, e uma lista curta deixaria de fora equipamento que existe.
- Nenhuma chave é obrigatória, por isso os programas da Parte I continuam válidos, desde que usem valores da lista.
- A gramática não muda. As chaves continuam a ser `ID` e os valores expressões; a verificação é semântica, para dar mensagens claras com uma sugestão (`did you mean ...?`) em vez de um erro de sintaxe.
- Só se verifica um valor conhecido. Um texto literal ou uma constante é verificado; uma variável só tem valor durante a execução, por isso é aceite. Para isso, um texto literal passa a ter valor constante (`cv`), tal como os números.

Na gramática de atributos, `attr` sintetiza a sua chave (`key`) e `attrs` o conjunto das chaves já vistas (`keys`), o que permite detetar chaves repetidas:

#snippet(size: 8.5pt)[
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
]

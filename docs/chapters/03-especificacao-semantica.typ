#import "util.typ": listing, snippet

= Especificação Semântica <cap:semantica>

A gramática do @cap:sintaxe só verifica a *forma* de um programa. Não sabe, por exemplo, se um exercício foi declarado ou se um número é válido. Este capítulo lista essas verificações e define-as com uma gramática de atributos.

== Propriedades semânticas <sec:3-1>

#figure(
  table(
    columns: (auto, 1fr),
    align: left,
    table.header([Grupo], [Propriedade]),
    [Nomes], [Um nome tem de ser declarado antes de ser usado.],
    [], [Um nome não pode ser declarado duas vezes no mesmo bloco. Num bloco interior pode repetir-se um nome de fora.],
    [], [Só variáveis podem receber um novo valor. `do` só aceita exercícios, e um exercício não é um valor.],
    [Tipos], [O valor inicial ou atribuído tem o tipo da variável (um `int` serve onde se espera um `float`).],
    [], [`sets` e `reps` são inteiros; `load`, `rpe` e `rest` são números.],
    [], [A condição de um `if` é `bool`; o número de repetições de `repeat` e `circuit` é inteiro.],
    [], [Contas só com números, `and`/`or`/`not` só com `bool`, atributos de exercício são texto.],
    [], [`<`, `<=`, `>`, `>=` exigem números; `==` e `!=` aceitam também dois valores do mesmo tipo.],
    [Unidades], [A carga só aceita unidades de massa (`kg`, `lb`) e o descanso só unidades de tempo (`s`, `min`).],
    [Valores], [Não se divide por uma constante igual a zero. Um `rpe` conhecido está entre 1 e 10.],
    [Estrutura], [As semanas são numeradas 1, 2, 3, ... por ordem.],
    [], [Cada dia aparece no máximo uma vez por semana; os nomes das sessões de um dia são diferentes.],
    [Exercícios], [Um exercício só aceita as chaves `category`, `muscle` e `equipment`, cada uma no máximo uma vez; `category` e `muscle` só aceitam valores de uma lista (@sec:5-2).],
    [Métrica], [Volume garantido de cada sessão e do programa (@sec:3-4).],
  ),
  caption: [Propriedades semânticas que a sintaxe não decide.],
) <tab:props>

== Gramática de atributos <sec:3-2>

Uma gramática de atributos acrescenta informação aos nós da árvore. Os atributos *herdados* descem do pai para os filhos (por exemplo, os nomes já declarados); os *sintetizados* sobem dos filhos para o pai (por exemplo, o tipo de uma expressão).

A gramática usa estes atributos:

- `env`: lista dos nomes declarados e respetivos tipos. Cada bloco `{ ... }` cria uma lista nova. `env_in` é o ambiente à entrada e `env_out` à saída.
- `type`: tipo de uma expressão. O tipo `error` marca expressões com erro e é aceite em qualquer lugar, para não repetir erros.
- `cv`: valor de uma expressão, se já for conhecido antes de executar. Só existe quando a expressão usa apenas literais e constantes.
- `valid`: a parte do programa está correta.
- `vol`: volume de treino (@sec:3-4).

#figure(
  table(
    columns: (1fr, auto, auto),
    align: left,
    table.header([Símbolos], [Herdados], [Sintetizados]),
    [`start`], [], [`valid`, `vol`],
    [`decls`, `decl`, `var_decl`, `const_decl`, `exercise_decl`, `stmts`, `stmt`], [`env_in`], [`env_out`, `valid`, `vol`],
    [`routine_decl`], [`env_in`], [`valid`, `vol`],
    [`weeks`], [`env_in`], [`count`, `valid`, `vol`],
    [`week`], [`env_in`, `expected`], [`valid`, `vol`],
    [`days`], [`env_in`], [`names`, `valid`, `vol`],
    [`day`], [`env_in`, `seen`], [`name`, `valid`, `vol`],
    [`sessions`], [`env_in`], [`names`, `valid`, `vol`],
    [`session`], [`env_in`, `seen`], [`name`, `valid`, `vol`],
    [`block`, `assign`, `perform`, `rest`, `if_stmt`, `repeat`, `circuit`], [`env_in`], [`valid`, `vol`],
    [`loadopt`, `rpeopt`], [`env_in`], [`cv`, `valid`],
    [`expr`, ..., `atom`], [`env_in`], [`type`, `cv`, `valid`],
  ),
  caption: [Atributos de cada símbolo.],
) <tab:attrs>

`count`, `expected`, `names` e `seen` servem para contar semanas e detetar dias e sessões repetidos.

As regras usam funções auxiliares com nomes descritivos: `declared` e `declared_here` (o nome existe?), `type_of`, `kind_of` e `cv_of` (tipo, papel e valor de um nome), `compat`, `numeric`, `integer`, `boolean` e `comparable` (verificam tipos), `arith` (tipo de uma conta) e `fold` (calcula uma conta se os operandos forem conhecidos).

Cada regra tem as equações em `ER { ... }`. Quando um símbolo aparece várias vezes, `[1]` é o da esquerda e `[2]`, `[3]`, ... os da direita. As regras que só copiam atributos foram omitidas. A especificação completa de `valid` está em `liftplan/attribute_grammar.lark`.

#listing([Atributos: declarações e instruções (excerto).], size: 8.3pt, lbl: "lst:ag-decl")[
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
]

#listing([Atributos: semanas, dias, sessões e expressões (excerto).], size: 7.6pt, lbl: "lst:ag-expr")[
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
]

== Ordem de cálculo <sec:3-3>

Os atributos herdados só dependem do pai e dos irmãos à _esquerda_ (a semana 2 só precisa de saber quantas semanas vieram antes). Uma gramática assim chama-se *L-atribuída*, e todos os atributos podem ser calculados numa só passagem pela árvore, da esquerda para a direita.

Por exemplo, num bloco com `const a : int = 2; var b : float = a * 1.5;`, o cálculo é este:

1. O bloco cria um ambiente novo e passa-o a `const a`.
2. `const a` acrescenta `a` (tipo `int`, valor 2).
3. Em `var b`, a expressão `a * 1.5` tem tipo `float` e valor `3.0`.
4. `var b` acrescenta `b` _sem_ valor conhecido, porque uma variável pode mudar.

== Volume garantido <sec:3-4>

O `vol` calcula o volume de treino. O volume de um `do` é `sets * reps * load`, com a carga em kg (`lb` é convertido, 1 lb = 0,45359237 kg; sem `load`, usa-se 1). Conta só o que se sabe antes de executar, por isso é um *mínimo garantido*: valores que dependem de variáveis ou de `last_rpe` não entram. As suas equações estão aqui e em `liftplan/checker.py`, mas não em `liftplan/attribute_grammar.lark`.

#listing([Equações de `vol` (excerto).], size: 8.3pt, lbl: "lst:ag-vol")[
```text
perform.vol  = expr[1].cv * expr[2].cv * loadopt.cv
               if None not in (expr[1].cv, expr[2].cv, loadopt.cv) else 0
assign.vol = 0;  rest.vol = 0;  var_decl.vol = 0;  const_decl.vol = 0
if_stmt.vol  = 0                                // if sem else
if_stmt.vol  = min(block[1].vol, block[2].vol)  // if com else: o menor dos ramos
repeat.vol   = expr.cv * block.vol if integer(expr.type) and expr.cv is not None else 0
stmts[1].vol = stmts[2].vol + stmt.vol          // soma das instruções
```
]

Sessões, dias, semanas e o programa somam os volumes das suas partes.

== Implementação <sec:3-5>

A gramática de atributos foi implementada em Python (`liftplan/checker.py`). Na Parte II, a verificação passou a percorrer a árvore de sintaxe abstrata (AST, `liftplan/ast.py`) em vez da árvore do Lark, uma vez, com uma função por tipo de nó:

- O ambiente é uma pilha: `push` ao entrar num bloco, `pop` ao sair.
- `type` e `cv` são o resultado da função de cada expressão, e `vol` o das instruções.
- Em vez de `valid`, guarda uma lista de erros com a posição de cada um (linha e coluna), o que mostra vários erros de uma vez.
- A verificação completa a AST: cada expressão fica com o seu tipo (`type`), e cada nome, atribuição e `do` fica ligado à declaração a que se refere (`decl`), segundo as regras de âmbito (uma variável local esconde a global com o mesmo nome). As ferramentas seguintes usam estas ligações em vez de procurarem os nomes outra vez.

A nova versão dá os mesmos erros, nas mesmas posições, que a anterior sobre a árvore do Lark; isso foi comparado nos exemplos e em programas com cada tipo de erro. A comparação encontrou um erro antigo: `rpe "hard"` fazia a verificação falhar em vez de dar um erro, e agora dá `rpe must be numeric`. Os exemplos com todos os erros semânticos encontraram outro semelhante, `load "heavy"`, também corrigido.

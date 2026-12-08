#import "util.typ": listing, snippet

= Qualidade da Linguagem e da Gramática <cap:qualidade>

== Qualidade da linguagem <sec:4-1>

#figure(
  table(
    columns: (auto, 1fr),
    align: left,
    table.header([Propriedade], [Avaliação]),
    [Adequação ao domínio], [Boa. As palavras da linguagem (`exercise`, `session`, `sets`, `reps`, `load`, `rpe`, `rest`) vêm do treino de força, e cargas e descansos têm unidades (`kg`, `lb`, `s`, `min`).],
    [Legibilidade], [Boa. Uma prescrição lê-se quase como uma frase (`do Squat sets 4 reps 5 load 100 kg rpe 7;`). Há chavetas, palavras-chave claras e comentários `//`.],
    [Facilidade de escrita], [Razoável. Constantes, `repeat` e `circuit` evitam repetição, mas não se pode reutilizar uma sessão noutra semana.],
    [Simplicidade], [Boa. Só há quatro tipos e 28 palavras-chave. Uma expressão pode ser usada em qualquer sítio que peça um valor.],
    [Fiabilidade], [Boa. A verificação deteta erros de nomes, tipos, valores e estrutura (@tab:props) e indica a linha de cada um.],
    [Expressividade], [Moderada, de propósito. O número de voltas de cada ciclo é conhecido quando o ciclo começa, por isso o programa termina sempre. Não há listas nem funções.],
  ),
  caption: [Avaliação da qualidade da linguagem.],
) <tab:qual-ling>

== Qualidade da gramática <sec:4-2>

#figure(
  table(
    columns: (auto, 1fr),
    align: left,
    table.header([Propriedade], [Avaliação]),
    [Sem ambiguidade], [Cada programa tem uma só leitura possível. A precedência dos operadores está definida na gramática (@tab:prec) e as chavetas obrigatórias evitam dúvidas sobre a que `if` pertence um `else`. O Lark aceitou a gramática sem conflitos.],
    [Análise simples], [O programa é lido da esquerda para a direita, sem voltar atrás. Cada instrução começa por uma palavra-chave própria (ou por um nome seguido de `=`), por isso é sempre claro qual é.],
    [Precedência], [Correta: `1 + 2 * 3` é lido como `1 + (2 * 3)` e `a - b - c` como `(a - b) - c`.],
    [Sem repetições], [`var_decl` e `const_decl` são usadas em dois sítios, e `repeat` e `circuit` partilham a mesma forma.],
    [Modularidade], [Três partes separadas: estrutura, instruções e expressões. Acrescentar um operador só mexe nas expressões.],
    [Sintaxe e semântica separadas], [A gramática só define a forma. Declarações, tipos e repetições de dias ou sessões são verificados à parte (@cap:semantica), o que a mantém pequena.],
    [Palavras-chave], [Reservadas sem afetar nomes parecidos: `reps_base` é um nome válido. As unidades nem são reservadas: `s` ou `min` só são unidades logo a seguir ao valor de `load` ou `rest`, e noutros sítios são nomes normais.],
  ),
  caption: [Avaliação da qualidade da gramática.],
) <tab:qual-gram>

== Limitações <sec:4-3>

Na Parte I havia três limitações:

- Não se podem reutilizar sessões. Continua assim.
- As chaves dos atributos de `exercise` não eram verificadas. Agora são (@sec:5-2).
- O volume era só um mínimo, porque ignorava os valores conhecidos apenas na execução. Agora há também um intervalo com o mínimo e o máximo (@sec:7-1).

#import "util.typ": listing, snippet

= Transformação <cap:transformacao>

== Exportação para calendário (iCalendar) <sec:8-1>

A exportação converte um programa LiftPlan num ficheiro *iCalendar* (`.ics`, RFC 5545), o formato que o Google Calendar, o Apple Calendar e o Outlook importam. Um plano de treino é usado no dia a dia, e o sítio natural para o consultar é o calendário do telemóvel. Cada sessão passa a ser um evento no seu dia, com a ficha de treino na descrição.

O comando `export` usa o código de `liftplan/calendar_export/` e constrói cada evento assim:

- A data parte de `--start`, que indica a semana 1 (se não for segunda-feira, passa para a segunda-feira seguinte). A sessão da semana `w` no dia `d` fica em `início + 7(w − 1) + d` dias, com `d` igual a 0 à segunda-feira e 6 ao domingo. As rotinas sucedem-se: uma rotina começa na segunda-feira a seguir à última semana da anterior. É a mesma ordem do calendário que o CFG usa.
- Por omissão, os eventos são de dia inteiro. Com `--time 18:00 --duration 75`, ficam com hora, e as sessões do mesmo dia ficam seguidas. O `UID` de cada evento é estável (programa, rotina, semana, dia, sessão), por isso importar de novo atualiza os eventos em vez de os duplicar.
- O título é o nome da sessão e a semana (`Legs & Shoulders (week 1)`). O nome da rotina só aparece quando o programa tem várias.
- A descrição é uma ficha de treino, escrita como um treinador a escreveria (`liftplan/calendar_export/training_sheet.py`). Quem treina não é um computador: quer uma lista de exercícios para seguir, não condições e ciclos para processar.
  - Os números são os de um dia normal: o atleta sente-se bem (cansaço 5 em 10) e cada série corre como planeado (o RPE pedido, ou 8). O programa é executado com esses valores, com a análise de volume da @sec:7-1, e cada exercício e descanso é escrito à medida que corre. As variáveis dão lugar aos números que guardam. Um `repeat` é escrito volta a volta, cada uma com o seu peso; um `circuit` com as rondas todas iguais é escrito uma só vez, por baixo de `2 rounds of:`.
  - As decisões do dia ficam como notas sobre o que fazer de diferente. Só o atleta sabe, no dia, como se sente (`fatigue`) e como correu uma série (`last_rpe`), por isso um `if` sobre esses valores segue o caminho do dia normal, e o outro caminho fica como nota: `If you're feeling tired today (more than 7 out of 10), skip these:`. Uma variável `bool` definida a partir deles (`var tired : bool = fatigue > 7;`) é escrita como essa condição.
  - A ficha não usa jargão: o RPE é explicado pelas repetições que ficam por fazer (`leave about 2 reps in the tank`; `the last set felt easy (3 or more reps left)`), e o cansaço como uma nota de 0 a 10.
  - Séries iguais seguidas ficam numa linha: `Calf Raise: 2 × 15 @ 40 kg, 30 s rest between sets`. Um ciclo de uma só série com uma nota lá dentro fica como séries de um exercício, com a nota sobre o que fazer depois de cada série.
  - Um `if` que vai sempre pelo mesmo lado dá lugar ao ramo que corre; um ramo que nunca corre (e um `repeat 0 times`) não aparece.
  - Quando uma nota anterior pode ter mudado um peso, a ficha di-lo: `Bench Press: 4 × 8 @ 60 kg (62.5 kg if you went up last time; ...)`, na semana 2. O intervalo vem da análise de volume normal.
  - No fim vem o volume da sessão num dia normal (`Total volume: 3,782 kg`), ou o total de repetições se a sessão for só de peso corporal.

#listing([Descrição do evento "Back & Biceps" da semana 1 (`examples/gym_split.lp`), uma sessão sem decisões.], size: 8.5pt, lbl: "lst:ficha")[
```text
Lat Pulldown: 4 × 10 @ 50 kg
Rest 90 s
Seated Row: 3 × 10 @ 45 kg
Rest 90 s
Bicep Curl: 3 × 12 @ 12 kg

Total volume: 3,782 kg
```
]

#listing([Descrição do evento "Leg Day" (`examples/leg_day.lp`), com decisões que o atleta toma no dia.], size: 8pt, lbl: "lst:ficha-notas")[
```text
If you're feeling tired today (more than 7 out of 10): use 80 kg as your squat weight instead
Squat: 3 × 8 @ 100, 102.5 and 105 kg, 2 min rest between sets (leave about 2 reps in the tank)
   If a set was too hard (you couldn't have done another rep), take 5 kg off your squat weight for the next set instead
If you're feeling tired today (more than 7 out of 10), skip these:
   2 rounds of:
      Walking Lunge: 10 reps @ 10 kg
      Calf Raise: 2 × 15 @ 40 kg, 30 s rest between sets

Total volume: 5,060 kg
```
]

A exportação mantém o significado do programa, e os testes mostram-no. Além da ficha legível, o calendário guarda o próprio programa em propriedades `X-LIFTPLAN-*`, que o RFC 5545 permite e que as aplicações ignoram: o nome do programa, a data de início, as declarações globais e de exercícios (com a sua posição entre as rotinas) e, em cada evento, a rotina, o nome da sessão e o código da sessão. A função inversa, `from_ics` (comando `from-ics`), reconstrói um programa LiftPlan a partir do calendário. A *semana e o dia de cada sessão vêm da data do evento*, e não de uma cópia, por isso a reconstrução também verifica as datas. Os testes (`tests/test_calendar_export.py`) mostram, para todos os exemplos, com eventos de dia inteiro e com hora:

1. o programa reconstruído passa na verificação semântica;
2. tem a mesma AST que o original (comparada sem as posições), pela ordem de execução: declarações e sessões pela ordem do calendário, com rotina, semana, dia, nome e bloco, e ainda o catálogo de exercícios;
3. tem os mesmos intervalos de volume por sessão.

A ficha de treino tem testes próprios (o texto exato das sessões da @lst:ficha e da @lst:ficha-notas, ramos mortos omitidos, ciclos escritos volta a volta ou como circuito, séries iguais numa linha e as duas formas de uma escolha entre exercícios), e o ficheiro é validado contra o formato: linhas com CRLF e no máximo 75 octetos (dobradas sem partir caracteres UTF-8), texto escapado, `UID` únicos e as propriedades obrigatórias em cada evento.

A exportação tem estas limitações:

- As horas são "flutuantes" (sem fuso horário): a aplicação usa o fuso do calendário. A duração é fixa (`--duration`), e não estimada a partir das séries e dos descansos.
- O que depende de `last_rpe` e `fatigue` só se sabe durante o treino, por isso fica como instrução condicional e não como valor.
- A reconstrução só funciona com o ficheiro gerado por `export`. As aplicações de calendário descartam as propriedades `X-LIFTPLAN-*` quando exportam de novo.

== Remoção do código morto <sec:8-2>

A remoção do código morto reescreve um programa sem as partes que nunca correm. É uma transformação guiada pela análise da @sec:7-2: como essa análise nunca dá um aviso falso, tirar o que ela encontra não muda nenhuma execução, e o programa que fica tem os mesmos intervalos de volume. O comando `remove-dead-code` aplica-a a um ficheiro inteiro (`python -m liftplan remove-dead-code examples/dead_code.lp -o limpo.lp`), e no editor cada aviso de código morto tem a mesma correção na lâmpada.

Cada caso tem a sua regra (`liftplan/analysis/dead_code.py`):

- um `if` que nunca corre, ou um `repeat` ou `circuit` com 0 voltas, desaparece;
- um `if` com um ramo morto é substituído pelo ramo que corre, com as suas instruções um nível de indentação para fora.

No rascunho `examples/dead_code.lp` (@sec:7-2), a sessão fica só com a série que corre:

#snippet(size: 8.5pt)[
```text
session "Legs" {
    do Squat sets 5 reps 5 load 100 kg;
}
```
]

A transformação muda o texto e não a AST. Passar pela AST e pelo _pretty-printer_ (o comando `format`) perderia todos os comentários do ficheiro; assim, só mudam as linhas do código morto, e o resto fica como foi escrito, comentários incluídos. Os casos podem estar uns dentro dos outros (um `if` morto dentro do `else` que fica), por isso remove-se um de cada vez, sempre o último do ficheiro, e a análise corre de novo antes do seguinte. Remover código morto não cria código morto novo, porque a parte do programa que corre não muda, por isso o processo termina.

Os testes (`tests/test_dead_code.py`) verificam, para cada caso, que o resultado é válido, que já não tem código morto e que tem os mesmos intervalos de volume que o original. Verificam também que um programa sem código morto fica igual, que os comentários do ramo que fica se mantêm e que os ficheiros com fins de linha do Windows funcionam.

A remoção tem estas limitações:

- Um caso que partilha a linha com outra instrução fica onde está, com um aviso, porque cortar só parte de uma linha poderia deixar o texto num estado estranho.
- Um ramo que declara variáveis também fica: ao sair do seu bloco, essas declarações passariam para o bloco de fora, onde o nome pode já existir.
- Depois de remover o código morto, uma constante que só era usada nele passa a ser um valor nunca usado (@sec:7-4). No exemplo, é o caso de `deload`.

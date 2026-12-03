# LiftPlan — Parte II: o que falta fazer

**Entrega:** 14 de janeiro (via GitHub) · **Apresentação:** 15 de janeiro (10 min + demo)

Legenda: ⭐ escolhido (a fazer) · *(opcional)* só se houver tempo

**Estado:** as quatro tarefas do enunciado estão feitas e descritas no relatório (Capítulos 5–9). Falta a apresentação (Secção 5).

---

## 0. Melhorias da Fase 1 (permitidas pelo professor)

**Linguagem**
- [x] ⭐ Unidades nas cargas e descansos (`load 100 kg`, `rest 90 s`, `rest 2 min`) e verificação de unidades erradas (limitação 4.3)
- [x] ⭐ Validar as chaves dos atributos de `exercise` (`category`, `equipment`, `muscle`) e os valores permitidos (limitação 4.3; `equipment` fica texto livre)
- [x] ⭐ Volume como intervalo [mín, máx] em vez de só mínimo (limitação 4.3, feito no ponto 2)
- [ ] *(opcional)* Sessões reutilizáveis: `template Push(load: float) { ... }` + `use Push(80.0);` (limitação 4.3; mexe em âmbitos e na gramática de atributos)
- [ ] *(opcional)* Intervalos de repetições `reps 8..12`
- [ ] *(opcional)* Cargas em percentagem `load 75% of squat_1rm`
- [ ] *(opcional)* Progressão entre semanas: `week 1..4 { ... }` + variável `week`

**Implementação**
- [x] Organizar em pacote `liftplan/` (subpacotes `flow_graph`, `analysis`, `calendar_export`; a linguagem diretamente em `liftplan/`; `editor/` com a extensão do VS Code), `.gitignore`
- [x] ⭐ AST próprio (dataclasses criadas por um `Transformer` do Lark) usado por todas as ferramentas, com tipos e símbolos resolvidos
  - [x] Etapa 1: `liftplan/ast.py`, `Transformer` e pretty-printer (`format`), com testes de ida e volta
  - [x] Etapa 2: verificação semântica sobre o AST (tipos e declarações)
  - [x] Etapa 3: CFG, fluxo de dados, análises, ficha de treino e editor sobre o AST
  - [x] Etapa 4: `.ics`, CLI e API sobre o AST; a árvore do Lark só até ao `to_ast`
  - [x] Etapa 5: secção do relatório com o diagrama da arquitetura (Capítulo 6)
- [x] Erros de sintaxe legíveis no CLI (ficheiro:linha:coluna + contexto, sem traceback do Lark)
- [ ] Erros semânticos também com coluna (a extensão já sublinha a posição exata; o CLI só mostra a linha)
- [x] ⭐ Testes `pytest` (182): exemplos válidos, um programa inválido com todos os erros, unidades, atributos, AST, checker, análises, exportação e editor
- [x] ⭐ Atualizar gramática, gramática de atributos e relatório com estas alterações (Capítulo 5)

---

## 1. Representações intermédias

- [x] ⭐ Grafo de fluxo de controlo (CFG) por sessão
  - [x] Nós: blocos básicos, decisões (`if`), cabeçalhos de ciclo (`repeat`, `circuit`), entrada/saída
  - [x] Arestas: sequência, `true`/`false`, entrada no ciclo, aresta de retorno, saída do ciclo
  - [x] `if` sem `else` com aresta `false` direta para a junção
  - [x] Ligação das sessões pela ordem do calendário (rotina → semana → dia → sessão)
  - [x] Exportação em DOT (Graphviz)
  - [x] Métricas: nº de nós, arestas, decisões, complexidade ciclomática `M = E − N + 2`
- [x] ⭐ Exemplo `.lp` que exercite `if` sem `else`, `if` dentro de ciclo e ciclos aninhados
- [x] ⭐ Fluxo de dados: as ligações uso → declaração (`decl`) ficam no AST e a análise de fluxo de dados corre sobre o CFG (Secções 6.4 e 7.1)
- [ ] *(opcional)* Grafo de calendário: semanas → dias → sessões, com volume e intensidade por nó
- [x] ⭐ Explicar no relatório como cada representação mostra a estrutura e o fluxo de controlo, e justificar as escolhas (Capítulo 6)

---

## 2. Análise estática (pelo menos uma)

- [x] ⭐ **Principal:** intervalo de volume [mín, máx] por sessão, semana e programa, sobre todos os caminhos do CFG
- [x] ⭐ **Secundária:** código morto (condição `if` sempre igual, `repeat 0 times`)
- [ ] *(opcional, primeiro extra)* Sobrecarga/progressão: aumento semanal de volume > ~10%, falta de semana de deload
- [ ] *(opcional)* Análise de intervalos: carga que pode ficar ≤ 0, RPE que pode sair de 1–10
- [ ] *(opcional)* Variáveis possivelmente não inicializadas
- [ ] *(opcional)* Equilíbrio de volume por categoria/grupo muscular (inferior/superior, push/pull), depende da validação dos atributos de `exercise`
- [x] ⭐ Para cada análise, no relatório: propósito, abordagem, pressupostos, resultados em exemplos e limitações (Capítulo 7)

---

## 3. Transformações (pelo menos uma)

- [x] ⭐ Exportação para calendário iCalendar (`.ics`): uma sessão = um evento, com a ficha de treino na descrição (Google Calendar, Outlook, Apple)
  - [x] Evidência: `from-ics` reconstrói o programa a partir das datas dos eventos; mesma árvore e mesmos intervalos de volume; testes
- [ ] *(opcional)* Desenrolar `repeat`/`circuit` + constant folding → sessão "plana" (`.lp` → `.lp`)
- [ ] *(opcional)* Folha de treino por semana em Markdown / HTML (reutiliza a ficha da exportação)
- [ ] *(opcional)* Estimar a duração de cada sessão (séries + descansos) em vez de `--duration` fixo
- [ ] *(opcional)* Geração automática de semana de deload (−40% volume a cada N semanas), de `.lp` para `.lp`
- [x] *(opcional)* Pretty-printer/formatador (`format`): `format(format(x)) == format(x)` e o AST mantém-se igual
- [ ] *(opcional)* Tradução para Python que simula o plano com valores dados de `last_rpe`/`fatigue`
- [x] ⭐ Explicar no relatório o propósito, a abordagem e a evidência de que o significado é preservado (Secção 8.1)

---

## 4. Front-end e integração

- [x] CLI base: `python -m liftplan check ficheiro.lp`
- [x] Comando `graph` (ou `cfg`): `python -m liftplan graph ficheiro.lp -o out/x.dot`
- [x] Comandos `volume`, `dead-code` e `analyze` (as duas análises)
- [x] Comandos `export` e `from-ics` (calendário)
- [ ] *(opcional)* Comando `transform` se houver outra transformação
- [x] Renderização automática do CFG para SVG/PNG/PDF (`-o x.svg`; encontra o Graphviz mesmo fora do PATH)
- [x] Comando `ast`: desenho da AST (DOT/SVG/PNG), com os tipos nas expressões
- [ ] *(opcional)* Relatório HTML por programa: CFG, volumes, avisos e folha de treino
- [ ] *(opcional)* Notebook Jupyter que percorre o pipeline passo a passo
- [x] Extensão para o VS Code: realce (TextMate), erros e avisos com posição, estrutura e volume por sessão (Secção 9.1)
- [ ] *(opcional)* Diagnósticos em tempo real via Language Server
- [x] ⭐ Explicar a arquitetura no relatório (Secção 6.1; diagrama completo em `docs/architecture.dot`)

---

## 5. Entregáveis

**Relatório** ([README.md](README.md))
- [x] ⭐ Continuar o relatório da Parte I com secções para os pontos 0–4 (Capítulos 5–9)
- [x] ⭐ Explicar as alterações feitas à linguagem/gramática da Fase 1 (Capítulo 5)
- [ ] *(opcional)* Capítulo de conclusão: resumo dos resultados e trabalho futuro

**Implementação**
- [x] Instruções de instalação e uso (secção "Início rápido" do README)
- [x] ⭐ Manter o README atualizado com os novos comandos
- [x] ⭐ Exemplos `.lp` representativos: `gym_split`, `home_workout`, `leg_day`, `dead_code`, `editor_demo`, `first_draft`
- [ ] ⭐ Fazer commit da reorganização das pastas (ramo `refactor/flatten-language`)

**Apresentação**
- [ ] ⭐ Slides de 10 minutos com os principais resultados
- [ ] ⭐ Demo ao vivo da ferramenta (preparar script de demo): CLI (`check`, `graph`, `analyze`, `export`/`from-ics`) e extensão com `examples/editor_demo.lp`, mostrando como as partes trabalham juntas

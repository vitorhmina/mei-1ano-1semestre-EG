# LiftPlan — Parte II: o que falta fazer

**Entrega:** 14 de janeiro (via GitHub) · **Apresentação:** 15 de janeiro (10 min + demo)

Legenda: ⭐ escolhido (a fazer) · *(opcional)* só se houver tempo

**Ordem de trabalho:** AST → CFG → def-use → intervalo de volume → exportação para calendário → CLI/HTML → relatório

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
- [x] Organizar em pacote `liftplan/` (subpacotes `language`, `flow_graph`, `analysis`, `calendar_export`), `.gitignore`
- [x] ⭐ AST próprio (dataclasses criadas por um `Transformer` do Lark) usado por todas as ferramentas, com tipos e símbolos resolvidos
  - [x] Etapa 1: `liftplan/language/ast.py`, `Transformer` e pretty-printer (`format`), com testes de ida e volta
  - [x] Etapa 2: verificação semântica sobre o AST (tipos e declarações)
  - [x] Etapa 3: CFG, fluxo de dados, análises, ficha de treino e editor sobre o AST
  - [x] Etapa 4: `.ics`, CLI e API sobre o AST; a árvore do Lark só até ao `to_ast`
  - [x] Etapa 5: secção do relatório com o diagrama da arquitetura (Capítulo 6)
- [x] Erros de sintaxe legíveis no CLI (ficheiro:linha:coluna + contexto, sem traceback do Lark)
- [ ] ⭐ Erros semânticos também com coluna
- [ ] ⭐ Testes `pytest`: um ficheiro válido/inválido por regra semântica (já existem testes para `examples/`)
- [ ] ⭐ Atualizar gramática, gramática de atributos e relatório com estas alterações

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
- [ ] ⭐ Fluxo de dados: cadeias def-use / definições que chegam (que atribuição de `load` chega a cada `do`)
- [ ] *(opcional)* Grafo de calendário: semanas → dias → sessões, com volume e intensidade por nó
- [ ] ⭐ Explicar no relatório como cada representação mostra a estrutura e o fluxo de controlo, e justificar as escolhas

---

## 2. Análise estática (pelo menos uma)

- [x] ⭐ **Principal:** intervalo de volume [mín, máx] por sessão, semana e programa, sobre todos os caminhos do CFG
- [x] ⭐ **Secundária:** código morto (condição `if` sempre igual, `repeat 0 times`)
- [ ] *(opcional, primeiro extra)* Sobrecarga/progressão: aumento semanal de volume > ~10%, falta de semana de deload
- [ ] *(opcional)* Análise de intervalos: carga que pode ficar ≤ 0, RPE que pode sair de 1–10
- [ ] *(opcional)* Variáveis possivelmente não inicializadas
- [ ] *(opcional)* Equilíbrio de volume por categoria/grupo muscular (inferior/superior, push/pull), depende da validação dos atributos de `exercise`
- [ ] ⭐ Para cada análise, no relatório: propósito, abordagem, pressupostos, resultados em exemplos e limitações

---

## 3. Transformações (pelo menos uma)

- [x] ⭐ Exportação para calendário iCalendar (`.ics`): uma sessão = um evento, com a ficha de treino na descrição (Google Calendar, Outlook, Apple)
  - [x] Evidência: `from-ics` reconstrói o programa a partir das datas dos eventos; mesma árvore e mesmos intervalos de volume; testes
- [ ] *(opcional)* Desenrolar `repeat`/`circuit` + constant folding → sessão "plana" (`.lp` → `.lp`)
- [ ] *(opcional)* Folha de treino por semana em Markdown / HTML (reutiliza a ficha da exportação)
- [ ] *(opcional)* Estimar a duração de cada sessão (séries + descansos) em vez de `--duration` fixo
- [ ] *(opcional)* Geração automática de semana de deload (−40% volume a cada N semanas), de `.lp` para `.lp`
- [ ] *(opcional)* Pretty-printer/formatador: `format(format(x)) == format(x)` e o AST mantém-se igual
- [ ] *(opcional)* Tradução para Python que simula o plano com valores dados de `last_rpe`/`fatigue`
- [x] ⭐ Explicar no relatório o propósito, a abordagem e a evidência de que o significado é preservado (Secção 7.1)

---

## 4. Front-end e integração

- [x] CLI base: `python -m liftplan check ficheiro.lp`
- [x] Comando `graph` (ou `cfg`): `python -m liftplan graph ficheiro.lp -o out/x.dot`
- [x] Comandos `volume`, `dead-code` e `analyze` (as duas análises)
- [x] Comandos `export` e `from-ics` (calendário)
- [ ] *(opcional)* Comando `transform` se houver outra transformação
- [x] Renderização automática do CFG para SVG/PNG/PDF (`-o x.svg`; encontra o Graphviz mesmo fora do PATH)
- [ ] ⭐ Relatório HTML por programa: CFG, volumes, avisos e folha de treino (para a demo)
- [ ] *(opcional)* Notebook Jupyter que percorre o pipeline passo a passo
- [x] Extensão para o VS Code: realce (TextMate), erros e avisos com posição, estrutura e volume por sessão (Secção 8.1)
- [ ] *(opcional)* Diagnósticos em tempo real via Language Server
- [x] ⭐ Explicar a arquitetura no relatório (diagrama: parser → AST → checker → CFG → análises/transformações → CLI)

---

## 5. Entregáveis

**Relatório** ([README.md](README.md))
- [ ] ⭐ Continuar o relatório da Parte I com secções para os pontos 0–4
- [ ] ⭐ Explicar as alterações feitas à linguagem/gramática da Fase 1

**Implementação**
- [x] Instruções de instalação e uso (secção "Início rápido" do README)
- [ ] ⭐ Manter o README atualizado com os novos comandos
- [ ] ⭐ 3–4 exemplos `.lp` representativos para cada funcionalidade

**Apresentação**
- [ ] ⭐ Slides de 10 minutos com os principais resultados
- [ ] ⭐ Demo ao vivo da ferramenta (preparar script de demo)

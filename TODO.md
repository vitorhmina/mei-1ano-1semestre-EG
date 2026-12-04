# LiftPlan: o que falta fazer na Parte II

**Entrega:** 14 de janeiro, via GitHub · **Apresentação:** 15 de janeiro, 10 minutos com demo

## Falta fazer

**Antes da entrega**
- [ ] Ler o [relatório final](docs/EG-Fase-2.pdf) e confirmar a data da capa (14 de janeiro de 2027)
- [ ] Confirmar com o professor o tamanho do grupo: o enunciado diz 3, e somos 2
- [ ] Testar as instruções de instalação num computador que nunca teve o projeto

**Apresentação**
- [ ] Slides
- [ ] Guião da demo: `check` → `graph` → `data-flow` → `analyze` → `export`, e depois a extensão com `examples/editor_demo.lp`
- [ ] Ensaiar com cronómetro

## Extras, por ordem de interesse

1. [ ] **Apagar o código morto** (pequeno): um comando que reescreve o programa sem as partes que nunca correm. Liga a análise à transformação, que hoje estão separadas.
2. [ ] **Avisar de valores nunca usados** (pequeno): por exemplo, uma carga que se muda e nenhum exercício usa. Dá uso ao grafo de fluxo de dados, que por agora só é desenhado.
3. [ ] **Avisar de aumentos de volume grandes** (pequeno): mais de 10% de uma semana para a outra. É a análise mais útil para um treinador, e os volumes por semana já existem.
4. [ ] **Coluna nos erros semânticos da linha de comandos** (pequeno): a extensão já a usa.
5. [ ] **Reutilizar sessões** (grande): resolve a última limitação da Parte I, mas mexe na gramática e em quase tudo o resto. Só se sobrar muito tempo.

## Feito, por tarefa do enunciado

- [x] **1. Representações intermédias:** AST, grafo de fluxo de controlo e grafo de fluxo de dados (Capítulo 6)
- [x] **2. Análise estática:** intervalo de volume e código morto (Capítulo 7)
- [x] **3. Transformação:** exportação para calendário e reconstrução do programa (Capítulo 8)
- [x] **4. Integração:** linha de comandos e extensão para o VS Code (Capítulo 9)
- [x] **Relatório** em PDF com as duas partes, incluindo as alterações à linguagem (Capítulo 5) e a conclusão
- [x] **Instruções** de instalação e uso (README, secção "Começar")

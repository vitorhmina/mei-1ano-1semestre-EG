#import "util.typ": listing, snippet

= Integração com Ferramentas <cap:integracao>

A LiftPlan usa-se pela linha de comandos, que faz tudo, ou no VS Code, que mostra os erros, os avisos e os volumes enquanto se escreve. As duas formas usam o mesmo código, por isso dão os mesmos resultados. Na linha de comandos (`python -m liftplan <comando> ficheiro.lp`), há um comando para cada parte do projeto:

#figure(
  table(
    columns: (auto, 1fr),
    align: left,
    table.header([Para], [Comandos]),
    [Verificar e arrumar o programa], [`check`, `format`],
    [Ver as representações intermédias], [`ast`, `graph` (CFG), `data-flow` (DFG)],
    [Correr as análises], [`volume`, `dead-code`, `analyze` (as duas)],
    [Exportar para o calendário e voltar], [`export`, `from-ics`],
  ),
  caption: [Comandos da LiftPlan.],
) <tab:comandos>

O `README.md` do repositório tem as instruções de instalação e um exemplo de cada comando.

== Extensão para o VS Code <sec:9-1>

*Propósito.* A linha de comandos só mostra os erros depois de se guardar e correr o ficheiro. Num editor, quem escreve o plano vê logo o que está mal, onde está, e quanto volume cada sessão vai ter. A extensão (`liftplan/editor/vscode-extension/`) dá ao VS Code:

- *realce de sintaxe* das palavras reservadas, tipos, dias, unidades, texto e comentários;
- *erros e avisos enquanto se escreve*: erros de sintaxe, erros semânticos (@tab:props) e o código morto (@sec:7-2), sublinhados no sítio certo e listados no painel _Problems_;
- *a estrutura do programa* no painel _Outline_: programa, rotinas, semanas, dias e sessões, e ainda as variáveis globais e os exercícios;
- *o volume de cada sessão* por cima dela (`Volume: 1800 to 5060 kg`), vindo da análise da @sec:7-1.

*Abordagem.* A extensão parte do modelo dado nas aulas, sem _Language Server_, e tem duas partes:

- *Realce* (`syntaxes/liftplan.tmLanguage.json`): uma gramática TextMate, que o VS Code aplica sozinho.
- *Análise* (`src/extension.ts`): quando o ficheiro muda, a extensão espera que se pare de escrever (300 ms), envia o texto a `python -m liftplan editor` e mostra o JSON que recebe. Esse comando (`liftplan/editor/__init__.py`) usa o mesmo parser, a mesma verificação semântica e as mesmas análises da linha de comandos.

Para o editor sublinhar o sítio exato do erro, não basta a linha. A verificação semântica passou a guardar, para cada erro, o nó ou _token_ onde ele está (linha e coluna de início e de fim), e a análise de código morto devolve o `if` ou o ciclo a que cada aviso se refere. Nos erros de sintaxe, a mensagem diz o que se esperava naquele ponto (`unexpected '}'; expected ';', 'load', 'rpe'`). Se o programa tiver erros, as análises não correm, porque partem de um programa válido; a estrutura continua a aparecer.

*Limitações.*

- Cada alteração corre um processo Python novo. Para os exemplos é instantâneo; para programas muito grandes, um _Language Server_ que fique a correr seria melhor.
- A extensão não está publicada: corre a partir do repositório (F5), porque precisa do pacote `liftplan` ao lado.

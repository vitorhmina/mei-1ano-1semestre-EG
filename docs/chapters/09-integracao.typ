#import "util.typ": listing, snippet

= Integração com Ferramentas <cap:integracao>

A LiftPlan usa-se pela linha de comandos, que faz tudo, ou num editor, que mostra os erros, os avisos e os volumes enquanto se escreve. As duas formas usam o mesmo código, por isso dão os mesmos resultados. Na linha de comandos (`python -m liftplan <comando> ficheiro.lp`), há um comando para cada parte do projeto:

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

== _Language Server_ e extensão para o VS Code <sec:9-1>

O _Language Server_ da LiftPlan mostra os resultados no editor enquanto se escreve. A linha de comandos só mostra os erros depois de se guardar e correr o ficheiro; num editor, quem escreve o plano vê logo o que está mal, onde está, e quanto volume cada sessão vai ter. Com a extensão (`liftplan/editor/vscode-extension/`), o VS Code passa a ter:

- realce de sintaxe das palavras reservadas, tipos, dias, unidades, texto e comentários;
- erros e avisos enquanto se escreve: erros de sintaxe, erros semânticos (@tab:props) e o código morto (@sec:7-2), sublinhados no sítio certo e listados no painel _Problems_;
- a estrutura do programa no painel _Outline_: programa, rotinas, semanas, dias e sessões, e ainda as variáveis globais e os exercícios;
- o volume de cada sessão por cima dela (`Volume: 1800 to 5060 kg`), vindo da análise da @sec:7-1.

A implementação segue o modelo com _Language Server Protocol_ (LSP) dado nas aulas e tem três partes:

- O realce vem de uma gramática TextMate (`syntaxes/liftplan.tmLanguage.json`), que o VS Code aplica sozinho.
- O servidor (`liftplan/editor/server.py`) é feito com a biblioteca pygls. O comando `python -m liftplan editor` arranca-o, e ele fica a correr enquanto o editor está aberto. Sempre que o ficheiro abre ou muda, o servidor analisa o texto e publica os erros e os avisos; quando o editor pede, devolve a estrutura do programa e os volumes (como _code lenses_). A análise (`liftplan/editor/__init__.py`) usa o mesmo analisador sintático, a mesma verificação semântica e as mesmas análises da linha de comandos, e o resultado de cada versão do ficheiro é guardado para não ser calculado duas vezes.
- O cliente (`src/extension.ts`) só arranca o servidor e liga-o ao VS Code, com a biblioteca `vscode-languageclient`; não faz nenhuma análise.

Como o servidor fala o protocolo comum, serve também para outros editores com cliente LSP (Neovim, Emacs, Zed, ...): basta associar os ficheiros `.lp` ao comando `python -m liftplan editor`. Só o realce e a extensão são próprios do VS Code.

Para o editor sublinhar o sítio exato do erro, não basta a linha. A verificação semântica passou a guardar, para cada erro, o nó ou _token_ onde ele está (linha e coluna de início e de fim), e a análise de código morto devolve o `if` ou o ciclo a que cada aviso se refere. Nos erros de sintaxe, a mensagem diz o que se esperava naquele ponto (`unexpected '}'; expected ';', 'load', 'rpe'`). Se o programa tiver erros, as análises não correm, porque partem de um programa válido; a estrutura continua a aparecer.

A integração tem estas limitações:

- O servidor volta a analisar o ficheiro inteiro a cada alteração, sem análise incremental. Para os exemplos é instantâneo.
- Nos outros editores, o servidor ainda não foi configurado nem experimentado. Os testes automáticos usam um cliente LSP mínimo.
- A extensão não está publicada: corre a partir do repositório (F5), porque precisa do pacote `liftplan` ao lado.

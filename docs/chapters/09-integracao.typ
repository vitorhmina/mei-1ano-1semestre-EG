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
    [Correr as análises], [`volume`, `dead-code`, `unused`, `analyze` (todas)],
    [Transformar o programa], [`export` e `from-ics` (calendário), `remove-dead-code`],
  ),
  caption: [Comandos da LiftPlan.],
) <tab:comandos>

O `README.md` do repositório tem as instruções de instalação e um exemplo de cada comando.

== _Language Server_ e extensão para o VS Code <sec:9-1>

O _Language Server_ da LiftPlan mostra os resultados no editor enquanto se escreve. A linha de comandos só mostra os erros depois de se guardar e correr o ficheiro; num editor, quem escreve o plano vê logo o que está mal, onde está, e quanto volume cada sessão vai ter. Com a extensão (`liftplan/editor/vscode-extension/`), o VS Code passa a ter:

- realce de sintaxe das palavras reservadas, tipos, dias, unidades, texto e comentários;
- erros e avisos enquanto se escreve: erros de sintaxe, erros semânticos (@tab:props), o código morto (@sec:7-2), os aumentos de volume acima de 10% (@sec:7-3) e os valores nunca usados (@sec:7-4), sublinhados no sítio certo e listados no painel _Problems_;
- correções rápidas (_quick fixes_, a lâmpada ao lado do erro): trocar um nome mal escrito pela sugestão do erro (`'Sqaut'` por `'Squat'`), apagar um valor nunca usado e remover o código morto (@sec:8-2);
- a estrutura do programa no painel _Outline_: programa, rotinas, semanas, dias e sessões, e ainda as variáveis globais e os exercícios;
- o volume de cada sessão por cima dela (`Volume: 1800 to 5060 kg`), vindo da análise da @sec:7-1, e o de cada semana com a variação em relação à anterior (`Week volume: 14933 to 15173 kg (+5.8% on week 1)`);
- navegação pelos nomes: ir para a declaração de uma variável ou de um exercício (Ctrl+clique), encontrar todos os sítios onde é usado e realçá-los no texto, com uma cor diferente onde a variável recebe um valor;
- informação ao passar o rato (_hover_) sobre um nome: a declaração e o valor que a variável pode ter naquele ponto (`Value here: 70.0 to 105.0`), sobre um exercício o volume dessa linha, e sobre `last_rpe` ou `fatigue` o intervalo que as análises assumem.

A implementação segue o modelo com _Language Server Protocol_ (LSP) dado nas aulas e tem três partes:

- O realce vem de uma gramática TextMate (`syntaxes/liftplan.tmLanguage.json`), que o VS Code aplica sozinho.
- O servidor (`liftplan/editor/server.py`) é feito com a biblioteca pygls. O comando `python -m liftplan editor` arranca-o, e ele fica a correr enquanto o editor está aberto. Sempre que o ficheiro abre ou muda, o servidor analisa o texto e publica os erros e os avisos; quando o editor pede, devolve a estrutura do programa e os volumes (como _code lenses_). A análise (`liftplan/editor/__init__.py`) usa o mesmo analisador sintático, a mesma verificação semântica e as mesmas análises da linha de comandos, e o resultado de cada versão do ficheiro é guardado para não ser calculado duas vezes.
- O cliente (`src/extension.ts`) só arranca o servidor e liga-o ao VS Code, com a biblioteca `vscode-languageclient`; não faz nenhuma análise.

Como o servidor fala o protocolo comum, serve também para outros editores com cliente LSP (Neovim, Emacs, Zed, ...): basta associar os ficheiros `.lp` ao comando `python -m liftplan editor`. Só o realce e a extensão são próprios do VS Code.

Para o editor sublinhar o sítio exato do erro, não basta a linha. A verificação semântica passou a guardar, para cada erro, o nó ou _token_ onde ele está (linha e coluna de início e de fim), e a análise de código morto devolve o `if` ou o ciclo a que cada aviso se refere. Nos erros de sintaxe, a mensagem diz o que se esperava naquele ponto (`unexpected '}'; expected ';', 'load', 'rpe'`). A linha de comandos usa as mesmas posições: os erros semânticos aparecem como `ficheiro:linha:coluna: mensagem`, a forma dos compiladores, e o terminal do VS Code abre o ficheiro nesse sítio com um clique. Se o programa tiver erros, as análises não correm, porque partem de um programa válido; a estrutura continua a aparecer.

A navegação pelos nomes não precisa de nada novo. A verificação semântica já procura a declaração de cada nome no ambiente (`env`, @sec:3-2) e guarda essa ligação na AST, por isso o servidor só tem de encontrar o nome que está debaixo do cursor. Funciona mesmo quando o programa tem erros, nas partes que a verificação conseguiu ligar. Os valores do _hover_ vêm da análise do intervalo de volume, que passou a guardar, para cada nome, o que ele pode valer em cada visita, juntando todos os caminhos, sessões e voltas de ciclo. No exemplo `leg_day.lp`, a carga do agachamento vai de 70 a 105 kg ao longo das três voltas.

As sugestões (`did you mean ...?`) passaram também a cobrir as variáveis e os exercícios não declarados, escolhidas entre os nomes visíveis naquele ponto, e o erro de uma categoria inválida sublinha agora o valor, que é o que está errado, e não a chave. A correção rápida troca só a palavra errada dentro do texto sublinhado. Para apagar um valor nunca usado, a instrução tem de estar sozinha na linha, e uma declaração só se apaga se a variável nunca for lida; caso contrário as leituras seguintes ficariam sem declaração.

A integração tem estas limitações:

- O servidor volta a analisar o ficheiro inteiro a cada alteração, sem análise incremental. Para os exemplos é instantâneo.
- Com um erro de sintaxe não há AST, por isso a navegação e o _hover_ deixam de funcionar até o erro ser corrigido.
- Não há renomear nem autocompletar. Renomear seria fácil a partir das referências; autocompletar é mais difícil, porque enquanto se escreve o programa quase nunca está sintaticamente correto.
- Nos outros editores, o servidor ainda não foi configurado nem experimentado. Os testes automáticos usam um cliente LSP mínimo.
- A extensão não está publicada: corre a partir do repositório (F5), porque precisa do pacote `liftplan` ao lado.

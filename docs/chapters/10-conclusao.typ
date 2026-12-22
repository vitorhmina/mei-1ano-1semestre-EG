= Conclusão <cap:conclusao>

Na Parte I definiu-se a LiftPlan: uma linguagem para escrever programas de treino de força, com a sua gramática e uma verificação que encontra erros antes de o plano ser usado. Na Parte II, a linguagem ganhou unidades e atributos verificados, e um conjunto de ferramentas à sua volta.

Um programa passa a ser uma AST verificada, e dela nasce o grafo de fluxo de controlo. Sobre esse grafo correm as duas análises: o intervalo de volume, que diz quanto trabalho o plano pode pedir, e o código morto, que encontra exercícios que nunca se fazem. O mesmo programa pode ir para o calendário do telemóvel, como uma ficha de treino que se lê sem saber programar, e voltar a ser um programa igual. Tudo isto se usa na linha de comandos, e os erros, os avisos e os volumes aparecem também no VS Code, ou em qualquer editor com suporte para LSP.

Ficaram de fora três melhorias:

- Não é possível reutilizar sessões, por isso um treino que se repete tem de ser escrito outra vez em cada semana.
- A análise de código morto avisa, mas não reescreve o programa.
- O grafo de fluxo de dados ainda não é usado em nenhuma análise: para já, serve só para ver de onde vem cada valor. Com ele seria possível avisar, por exemplo, de uma carga que nenhum exercício usa.

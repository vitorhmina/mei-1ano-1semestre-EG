#import "template.typ": project

#show: project.with(
  title: "LiftPlan",
  subtitle: "Uma linguagem específica de domínio para programas de treino",
  group: "Grupo 06",
  authors: (
    (name: "Vicente Silva", id: "PG64042"),
    (name: "Vítor Mina", id: "PG64044"),
  ),
  course: "Engenharia Gramatical",
  programme: "Mestrado de Engenharia Informática",
  date: "14 de janeiro de 2027",
  lists: true,              // true → acrescenta índices de figuras e tabelas
)

#include "chapters/01-design-linguagem.typ"
#include "chapters/02-especificacao-lexical-sintatica.typ"
#include "chapters/03-especificacao-semantica.typ"
#include "chapters/04-qualidade.typ"
#include "chapters/05-alteracoes.typ"
#include "chapters/06-representacoes.typ"
#include "chapters/07-analise.typ"
#include "chapters/08-transformacao.typ"
#include "chapters/09-integracao.typ"
#include "chapters/10-conclusao.typ"

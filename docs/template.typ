// Nota destacada a amarelo para lembrar o que falta escrever.
#let todo(body) = highlight(fill: yellow.lighten(40%))[TODO: #body]

#import "chapters/util.typ": in-outline

#let cover-page(
  title,
  subtitle,
  group,
  authors,
  course,
  programme,
  date,
) = page(
  numbering: none,
  margin: (x: 2.5cm, top: 3cm, bottom: 3cm),
)[
  #set par(first-line-indent: 0pt, justify: false)
  #set align(center)

  // Logótipo
  #image("assets/logo-uminho-eeum.pdf", width: 5.5cm)

  #v(1fr)

  #text(size: 20pt, weight: "bold")[#title]
  #if subtitle != none [
    #v(0.5em)
    #text(size: 15pt)[#subtitle]
  ]
  #v(0.3em)
  #text(size: 17pt)[#group]

  #v(2.2cm)

  #set text(size: 11pt)
  #authors.map(a => [#a.name, #a.id]).join(linebreak())

  #v(1fr)

  #text(weight: "bold")[#course] \
  #programme

  #v(0.8em)
  #date
]

#let project(
  title: "Trabalho Prático",
  subtitle: none,
  group: "Grupo X",
  authors: (),
  course: "Aplicações e Serviços de Computação em Nuvem",
  programme: "Mestrado em Engenharia Informática",
  date: "",
  lists: false,
  body,
) = {
  // ── Metadados do PDF ──
  set document(title: title, author: authors.map(a => a.name))

  // ── Base tipográfica (New Computer Modern vem incluída no Typst) ──
  set page(paper: "a4", margin: (x: 2.5cm, y: 2.2cm))
  set text(font: "New Computer Modern", size: 11pt, lang: "pt", region: "PT")
  set par(justify: true, first-line-indent: (amount: 1.5em, all: true), leading: 0.65em, spacing: 0.65em)

  // ── Títulos ──
  set heading(numbering: "1.1.1")
  show heading.where(level: 1): set heading(supplement: [Capítulo])
  show heading.where(level: 1): set text(size: 20pt)
  show heading.where(level: 1): it => {
    pagebreak(weak: true)
    it
    v(0.5cm)
  }
  show heading.where(level: 2): set text(size: 14pt)
  show heading.where(level: 2): set block(above: 1.4em, below: 0.9em)
  show heading.where(level: 3): set text(size: 12pt)
  show heading.where(level: 3): set block(above: 1.2em, below: 0.8em)

  // ── Figuras, tabelas, código ──
  set figure(gap: 1em)
  show figure: set block(above: 1.2em, below: 1.6em)
  show figure.where(kind: table): set block(breakable: true)
  show table: set par(justify: false)
  set table(stroke: 0.5pt, inset: 6pt)
  show table.cell.where(y: 0): set text(weight: "bold")
  show raw: set text(font: "DejaVu Sans Mono", size: 9pt)
  show raw.where(block: true): it => block(
    fill: luma(245),
    inset: 8pt,
    radius: 3pt,
    width: 100%,
    it,
  )
  show link: set text(fill: rgb("#1a4f9c"))

  // short captions in the lists of figures and tables (short-caption in util.typ)
  show outline: it => { in-outline.update(true); it; in-outline.update(false) }

  // ── Capa ──
  cover-page(title, subtitle, group, authors, course, programme, date)

  // ── Índice (numeração romana) ──
  set page(numbering: "i")
  counter(page).update(1)
  heading(outlined: false, numbering: none)[Conteúdo]
  outline(title: none, indent: auto)
    if lists {
    context {
      let figs = query(figure.where(kind: image))
      let tabs = query(figure.where(kind: table))
      if figs.len() > 0 or tabs.len() > 0 { pagebreak() }
      if figs.len() > 0 {
        outline(title: [Índice de Figuras], target: figure.where(kind: image))
      }
      if figs.len() > 0 and tabs.len() > 0 { v(1cm) }
      if tabs.len() > 0 {
        outline(title: [Índice de Tabelas], target: figure.where(kind: table))
      }
    }
  }
  // ── Corpo (numeração árabe a partir de 1) ──
  set page(numbering: "1")
  counter(page).update(1)
  body
}

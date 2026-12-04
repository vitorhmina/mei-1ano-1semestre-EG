// Funções auxiliares partilhadas pelos capítulos.

// Código com o tamanho de letra certo para as linhas caberem na página.
#let snippet(body, size: 8.5pt) = {
  show raw: set text(size: size)
  block(width: 100%, above: 1em, below: 1em, breakable: true, align(left, body))
}

// O mesmo, com legenda e etiqueta.
#let listing(caption, body, size: 8.5pt, lbl: none) = {
  show figure.where(kind: "listing"): set block(breakable: true)
  let fig = figure(
    snippet(body, size: size),
    kind: "listing",
    supplement: [Listagem],
    caption: caption,
  )
  if lbl == none { fig } else { [#fig#label(lbl)] }
}

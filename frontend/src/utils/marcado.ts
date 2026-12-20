/**
 * Intérprete del texto de la hoja para la vista previa. Espeja lo que hace el PDF:
 * los bloques se separan con una línea en blanco; `|` es una ficha de datos, `!` datos
 * destacados, `>` el destacado del interesado y `# ` un subtítulo; el resto, párrafos.
 * Dentro de un párrafo se admiten <b>, <i>, <u> y <br/>.
 */

export type Inline =
  { tipo: 'texto'; texto: string } | { tipo: 'br' } | { tipo: 'b' | 'i' | 'u'; hijos: Inline[] }

export type Bloque =
  | { tipo: 'parrafo'; contenido: Inline[] }
  | { tipo: 'subtitulo'; texto: string }
  | { tipo: 'tabla'; filas: { etiqueta: Inline[]; valor: Inline[] }[] }
  | { tipo: 'destacados'; filas: { etiqueta: string; valor: Inline[] }[] }
  | { tipo: 'ficha'; nombre: string; lineas: Inline[][] }

/** El servidor escapa los valores capturados (`&`, `<`, `>`); aquí se muestran como texto. */
export function sinEntidades(texto: string): string {
  return texto.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&')
}

const MARCA = /(<\/?(?:b|i|u)>|<br\s*\/?>)/i

/** Convierte un texto con <b>, <i>, <u> y <br/> en un árbol; lo demás queda como texto. */
export function parseInline(texto: string): Inline[] {
  const raiz: Inline[] = []
  const pila: { tipo: 'b' | 'i' | 'u'; hijos: Inline[] }[] = []
  const actual = () => (pila.length > 0 ? pila[pila.length - 1].hijos : raiz)
  for (const pieza of texto.split(MARCA)) {
    if (!pieza) continue
    const marca = pieza.toLowerCase()
    if (/^<br/.test(marca)) {
      actual().push({ tipo: 'br' })
    } else if (/^<\/(b|i|u)>$/.test(marca)) {
      const nodo = pila.pop()
      if (nodo) actual().push(nodo)
    } else if (/^<(b|i|u)>$/.test(marca)) {
      pila.push({ tipo: marca[1] as 'b' | 'i' | 'u', hijos: [] })
    } else {
      actual().push({ tipo: 'texto', texto: sinEntidades(pieza) })
    }
  }
  while (pila.length > 0) {
    const nodo = pila.pop()
    if (nodo) actual().push(nodo)
  }
  return raiz
}

const quitarMarca = (linea: string) => linea.trim().slice(1).trim()

/** Parte el texto ya rellenado con datos de muestra en los bloques que dibuja el PDF. */
export function parseBloques(texto: string): Bloque[] {
  const bloques: Bloque[] = []
  for (const crudo of texto.split('\n\n')) {
    const bloque = crudo.trim()
    if (!bloque) continue
    const lineas = bloque.split('\n').map((l) => l.trim())
    if (lineas.every((l) => l.startsWith('|'))) {
      bloques.push({
        tipo: 'tabla',
        filas: lineas.map((l) => {
          const [etiqueta, ...resto] = l.replace(/^\|/, '').replace(/\|$/, '').split('|')
          return {
            etiqueta: parseInline(etiqueta.trim()),
            valor: parseInline(resto.join('|').trim()),
          }
        }),
      })
    } else if (lineas.every((l) => l.startsWith('!'))) {
      bloques.push({
        tipo: 'destacados',
        filas: lineas.map((l) => {
          const [etiqueta, ...resto] = quitarMarca(l).split('|')
          return {
            etiqueta: sinEntidades(etiqueta.trim()),
            valor: parseInline(resto.join('|').trim()),
          }
        }),
      })
    } else if (lineas.every((l) => l.startsWith('>'))) {
      const [nombre, ...demas] = lineas.map(quitarMarca)
      bloques.push({
        tipo: 'ficha',
        nombre: sinEntidades(nombre),
        lineas: demas.map(parseInline),
      })
    } else if (bloque.startsWith('# ')) {
      bloques.push({ tipo: 'subtitulo', texto: sinEntidades(bloque.slice(2).trim()) })
    } else {
      bloques.push({ tipo: 'parrafo', contenido: parseInline(lineas.join('<br/>')) })
    }
  }
  return bloques
}

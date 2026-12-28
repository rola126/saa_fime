/**
 * Parser seguro de formato rico para oficios (espeja backend/oficios/formato.py).
 * Nunca interpreta HTML arbitrario ni usa dangerouslySetInnerHTML.
 */

export interface RunOficio {
  texto: string
  negrita: boolean
  cursiva: boolean
  subrayado: boolean
}

export type AlineacionOficio = 'justify' | 'center' | 'right' | 'left'

export type BloqueOficio =
  | {
      tipo: 'parrafo'
      alineacion: AlineacionOficio
      sangria: boolean
      lineas: RunOficio[][]
    }
  | { tipo: 'subtitulo'; runs: RunOficio[] }
  | { tipo: 'lista'; ordenada: boolean; items: RunOficio[][] }
  | { tipo: 'tabla'; conEncabezado: boolean; filas: RunOficio[][][] }
  | { tipo: 'regla' }
  | { tipo: 'salto' }

const REGEX_INLINE = /(\*\*|__|<\/?(?:b|i|u)>|\*(?!\s)|(?<!\s)\*)/i
const REGEX_VINETA = /^\s*[-*]\s+(.*)$/
const REGEX_NUMERADA = /^\s*\d+[.)]\s+(.*)$/
const REGEX_SEPARADOR_TABLA = /^\|?[\s:\-|]+\|?$/
const REGEX_REGLA = /^-{3,}\s*$/
const REGEX_PREFIJO = /^\[(centro|derecha|izquierda|sangria)\]\s*/i
const MAX_COLUMNAS = 8

const MESES = [
  'enero',
  'febrero',
  'marzo',
  'abril',
  'mayo',
  'junio',
  'julio',
  'agosto',
  'septiembre',
  'octubre',
  'noviembre',
  'diciembre',
]

function combinarRuns(runs: RunOficio[]): RunOficio[] {
  const out: RunOficio[] = []
  for (const r of runs) {
    if (!r.texto) continue
    const prev = out[out.length - 1]
    if (
      prev &&
      prev.negrita === r.negrita &&
      prev.cursiva === r.cursiva &&
      prev.subrayado === r.subrayado
    ) {
      prev.texto += r.texto
    } else {
      out.push({ ...r })
    }
  }
  return out
}

export function parseInlineOficio(texto: string): RunOficio[] {
  if (!texto) return []
  const partes = texto.split(new RegExp(REGEX_INLINE.source, 'gi'))
  const totalDoble = partes.filter((p) => p === '**').length
  const totalSub = partes.filter((p) => p === '__').length
  const totalAst = partes.filter((p) => p === '*').length

  let negrita = false
  let cursiva = false
  let subrayado = false
  let vistosDoble = 0
  let vistosSub = 0
  let vistosAst = 0

  const runs: RunOficio[] = []
  for (const parte of partes) {
    if (!parte) continue
    const baja = parte.toLowerCase()
    if (parte === '**') {
      if (negrita || totalDoble - vistosDoble >= 2) {
        negrita = !negrita
        vistosDoble += 1
      } else {
        runs.push({ texto: parte, negrita, cursiva, subrayado })
      }
    } else if (parte === '__') {
      if (subrayado || totalSub - vistosSub >= 2) {
        subrayado = !subrayado
        vistosSub += 1
      } else {
        runs.push({ texto: parte, negrita, cursiva, subrayado })
      }
    } else if (parte === '*') {
      if (cursiva || totalAst - vistosAst >= 2) {
        cursiva = !cursiva
        vistosAst += 1
      } else {
        runs.push({ texto: parte, negrita, cursiva, subrayado })
      }
    } else if (baja === '<b>') {
      negrita = true
    } else if (baja === '</b>') {
      negrita = false
    } else if (baja === '<i>') {
      cursiva = true
    } else if (baja === '</i>') {
      cursiva = false
    } else if (baja === '<u>') {
      subrayado = true
    } else if (baja === '</u>') {
      subrayado = false
    } else {
      runs.push({ texto: parte, negrita, cursiva, subrayado })
    }
  }
  return combinarRuns(runs)
}

function esLineaTabla(linea: string): boolean {
  const limpia = linea.trim()
  return limpia.startsWith('|') && limpia.slice(1).includes('|')
}

function esSeparadorTabla(linea: string): boolean {
  const limpia = linea.trim()
  return limpia.includes('-') && limpia.includes('|') && REGEX_SEPARADOR_TABLA.test(limpia)
}

function celdasDeFila(linea: string): string[] {
  let limpia = linea.trim()
  if (limpia.startsWith('|')) limpia = limpia.slice(1)
  if (limpia.endsWith('|')) limpia = limpia.slice(0, -1)
  return limpia
    .split('|')
    .slice(0, MAX_COLUMNAS)
    .map((c) => c.trim())
}

function extraerPrefijos(linea: string): {
  alineacion: AlineacionOficio
  sangria: boolean
  texto: string
} {
  let alineacion: AlineacionOficio = 'justify'
  let sangria = false
  let actual = linea
  while (true) {
    const m = actual.match(REGEX_PREFIJO)
    if (!m) break
    const clave = m[1].toLowerCase()
    if (clave === 'centro') alineacion = 'center'
    else if (clave === 'derecha') alineacion = 'right'
    else if (clave === 'izquierda') alineacion = 'left'
    else if (clave === 'sangria') sangria = true
    actual = actual.slice(m[0].length)
  }
  return { alineacion, sangria, texto: actual }
}

export function parseBloquesOficio(texto: string): BloqueOficio[] {
  if (!texto) return []
  const lineas = texto.replace(/\r\n/g, '\n').replace(/\r/g, '\n').split('\n')
  const bloques: BloqueOficio[] = []
  let i = 0
  const total = lineas.length

  while (i < total) {
    const raw = lineas[i]
    const limpia = raw.trim()
    if (!limpia) {
      i += 1
      continue
    }

    if (limpia.toLowerCase() === '[salto]') {
      bloques.push({ tipo: 'salto' })
      i += 1
      continue
    }

    if (REGEX_REGLA.test(limpia)) {
      bloques.push({ tipo: 'regla' })
      i += 1
      continue
    }

    if (limpia.startsWith('## ')) {
      bloques.push({ tipo: 'subtitulo', runs: parseInlineOficio(limpia.slice(3).trim()) })
      i += 1
      continue
    }

    if (esLineaTabla(raw)) {
      const crudas: string[] = []
      while (i < total && esLineaTabla(lineas[i])) {
        crudas.push(lineas[i])
        i += 1
      }
      let conEncabezado = false
      if (crudas.length >= 2 && esSeparadorTabla(crudas[1])) {
        conEncabezado = true
        crudas.splice(1, 1)
      }
      const filasTexto = crudas.map(celdasDeFila).filter((f) => f.some((c) => c.length > 0))
      const base = filasTexto.length > 0 ? filasTexto : [['']]
      const maxCols = Math.max(...base.map((f) => f.length))
      const cols = Math.max(2, Math.min(MAX_COLUMNAS, maxCols))
      const filas = base.map((f) =>
        Array.from({ length: cols }, (_, idx) => parseInlineOficio(f[idx] ?? '')),
      )
      bloques.push({ tipo: 'tabla', conEncabezado, filas })
      continue
    }

    if (REGEX_VINETA.test(raw)) {
      const items: RunOficio[][] = []
      while (i < total) {
        const m = lineas[i].match(REGEX_VINETA)
        if (!m) break
        items.push(parseInlineOficio(m[1].trim()))
        i += 1
      }
      if (items.length > 0) bloques.push({ tipo: 'lista', ordenada: false, items })
      continue
    }

    if (REGEX_NUMERADA.test(raw)) {
      const items: RunOficio[][] = []
      while (i < total) {
        const m = lineas[i].match(REGEX_NUMERADA)
        if (!m) break
        items.push(parseInlineOficio(m[1].trim()))
        i += 1
      }
      if (items.length > 0) bloques.push({ tipo: 'lista', ordenada: true, items })
      continue
    }

    const lineasParrafo: string[] = []
    while (i < total) {
      const cand = lineas[i]
      const cl = cand.trim()
      if (
        !cl ||
        cl.toLowerCase() === '[salto]' ||
        REGEX_REGLA.test(cl) ||
        cl.startsWith('## ') ||
        esLineaTabla(cand) ||
        REGEX_VINETA.test(cand) ||
        REGEX_NUMERADA.test(cand)
      ) {
        break
      }
      lineasParrafo.push(cl)
      i += 1
    }
    const { alineacion, sangria, texto: primera } = extraerPrefijos(lineasParrafo[0])
    const lineasRuns = [
      parseInlineOficio(primera),
      ...lineasParrafo.slice(1).map((ln) => parseInlineOficio(ln)),
    ]
    bloques.push({ tipo: 'parrafo', alineacion, sangria, lineas: lineasRuns })
  }

  return bloques
}

export function fechaLargaOficio(iso: string): string {
  const m = iso.match(/^(\d{4})-(\d{2})-(\d{2})/)
  if (!m) return iso
  const anio = Number(m[1])
  const mes = Number(m[2])
  const dia = Number(m[3])
  return `${dia} de ${MESES[mes - 1] ?? ''} de ${anio}`
}

export function envolverTexto(
  texto: string,
  inicio: number,
  fin: number,
  antes: string,
  despues: string,
  ejemplo = 'texto',
): { texto: string; selInicio: number; selFin: number } {
  const seleccion = texto.slice(inicio, fin) || ejemplo
  const nuevo = texto.slice(0, inicio) + antes + seleccion + despues + texto.slice(fin)
  return {
    texto: nuevo,
    selInicio: inicio + antes.length,
    selFin: inicio + antes.length + seleccion.length,
  }
}

export function prefijarLineas(
  texto: string,
  inicio: number,
  fin: number,
  modo:
    | 'vineta'
    | 'numerada'
    | 'justificado'
    | 'centro'
    | 'derecha'
    | 'izquierda'
    | 'sangria'
    | 'subtitulo',
): { texto: string; cursor: number } {
  const lineaInicio = texto.lastIndexOf('\n', Math.max(0, inicio - 1)) + 1
  const saltoFin = texto.indexOf('\n', fin)
  const lineaFin = saltoFin === -1 ? texto.length : saltoFin
  const bloque = texto.slice(lineaInicio, lineaFin)
  const lineas = bloque.split('\n')
  const transformadas = lineas.map((ln, idx) => {
    const limpia = ln.replace(/^\[(centro|derecha|izquierda|sangria)\]\s*/i, '')
    if (modo === 'vineta') return `- ${ln.replace(/^\s*[-*]\s+/, '').trim() || 'Elemento'}`
    if (modo === 'numerada') {
      return `${idx + 1}. ${ln.replace(/^\s*\d+[.)]\s+/, '').trim() || 'Punto'}`
    }
    if (modo === 'subtitulo') return `## ${ln.replace(/^##\s+/, '').trim() || 'Subtítulo'}`
    if (modo === 'justificado') {
      let tieneSangria = false
      let resto = ln
      while (true) {
        const m = resto.match(REGEX_PREFIJO)
        if (!m) break
        if (m[1].toLowerCase() === 'sangria') tieneSangria = true
        resto = resto.slice(m[0].length)
      }
      return tieneSangria ? `[sangria] ${resto}` : resto
    }
    if (modo === 'sangria') return `[sangria] ${limpia}`
    return `[${modo}] ${limpia}`
  })
  const reemplazo = transformadas.join('\n')
  const nuevo = texto.slice(0, lineaInicio) + reemplazo + texto.slice(lineaFin)
  return { texto: nuevo, cursor: lineaInicio + reemplazo.length }
}

export function generarTablaMarkdown(columnas: number, filas: number): string {
  const cols = Math.max(2, Math.min(6, columnas))
  const rows = Math.max(1, Math.min(10, filas))
  const encabezado = `| ${Array.from({ length: cols }, (_, i) => `Columna ${i + 1}`).join(' | ')} |`
  const separador = `| ${Array.from({ length: cols }, () => '---').join(' | ')} |`
  const cuerpo = Array.from(
    { length: rows },
    (_, r) => `| ${Array.from({ length: cols }, (_, c) => `Dato ${r + 1}.${c + 1}`).join(' | ')} |`,
  )
  return [encabezado, separador, ...cuerpo].join('\n')
}

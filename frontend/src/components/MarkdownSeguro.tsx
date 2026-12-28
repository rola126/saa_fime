import type { ReactNode } from 'react'

const esUrlSegura = (url: string): boolean => {
  try {
    const parsed = new URL(url.trim())
    return parsed.protocol === 'http:' || parsed.protocol === 'https:'
  } catch {
    return false
  }
}

const REGEX_INLINE = /(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`|\[[^\]]+\]\([^)]+\))/g

function renderInline(texto: string, prefijoKey: string): ReactNode[] {
  const partes = texto.split(REGEX_INLINE)
  return partes.map((parte, idx) => {
    const key = `${prefijoKey}-${idx}`
    if (parte.startsWith('**') && parte.endsWith('**') && parte.length > 4) {
      return <strong key={key}>{parte.slice(2, -2)}</strong>
    }
    if (parte.startsWith('*') && parte.endsWith('*') && parte.length > 2) {
      return <em key={key}>{parte.slice(1, -1)}</em>
    }
    if (parte.startsWith('`') && parte.endsWith('`') && parte.length > 2) {
      return <code key={key}>{parte.slice(1, -1)}</code>
    }
    const matchLink = parte.match(/^\[([^\]]+)\]\(([^)]+)\)$/)
    if (matchLink) {
      const [, etiqueta, destino] = matchLink
      if (esUrlSegura(destino)) {
        return (
          <a key={key} href={destino.trim()} target="_blank" rel="noopener noreferrer">
            {etiqueta}
          </a>
        )
      }
      return <span key={key}>{etiqueta}</span>
    }
    return parte
  })
}

/**
 * Renderizador Markdown seguro en React puro (sin `dangerouslySetInnerHTML`).
 * Soporta encabezados (#, ##, ###), párrafos, listas (-, *, 1.), bloques de código
 * con triple tilde, **negrita**, *cursiva*, `código` y enlaces http(s).
 */
export default function MarkdownSeguro({ texto }: { texto: string }) {
  const lineas = texto.replace(/\r\n/g, '\n').split('\n')
  const nodos: ReactNode[] = []
  let i = 0

  while (i < lineas.length) {
    const linea = lineas[i]

    if (linea.trim().startsWith('```')) {
      const codigo: string[] = []
      i += 1
      while (i < lineas.length && !lineas[i].trim().startsWith('```')) {
        codigo.push(lineas[i])
        i += 1
      }
      if (i < lineas.length) i += 1
      nodos.push(
        <pre key={`code-${i}`}>
          <code>{codigo.join('\n')}</code>
        </pre>,
      )
      continue
    }

    if (!linea.trim()) {
      i += 1
      continue
    }

    const heading = linea.match(/^(#{1,3})\s+(.*)$/)
    if (heading) {
      const nivel = heading[1].length
      const contenido = renderInline(heading[2].trim(), `h-${i}`)
      if (nivel === 1) nodos.push(<h3 key={`h-${i}`}>{contenido}</h3>)
      else if (nivel === 2) nodos.push(<h4 key={`h-${i}`}>{contenido}</h4>)
      else nodos.push(<h5 key={`h-${i}`}>{contenido}</h5>)
      i += 1
      continue
    }

    if (/^\s*[-*]\s+/.test(linea)) {
      const items: ReactNode[] = []
      while (i < lineas.length && /^\s*[-*]\s+/.test(lineas[i])) {
        const limpio = lineas[i].replace(/^\s*[-*]\s+/, '')
        items.push(<li key={`ul-${i}`}>{renderInline(limpio, `uli-${i}`)}</li>)
        i += 1
      }
      nodos.push(<ul key={`ulwrap-${i}`}>{items}</ul>)
      continue
    }

    if (/^\s*\d+\.\s+/.test(linea)) {
      const items: ReactNode[] = []
      while (i < lineas.length && /^\s*\d+\.\s+/.test(lineas[i])) {
        const limpio = lineas[i].replace(/^\s*\d+\.\s+/, '')
        items.push(<li key={`ol-${i}`}>{renderInline(limpio, `oli-${i}`)}</li>)
        i += 1
      }
      nodos.push(<ol key={`olwrap-${i}`}>{items}</ol>)
      continue
    }

    const parrafo: string[] = []
    while (
      i < lineas.length &&
      lineas[i].trim() &&
      !lineas[i].trim().startsWith('```') &&
      !/^(#{1,3})\s+/.test(lineas[i]) &&
      !/^\s*[-*]\s+/.test(lineas[i]) &&
      !/^\s*\d+\.\s+/.test(lineas[i])
    ) {
      parrafo.push(lineas[i])
      i += 1
    }
    nodos.push(<p key={`p-${i}`}>{renderInline(parrafo.join(' '), `pi-${i}`)}</p>)
  }

  return <div className="md-seguro">{nodos}</div>
}

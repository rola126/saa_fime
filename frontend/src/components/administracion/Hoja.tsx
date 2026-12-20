import { parseBloques } from '../../utils/marcado'
import type { Inline } from '../../utils/marcado'
import type { VistaPrevia } from '../../api/types'

function Marcado({ nodos }: { nodos: Inline[] }) {
  return (
    <>
      {nodos.map((n, i) => {
        if (n.tipo === 'texto') return n.texto
        if (n.tipo === 'br') return <br key={i} />
        if (n.tipo === 'b')
          return (
            <strong key={i}>
              <Marcado nodos={n.hijos} />
            </strong>
          )
        if (n.tipo === 'i')
          return (
            <em key={i}>
              <Marcado nodos={n.hijos} />
            </em>
          )
        return (
          <u key={i}>
            <Marcado nodos={n.hijos} />
          </u>
        )
      })}
    </>
  )
}

/** Vista previa del documento: el título, el texto con datos de muestra y la firma. */
export default function Hoja({ vista }: { vista: VistaPrevia }) {
  return (
    <article className="hoja" aria-label="Vista previa del documento">
      <h4 className="hoja-titulo">{vista.titulo}</h4>
      {parseBloques(vista.texto).map((b, i) => {
        if (b.tipo === 'subtitulo')
          return (
            <h5 key={i} className="hoja-subtitulo">
              {b.texto}
            </h5>
          )
        if (b.tipo === 'tabla')
          return (
            <table key={i} className="hoja-tabla">
              <tbody>
                {b.filas.map((f, j) => (
                  <tr key={j}>
                    <td>
                      <Marcado nodos={f.etiqueta} />
                    </td>
                    <td>
                      <strong>
                        <Marcado nodos={f.valor} />
                      </strong>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )
        if (b.tipo === 'destacados')
          return (
            <div key={i} className="hoja-destacados">
              {b.filas.map((f, j) => (
                <div key={j}>
                  <small>{f.etiqueta.toUpperCase()}</small>
                  <strong>
                    <Marcado nodos={f.valor} />
                  </strong>
                </div>
              ))}
            </div>
          )
        if (b.tipo === 'ficha')
          return (
            <div key={i} className="hoja-ficha">
              <strong>{b.nombre}</strong>
              {b.lineas.map((l, j) => (
                <div key={j}>
                  <Marcado nodos={l} />
                </div>
              ))}
            </div>
          )
        return (
          <p key={i}>
            <Marcado nodos={b.contenido} />
          </p>
        )
      })}
      <div className="hoja-cierre">
        <small>ATENTAMENTE</small>
        {vista.firmante.nombre && <strong>{vista.firmante.nombre}</strong>}
        <span>{vista.firmante.cargo}</span>
      </div>
    </article>
  )
}

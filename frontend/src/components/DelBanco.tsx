import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import { consultaReporte } from '../api/reportes'
import type { Periodo } from '../api/reportes'
import type { Cobrado, Pagina, RenglonDelBanco } from '../api/types'
import { useDatos } from '../api/useDatos'
import { soloDia } from '../utils/fecha'
import { pesos } from '../utils/pesos'
import Paginacion from './Paginacion'
import { useAvisar } from './administracion/contextoAvisos'

export function Cifra({ de, cobrado }: { de: string; cobrado: Cobrado }) {
  return (
    <div className="cifra">
      <strong>{pesos(cobrado.total)}</strong>
      <span>
        {de}: {cobrado.pagos}
      </span>
    </div>
  )
}

/** El renglón tal como lo escribió el banco (o capturado a mano). */
export function Renglon({ titulo, de: r }: { titulo: string; de: RenglonDelBanco }) {
  return (
    <>
      <td data-label={titulo}>
        {soloDia(r.fecha)} {r.manual && <span className="etiqueta">Manual</span>}
        <span className="sub">{r.descripcion}</span>
      </td>
      <td data-label="Monto">{pesos(r.monto)}</td>
    </>
  )
}

type Conciliado = RenglonDelBanco & { conciliado_por: string | null }

interface Props<T> {
  ruta: string
  /** Los títulos de sus columnas. */
  titulo: string
  deQue: string
  periodo: Periodo
  cuantos: number
  nombre: (r: T) => string
  enlace: (r: T) => string | null
  /** Lo que se dice al deshacerlo. */
  deshecho: (r: T) => string
  onCambio: () => void
}

/** Lo ya conciliado en el periodo; se pide al abrirlo. */
export function Conciliados<T extends Conciliado>({
  ruta,
  titulo,
  deQue,
  periodo,
  cuantos,
  nombre,
  enlace,
  deshecho,
  onCambio,
}: Props<T>) {
  const [abierto, setAbierto] = useState(false)
  const [pagina, setPagina] = useState(1)
  const consulta = consultaReporte(periodo.desde, periodo.hasta, '')
  // `cuantos` no lo usa el servidor: al conciliar otro, cambia y se vuelve a pedir.
  const { datos, error } = useDatos<Pagina<T>>(
    abierto ? `${ruta}${consulta}${consulta ? '&' : '?'}page=${pagina}&de=${cuantos}` : null,
    'No se pudo cargar lo conciliado.',
  )
  const avisar = useAvisar()

  async function deshacer(r: T) {
    try {
      await api.post(`${ruta}${r.id}/deshacer/`, {})
      avisar(`Ya no está conciliado. ${deshecho(r)}`.trim())
      setPagina(1)
      onCambio()
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  return (
    <details className="mes ancho" onToggle={(e) => setAbierto(e.currentTarget.open)}>
      <summary>
        <strong>Ver lo ya conciliado</strong>
      </summary>
      {error && <p className="error">{error}</p>}
      {datos && (
        <>
          <table className="tabla-responsiva en-bloque">
            <thead>
              <tr>
                <th>{titulo}</th>
                <th>Monto</th>
                <th>{deQue}</th>
              </tr>
            </thead>
            <tbody>
              {datos.results.map((r) => {
                const a = enlace(r)
                return (
                  <tr key={r.id}>
                    <Renglon titulo={titulo} de={r} />
                    <td data-label={deQue}>
                      {a ? <Link to={a}>{nombre(r)}</Link> : nombre(r)}
                      <span className="sub">
                        {r.conciliado_por
                          ? r.manual
                            ? `Concilió ${r.conciliado_por} (manual)`
                            : `Concilió ${r.conciliado_por}`
                          : 'Se concilió por su folio'}
                      </span>
                      <p className="acciones">
                        <button
                          className="btn secundario pequeno"
                          aria-label={`Deshacer la conciliación de ${nombre(r)}`}
                          onClick={() => void deshacer(r)}
                        >
                          Deshacer
                        </button>
                      </p>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          <Paginacion pagina={pagina} total={datos.count} onCambio={setPagina} />
        </>
      )}
    </details>
  )
}

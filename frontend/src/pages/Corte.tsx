import { useState } from 'react'
import { alReves, consultaReporte, periodoDe } from '../api/reportes'
import type { CorteDePagos } from '../api/types'
import { useDatos } from '../api/useDatos'
import CamposPeriodo from '../components/administracion/CamposPeriodo'
import { mesLargo, soloDia } from '../utils/fecha'
import { pesos } from '../utils/pesos'

const CADA_MINUTO = 60_000
const cuantos = (n: number) => `${n} ${n === 1 ? 'pago' : 'pagos'}`

/** Lo cobrado en un periodo: por concepto, y por mes con sus días. */
export default function Corte() {
  const [periodo, setPeriodo] = useState(() => periodoDe('mes'))
  const { datos, error, enCurso } = useDatos<CorteDePagos>(
    alReves(periodo) ? null : `/pagos/corte/${consultaReporte(periodo.desde, periodo.hasta, '')}`,
    'No se pudo cargar el corte.',
    CADA_MINUTO,
  )
  return (
    <>
      <h1>Corte de caja</h1>
      <p className="ayuda">
        Los pagos ya confirmados, por la fecha del depósito, igual que en el estado de cuenta. No
        cuenta lo anulado ni lo que se marcó «Pagado» a mano en Trámites, que no trae monto.
      </p>
      <CamposPeriodo periodo={periodo} onCambio={setPeriodo} />
      {error && <p className="error">{error}</p>}
      {datos && !alReves(periodo) && (
        <div className={enCurso ? 'resultado cargando' : 'resultado'}>
          <div className="cifras">
            <div className="cifra">
              <strong>{pesos(datos.total)}</strong>
              <span>Cobrado en {cuantos(datos.pagos)}</span>
            </div>
          </div>
          {datos.pagos === 0 ? (
            <p className="vacio">No hay pagos confirmados con depósito en estas fechas.</p>
          ) : (
            <>
              <h2>Por concepto</h2>
              <Tabla
                titulo="Concepto"
                filas={datos.por_concepto.map((c) => ({ ...c, clave: c.id, texto: c.nombre }))}
              />
              <h2>Por mes y por día</h2>
              {datos.por_mes.map((m) => (
                // Con un solo mes se ven sus días de una vez.
                <details key={m.mes} className="mes" open={datos.por_mes.length === 1 || undefined}>
                  <summary>
                    <strong>{mesLargo(m.mes)}</strong> <span>{cuantos(m.pagos)}</span>{' '}
                    <strong>{pesos(m.total)}</strong>
                  </summary>
                  <Tabla
                    titulo="Día"
                    filas={m.dias.map((d) => ({ ...d, clave: d.fecha, texto: soloDia(d.fecha) }))}
                  />
                </details>
              ))}
            </>
          )}
        </div>
      )}
    </>
  )
}

interface Fila {
  clave: string | number
  texto: string
  pagos: number
  total: string
}

function Tabla({ titulo, filas }: { titulo: string; filas: Fila[] }) {
  return (
    <table className="tabla-montos">
      <thead>
        <tr>
          <th>{titulo}</th>
          <th>Pagos</th>
          <th>Cobrado</th>
        </tr>
      </thead>
      <tbody>
        {filas.map((f) => (
          <tr key={f.clave}>
            <td>{f.texto}</td>
            <td>{f.pagos}</td>
            <td>{pesos(f.total)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

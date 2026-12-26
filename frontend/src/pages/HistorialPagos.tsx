import { Link, useParams } from 'react-router-dom'
import type { HistorialDePagos } from '../api/types'
import { useDatos } from '../api/useDatos'
import { pesos } from '../utils/pesos'
import { soloDia } from '../utils/fecha'

/** Todo lo que ha pagado un alumno u otro cliente, de lo más nuevo a lo más viejo. */
export default function HistorialPagos() {
  const { matricula = '', tercero } = useParams()
  const { datos, error } = useDatos<HistorialDePagos>(
    tercero
      ? `/pagos/terceros/${encodeURIComponent(tercero)}/pagos/`
      : `/pagos/alumnos/${encodeURIComponent(matricula)}/pagos/`,
    'No se pudo cargar el historial de pagos.',
  )
  if (!datos) return <p className={error && 'error'}>{error || 'Cargando…'}</p>
  const { alumno, total, conciliado, pagos, a_mano } = datos
  return (
    <>
      <h1>{alumno.nombre}</h1>
      <p>
        {alumno.matricula ? `Matrícula ${alumno.matricula}. ` : 'Sin matrícula. '}
        {pagos.length > 0 ? (
          <>
            <strong>
              Ha pagado {pesos(total)} en {pagos.length} {pagos.length === 1 ? 'pago' : 'pagos'}.
            </strong>{' '}
            Ya conciliado con el banco: {pesos(conciliado)}.
          </>
        ) : (
          'Todavía no tiene pagos validados.'
        )}
      </p>
      {pagos.length > 0 && (
        <table className="tabla-responsiva">
          <thead>
            <tr>
              <th>Fecha del depósito</th>
              <th>Qué pagó</th>
              <th>Monto</th>
              <th>Folio o clave de rastreo</th>
              <th>En el banco</th>
              <th>Recibo oficial</th>
              <th>Ficha</th>
            </tr>
          </thead>
          <tbody>
            {pagos.map((p) => (
              <tr key={p.ficha}>
                <td data-label="Fecha del depósito">{soloDia(p.fecha)}</td>
                <td data-label="Qué pagó">{p.concepto}</td>
                <td data-label="Monto">{pesos(p.monto)}</td>
                <td data-label="Folio o clave de rastreo">{p.clave}</td>
                <td data-label="En el banco">{p.conciliado ? 'Conciliado' : 'Falta'}</td>
                <td data-label="Recibo oficial">{p.recibo || 'Falta'}</td>
                <td data-label="Ficha">
                  <Link className="folio" to={`/pagos/${p.ficha}`}>
                    {p.referencia}
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {a_mano.length > 0 && (
        <>
          <h2>Marcado como pagado en Trámites</h2>
          <p className="ayuda">Se registró a mano: no se sabe cuánto fue y no entra al total.</p>
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Fecha del documento</th>
                <th>Documento</th>
                <th>Recibo</th>
              </tr>
            </thead>
            <tbody>
              {a_mano.map((d) => (
                <tr key={d.codigo}>
                  <td data-label="Fecha del documento">{soloDia(d.fecha)}</td>
                  <td data-label="Documento">
                    <Link to={`/documento/${d.folio ?? d.codigo}`}>{d.nombre}</Link>
                  </td>
                  <td data-label="Recibo">{d.recibo || 'Sin recibo'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </>
  )
}

import { useState } from 'react'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import { alReves, consultaReporte, guardarArchivo, periodoDe } from '../api/reportes'
import type { Cobrado, CorteDePagos, Separado } from '../api/types'
import { useDatos } from '../api/useDatos'
import CamposPeriodo from '../components/administracion/CamposPeriodo'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { mesLargo, soloDia } from '../utils/fecha'
import { pesos } from '../utils/pesos'

const CADA_MINUTO = 60_000
const cuantos = (n: number) => `${n} ${n === 1 ? 'pago' : 'pagos'}`

/** Lo cobrado en un periodo, por concepto, por quién pagó y por mes: lo conciliado, aparte de lo validado. */
export default function Corte() {
  const avisar = useAvisar()
  const [periodo, setPeriodo] = useState(() => periodoDe('mes'))
  const [bajando, setBajando] = useState(false)
  const { datos, error, enCurso } = useDatos<CorteDePagos>(
    alReves(periodo) ? null : `/pagos/corte/${consultaReporte(periodo.desde, periodo.hasta, '')}`,
    'No se pudo cargar el corte.',
    CADA_MINUTO,
  )

  async function descargarAuditoria() {
    setBajando(true)
    try {
      const q = consultaReporte(periodo.desde, periodo.hasta, '')
      guardarArchivo(
        await api.blob(`/pagos/auditoria.zip${q}`),
        `auditoria-${periodo.desde}-${periodo.hasta}.zip`,
      )
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    } finally {
      setBajando(false)
    }
  }

  return (
    <>
      <h1>Corte de caja</h1>
      <p className="ayuda">
        Lo <strong>conciliado</strong> ya está en la cuenta del banco. Lo{' '}
        <strong>solo validado</strong> se revisó con su ticket o su transferencia, pero su depósito
        no está en los movimientos que se han subido. Solo cuenta lo que se pagó con ficha, por la
        fecha del depósito y sin lo anulado.
      </p>
      <CamposPeriodo periodo={periodo} onCambio={setPeriodo} />
      {!alReves(periodo) && (
        <p>
          <button
            className="btn secundario"
            disabled={bajando}
            onClick={() => void descargarAuditoria()}
          >
            {bajando ? 'Preparando carpeta…' : 'Descargar carpeta de auditoría (ZIP)'}
          </button>
        </p>
      )}
      {error && <p className="error">{error}</p>}
      {datos && !alReves(periodo) && (
        <div className={enCurso ? 'resultado cargando' : 'resultado'}>
          <div className="cifras">
            <Cifra de="Conciliado" cobrado={datos.conciliado} />
            <Cifra de="Solo validado" cobrado={datos.validado} />
          </div>
          {datos.por_mes.length === 0 ? (
            <p className="vacio">No hay pagos en estas fechas.</p>
          ) : (
            <>
              <h2>Por concepto</h2>
              <Tabla
                titulo="Concepto"
                filas={datos.por_concepto.map((c) => ({ ...c, clave: c.id, texto: c.nombre }))}
              />
              <h2>Por quién pagó</h2>
              <Tabla
                titulo="Quién pagó"
                filas={datos.por_tipo.map((t) => ({ ...t, clave: t.id, texto: t.nombre }))}
              />
              <h2>Por mes y por día</h2>
              {datos.por_mes.map((m) => (
                // Con un solo mes se ven sus días de una vez.
                <details key={m.mes} className="mes" open={datos.por_mes.length === 1 || undefined}>
                  <summary>
                    <strong>{mesLargo(m.mes)}</strong>{' '}
                    <span>Conciliado {pesos(m.conciliado.total)}</span>{' '}
                    <span>Solo validado {pesos(m.validado.total)}</span>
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

function Cifra({ de, cobrado }: { de: string; cobrado: Cobrado }) {
  return (
    <div className="cifra">
      <strong>{pesos(cobrado.total)}</strong>
      <span>
        {de}: {cuantos(cobrado.pagos)}
      </span>
    </div>
  )
}

interface Fila extends Separado {
  clave: string | number
  texto: string
}

function Tabla({ titulo, filas }: { titulo: string; filas: Fila[] }) {
  return (
    <table className="tabla-montos">
      <thead>
        <tr>
          <th>{titulo}</th>
          <th>Conciliado</th>
          <th>Solo validado</th>
        </tr>
      </thead>
      <tbody>
        {filas.map((f) => (
          <tr key={f.clave}>
            <td>{f.texto}</td>
            {[f.conciliado, f.validado].map((c, i) => (
              <td key={i}>
                {pesos(c.total)}
                <span className="sub">{cuantos(c.pagos)}</span>
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

import { useState } from 'react'
import { ApiError } from '../../api/client'
import { alReves, consultaReporte, descargarExcel, periodoDe } from '../../api/reportes'
import type { ResumenReporte, TipoDocumento } from '../../api/types'
import { useDatos } from '../../api/useDatos'
import CamposPeriodo from '../../components/administracion/CamposPeriodo'
import { BarraApilada, Barras, Tendencia } from '../../components/administracion/Graficas'

const inicial = periodoDe('mes')
const CADA_30_SEGUNDOS = 30_000

export default function Reportes() {
  const [periodo, setPeriodo] = useState(inicial)
  const { desde, hasta } = periodo
  const [tipo, setTipo] = useState('')
  const [errorDescarga, setErrorDescarga] = useState('')
  const [descargando, setDescargando] = useState(false)

  const { datos: tipos } = useDatos<TipoDocumento[]>('/tipos/', '')
  // Con un periodo al revés no se consulta: se avisa y se conservan los números anteriores.
  const { datos, error, enCurso, actualizado, recargar } = useDatos<ResumenReporte>(
    alReves(periodo) ? null : `/reportes/resumen/${consultaReporte(desde, hasta, tipo)}`,
    'No se pudo cargar el reporte.',
    CADA_30_SEGUNDOS,
  )

  async function bajarExcel() {
    setDescargando(true)
    setErrorDescarga('')
    try {
      await descargarExcel(desde, hasta, tipo)
    } catch (e) {
      const motivo = e instanceof ApiError ? e.detalle.detail : undefined
      setErrorDescarga(typeof motivo === 'string' ? motivo : 'No se pudo descargar el reporte.')
    } finally {
      setDescargando(false)
    }
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Reportes</h1>
        <span className="actualizado" aria-live="off">
          {actualizado &&
            `Actualizado a las ${actualizado.toLocaleTimeString('es-MX', { hour: '2-digit', minute: '2-digit' })} · se refresca solo `}
          <button className="btn pequeno secundario" onClick={recargar}>
            Actualizar
          </button>
        </span>
      </div>
      <p className="ayuda">
        Cuántos documentos se emitieron y cómo están de pago. Las fechas incluyen el primer y el
        último día.
      </p>
      <CamposPeriodo periodo={periodo} onCambio={setPeriodo}>
        <label>
          Tipo de documento
          <select value={tipo} onChange={(e) => setTipo(e.target.value)}>
            <option value="">Todos los documentos</option>
            {tipos?.map((t) => (
              <option key={t.id} value={t.id}>
                {t.clave} · {t.nombre}
              </option>
            ))}
          </select>
        </label>
      </CamposPeriodo>
      {(error || errorDescarga) && <p className="error">{error || errorDescarga}</p>}

      {datos && !alReves(periodo) && (
        <div className={enCurso ? 'resultado cargando' : 'resultado'}>
          <div className="cifras">
            <Cifra valor={datos.total} texto="Emitidos" />
            <Cifra valor={datos.vigentes} texto="Vigentes" />
            <Cifra valor={datos.cancelados} texto="Cancelados" />
          </div>

          {datos.total === 0 ? (
            <p>No hay documentos en este periodo.</p>
          ) : (
            <>
              <h3>Documentos emitidos {datos.serie.agrupar === 'mes' ? 'por mes' : 'por día'}</h3>
              <Tendencia puntos={datos.serie.puntos} agrupar={datos.serie.agrupar} />

              <h3>Pago de los documentos vigentes</h3>
              <BarraApilada partes={datos.por_pago} />
              <div className="cifras">
                {datos.por_pago.map((p) => (
                  <Cifra
                    key={p.clave}
                    valor={p.total}
                    texto={p.nombre}
                    alerta={p.clave === 'pendiente' && p.total > 0}
                  />
                ))}
              </div>

              <div className="reparto">
                <section>
                  <h3>Por tipo de documento</h3>
                  <Barras filas={datos.por_tipo} />
                </section>
                <section>
                  <h3>Por quien emitió</h3>
                  <Barras filas={datos.por_emisor} />
                </section>
                <section>
                  <h3>Por carrera (vigentes)</h3>
                  <Barras filas={datos.por_carrera} />
                </section>
              </div>
            </>
          )}

          <p>
            <button
              className="btn"
              disabled={descargando || datos.total === 0}
              onClick={() => void bajarExcel()}
            >
              {descargando ? 'Preparando…' : 'Descargar Excel'}
            </button>
          </p>
          <p className="ayuda">
            El Excel trae la hoja «Resumen» con estos conteos y la hoja «Documentos» con una fila
            por documento del periodo.
          </p>
        </div>
      )}
    </>
  )
}

function Cifra({
  valor,
  texto,
  alerta = false,
}: {
  valor: number
  texto: string
  alerta?: boolean
}) {
  return (
    <div className={alerta ? 'cifra alerta' : 'cifra'}>
      <strong>{valor}</strong>
      <span>{texto}</span>
    </div>
  )
}

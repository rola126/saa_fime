import { useEffect, useState } from 'react'
import { ApiError, api } from '../../api/client'
import { ATAJOS, consultaReporte, descargarExcel, periodoDe } from '../../api/reportes'
import type { AtajoPeriodo } from '../../api/reportes'
import type { ResumenReporte, TipoDocumento } from '../../api/types'

const inicial = periodoDe('mes')

export default function Reportes() {
  const [desde, setDesde] = useState(inicial.desde)
  const [hasta, setHasta] = useState(inicial.hasta)
  const [tipo, setTipo] = useState('')
  const [tipos, setTipos] = useState<TipoDocumento[]>([])
  const [datos, setDatos] = useState<ResumenReporte | null>(null)
  const [error, setError] = useState('')
  const [descargando, setDescargando] = useState(false)

  const alReves = desde !== '' && hasta !== '' && desde > hasta

  useEffect(() => {
    api
      .get<TipoDocumento[]>('/tipos/')
      .then(setTipos)
      .catch(() => setTipos([])) // sin tipos solo se pierde el filtro
  }, [])

  useEffect(() => {
    if (alReves) return
    let vigente = true // una respuesta tardía no debe pisar a la más reciente
    api
      .get<ResumenReporte>(`/reportes/resumen/${consultaReporte(desde, hasta, tipo)}`)
      .then((d) => {
        if (!vigente) return
        setDatos(d)
        setError('')
      })
      .catch(() => {
        if (vigente) setError('No se pudo cargar el reporte.')
      })
    return () => {
      vigente = false
    }
  }, [desde, hasta, tipo, alReves])

  function aplicar(atajo: AtajoPeriodo) {
    const p = periodoDe(atajo)
    setDesde(p.desde)
    setHasta(p.hasta)
  }

  async function bajarExcel() {
    setDescargando(true)
    setError('')
    try {
      await descargarExcel(desde, hasta, tipo)
    } catch (e) {
      const motivo = e instanceof ApiError ? e.detalle.detail : undefined
      setError(typeof motivo === 'string' ? motivo : 'No se pudo descargar el reporte.')
    } finally {
      setDescargando(false)
    }
  }

  return (
    <>
      <h2>Reportes</h2>
      <p className="ayuda">
        Cuántos documentos se emitieron y cómo están de pago. Las fechas incluyen el primer y el
        último día.
      </p>
      <div className="atajos">
        {ATAJOS.map((a) => (
          <button key={a.clave} className="btn secundario pequeno" onClick={() => aplicar(a.clave)}>
            {a.texto}
          </button>
        ))}
      </div>
      <div className="periodo">
        <label>
          Desde
          <input type="date" value={desde} onChange={(e) => setDesde(e.target.value)} />
        </label>
        <label>
          Hasta
          <input type="date" value={hasta} onChange={(e) => setHasta(e.target.value)} />
        </label>
        <label>
          Tipo de documento
          <select value={tipo} onChange={(e) => setTipo(e.target.value)}>
            <option value="">Todos los documentos</option>
            {tipos.map((t) => (
              <option key={t.id} value={t.id}>
                {t.clave} · {t.nombre}
              </option>
            ))}
          </select>
        </label>
      </div>
      {alReves && <p className="error">La fecha final es anterior a la inicial.</p>}
      {error && <p className="error">{error}</p>}

      {datos && !alReves && (
        <>
          <div className="cifras">
            <Cifra valor={datos.total} texto="Emitidos" />
            <Cifra valor={datos.vigentes} texto="Vigentes" />
            <Cifra valor={datos.cancelados} texto="Cancelados" />
          </div>

          {datos.total === 0 ? (
            <p>No hay documentos en este periodo.</p>
          ) : (
            <>
              <h3>Pago de los documentos vigentes</h3>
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

              <h3>Por tipo de documento</h3>
              <Tabla
                titulo="Tipo"
                columnas={['Emitidos', 'Cancelados']}
                filas={datos.por_tipo.map((t) => [t.nombre, t.total, t.cancelados])}
              />

              <h3>Por quien emitió</h3>
              <Tabla
                titulo="Usuario"
                columnas={['Emitidos', 'Cancelados']}
                filas={datos.por_emisor.map((e) => [e.nombre, e.total, e.cancelados])}
              />

              <h3>Por carrera (vigentes)</h3>
              <Tabla
                titulo="Carrera"
                columnas={['Documentos']}
                filas={datos.por_carrera.map((c) => [c.nombre, c.total])}
              />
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
        </>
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

function Tabla({
  titulo,
  columnas,
  filas,
}: {
  titulo: string
  columnas: string[]
  filas: (string | number)[][]
}) {
  return (
    <table className="tabla-responsiva">
      <thead>
        <tr>
          <th>{titulo}</th>
          {columnas.map((c) => (
            <th key={c}>{c}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {filas.map((fila) => (
          <tr key={String(fila[0])}>
            <td data-label={titulo}>{fila[0]}</td>
            {columnas.map((c, i) => (
              <td key={c} data-label={c}>
                {fila[i + 1]}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

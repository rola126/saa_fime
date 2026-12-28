import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import type { CandidatosRespuestaAE, LiberacionAE, ResumenAE } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { liberaAE } from '../modulos'
import { soloDia } from '../utils/fecha'

export default function LiberacionAEPage() {
  const { perfil } = useAuth()
  const puedeLiberar = Boolean(perfil && liberaAE(perfil))
  const [periodo, setPeriodo] = useState('')
  const [carrera, setCarrera] = useState('')
  const [candidatos, setCandidatos] = useState<CandidatosRespuestaAE | null>(null)
  const [historial, setHistorial] = useState<LiberacionAE[]>([])
  const [seleccion, setSeleccion] = useState<number[]>([])
  const [cantidad, setCantidad] = useState(1)
  const [observaciones, setObservaciones] = useState('')
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')

  const cargar = useCallback(async (per?: string, car?: string) => {
    const qs = new URLSearchParams()
    if (per) qs.set('periodo', per)
    if (car) qs.set('carrera', car)
    try {
      const [cands, hist] = await Promise.all([
        api.get<CandidatosRespuestaAE>(`/extracurriculares/candidatos/?${qs}`),
        api.get<LiberacionAE[]>(`/extracurriculares/liberaciones/?${qs}`),
      ])
      setCandidatos(cands)
      setHistorial(hist)
      setSeleccion([])
    } catch (e) {
      setError(primerMensaje(e))
    }
  }, [])

  useEffect(() => {
    api
      .get<ResumenAE>('/extracurriculares/resumen/')
      .then((res) => {
        setPeriodo(res.periodo)
        return cargar(res.periodo, '')
      })
      .catch((e) => setError(primerMensaje(e)))
  }, [cargar])

  async function liberarSeleccionadas() {
    if (!seleccion.length || !periodo) return
    setError('')
    setAviso('')
    try {
      const res = await api.post<{ liberaciones: LiberacionAE[] }>('/extracurriculares/liberar/', {
        alumnos: seleccion,
        periodo: periodo.trim(),
        cantidad,
        observaciones: observaciones.trim(),
      })
      setAviso(`Se emitieron ${res.liberaciones.length} liberación(es) AE.`)
      setObservaciones('')
      await cargar(periodo.trim(), carrera.trim())
    } catch (e) {
      setError(primerMensaje(e))
    }
  }

  async function verConstancia(id: number) {
    try {
      await abrirArchivo(`/extracurriculares/liberaciones/${id}/pdf/`)
    } catch (e) {
      setError(mensajeDePdf(e))
    }
  }

  const toggle = (id: number) =>
    setSeleccion((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]))

  return (
    <>
      <h1>Liberación AE1 a AE6</h1>
      <p className="ayuda">
        Cada 40 horas válidas (con tope de 40 h por área; el excedente no se contabiliza) acreditan
        la siguiente materia AE en orden secuencial. Se permiten hasta 2 liberaciones por semestre.
      </p>

      <div className="herramientas">
        <input
          value={periodo}
          onChange={(e) => setPeriodo(e.target.value)}
          placeholder="Periodo (ej. 2027-1)"
          aria-label="Periodo de liberación"
        />
        <input
          type="search"
          value={carrera}
          onChange={(e) => setCarrera(e.target.value)}
          placeholder="Filtrar por carrera"
          aria-label="Filtrar por carrera"
        />
        <button
          type="button"
          className="btn secundario"
          onClick={() => void cargar(periodo.trim(), carrera.trim())}
        >
          Actualizar
        </button>
      </div>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {aviso && (
        <p className="aviso" role="status">
          {aviso}
        </p>
      )}

      <section className="bloque">
        <h2>Candidatos listos para liberar ({candidatos?.total ?? 0})</h2>
        {puedeLiberar && (candidatos?.candidatos.length ?? 0) > 0 && (
          <div className="barra-seleccion">
            <label className="casilla-linea">
              <span>Liberar por alumno:</span>
              <select
                value={cantidad}
                onChange={(e) => setCantidad(Number(e.target.value))}
                aria-label="Cantidad a liberar"
              >
                <option value={1}>1 materia AE</option>
                <option value={2}>2 materias AE</option>
              </select>
            </label>
            <input
              placeholder="Observaciones (opcional)"
              value={observaciones}
              onChange={(e) => setObservaciones(e.target.value)}
            />
            <button
              type="button"
              className="btn"
              disabled={seleccion.length === 0}
              onClick={() => void liberarSeleccionadas()}
            >
              Liberar seleccionadas ({seleccion.length})
            </button>
          </div>
        )}
        {!candidatos ? (
          <p role="status">Cargando candidatos…</p>
        ) : candidatos.candidatos.length === 0 ? (
          <p className="vacio">No hay alumnos listos para liberar en este semestre.</p>
        ) : (
          <table className="tabla-responsiva">
            <thead>
              <tr>
                {puedeLiberar && <th>Elegir</th>}
                <th>Matrícula</th>
                <th>Alumno</th>
                <th>Carrera</th>
                <th>H. válidas / perdidas</th>
                <th>AE liberadas</th>
                <th>Este semestre</th>
                <th>Siguiente(s)</th>
              </tr>
            </thead>
            <tbody>
              {candidatos.candidatos.map((c) => (
                <tr key={c.alumno_id}>
                  {puedeLiberar && (
                    <td data-label="Elegir">
                      <input
                        type="checkbox"
                        checked={seleccion.includes(c.alumno_id)}
                        disabled={c.liberables_ahora < cantidad}
                        aria-label={`Seleccionar a ${c.nombre}`}
                        onChange={() => toggle(c.alumno_id)}
                      />
                    </td>
                  )}
                  <td data-label="Matrícula">{c.matricula}</td>
                  <td data-label="Alumno">{c.nombre}</td>
                  <td data-label="Carrera">{c.carrera}</td>
                  <td data-label="Horas">
                    {c.horas_validas_totales} h
                    {c.horas_perdidas_totales > 0 ? ` (${c.horas_perdidas_totales} h perd.)` : ''}
                  </td>
                  <td data-label="Liberadas">{c.niveles_liberados} / 6</td>
                  <td data-label="Semestre">
                    {c.liberadas_en_periodo} / {candidatos.max_por_semestre}
                  </td>
                  <td data-label="Siguiente">{c.siguientes_claves.join(', ')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section className="bloque">
        <h2>Historial de liberaciones ({historial.length})</h2>
        {historial.length === 0 ? (
          <p className="vacio">Sin liberaciones registradas para este filtro.</p>
        ) : (
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Folio</th>
                <th>AE</th>
                <th>Periodo</th>
                <th>Alumno</th>
                <th>Horas válidas</th>
                <th>Fecha</th>
                <th>Constancia</th>
              </tr>
            </thead>
            <tbody>
              {historial.map((h) => (
                <tr key={h.id}>
                  <td data-label="Folio">{h.folio}</td>
                  <td data-label="AE">
                    <span className="etiqueta pagado">{h.clave}</span>
                  </td>
                  <td data-label="Periodo">{h.periodo}</td>
                  <td data-label="Alumno">
                    {h.alumno_nombre} ({h.matricula})
                  </td>
                  <td data-label="Horas">{h.horas_acumuladas} h</td>
                  <td data-label="Fecha">{soloDia(h.liberada_en)}</td>
                  <td data-label="Constancia">
                    <button
                      type="button"
                      className="btn secundario pequeno"
                      onClick={() => void verConstancia(h.id)}
                    >
                      Constancia PDF
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </>
  )
}

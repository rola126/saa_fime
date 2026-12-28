import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import { mensajeDePdf } from '../api/pdf'
import { guardarArchivo } from '../api/reportes'
import type { AvanceAE, ResumenAE, RezagoAE } from '../api/types'
import { soloDia } from '../utils/fecha'

export default function ReportesAE() {
  const [vista, setVista] = useState<'avance' | 'rezago'>('avance')
  const [periodo, setPeriodo] = useState('')
  const [carrera, setCarrera] = useState('')
  const [q, setQ] = useState('')
  const [avance, setAvance] = useState<AvanceAE | null>(null)
  const [rezago, setRezago] = useState<RezagoAE | null>(null)
  const [error, setError] = useState('')

  const cargar = useCallback(async (per: string, car: string, busq: string) => {
    const qs = new URLSearchParams()
    if (per) qs.set('periodo', per)
    if (car) qs.set('carrera', car)
    if (busq) qs.set('q', busq)
    try {
      const [av, rz] = await Promise.all([
        api.get<AvanceAE>(`/extracurriculares/avance/?${qs}`),
        api.get<RezagoAE>(`/extracurriculares/rezago/?${qs}`),
      ])
      setAvance(av)
      setRezago(rz)
    } catch (e) {
      setError(primerMensaje(e))
    }
  }, [])

  useEffect(() => {
    api
      .get<ResumenAE>('/extracurriculares/resumen/')
      .then((res) => {
        setPeriodo(res.periodo)
        return cargar(res.periodo, '', '')
      })
      .catch((e) => setError(primerMensaje(e)))
  }, [cargar])

  async function descargar(tipo: 'avance' | 'rezago') {
    const qs = new URLSearchParams()
    if (periodo.trim()) qs.set('periodo', periodo.trim())
    if (carrera.trim()) qs.set('carrera', carrera.trim())
    if (tipo === 'avance' && q.trim()) qs.set('q', q.trim())
    try {
      guardarArchivo(await api.blob(`/extracurriculares/${tipo}.xlsx?${qs}`), `ae-${tipo}.xlsx`)
    } catch (e) {
      setError(mensajeDePdf(e))
    }
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Avance y rezago AE</h1>
        <button type="button" className="btn secundario" onClick={() => void descargar(vista)}>
          Descargar Excel ({vista})
        </button>
      </div>

      <div className="pestanas" role="tablist" aria-label="Tipo de reporte AE">
        <button
          type="button"
          role="tab"
          aria-selected={vista === 'avance'}
          className={vista === 'avance' ? 'chip activo' : 'chip'}
          onClick={() => setVista('avance')}
        >
          Avance
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={vista === 'rezago'}
          className={vista === 'rezago' ? 'chip activo' : 'chip'}
          onClick={() => setVista('rezago')}
        >
          Rezago ({rezago?.total ?? 0})
        </button>
      </div>

      <div className="herramientas">
        <input
          type="search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Matrícula o nombre"
          aria-label="Buscar alumno"
        />
        <input
          value={periodo}
          onChange={(e) => setPeriodo(e.target.value)}
          placeholder="Periodo (ej. 2027-1)"
          aria-label="Periodo del reporte"
        />
        <input
          value={carrera}
          onChange={(e) => setCarrera(e.target.value)}
          placeholder="Filtrar por carrera"
          aria-label="Filtrar por carrera"
        />
        <button
          type="button"
          className="btn secundario"
          onClick={() => void cargar(periodo.trim(), carrera.trim(), q.trim())}
        >
          Aplicar
        </button>
      </div>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {vista === 'avance' && avance && (
        <>
          <section className="bloque">
            <h2>Resumen por área</h2>
            <table className="tabla-responsiva">
              <thead>
                <tr>
                  <th>Área</th>
                  <th>Tope</th>
                  <th>Horas válidas</th>
                  <th>Horas perdidas</th>
                  <th>Alumnos cubiertos</th>
                </tr>
              </thead>
              <tbody>
                {avance.resumen_por_area.map((a) => (
                  <tr key={a.area_id}>
                    <td data-label="Área">{a.nombre}</td>
                    <td data-label="Tope">{a.tope_horas} h</td>
                    <td data-label="Válidas">{a.horas_validas} h</td>
                    <td data-label="Perdidas">{a.horas_perdidas} h</td>
                    <td data-label="Cubiertos">{a.alumnos_cubiertos}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
          <section className="bloque">
            <h2>Resumen por carrera</h2>
            <table className="tabla-responsiva">
              <thead>
                <tr>
                  <th>Carrera</th>
                  <th>Alumnos</th>
                  <th>Con horas</th>
                  <th>Promedio h</th>
                  <th>Liberaciones</th>
                  <th>Completos (AE6)</th>
                  <th>Listos</th>
                </tr>
              </thead>
              <tbody>
                {avance.resumen_por_carrera.map((c) => (
                  <tr key={c.carrera}>
                    <td data-label="Carrera">{c.carrera}</td>
                    <td data-label="Alumnos">{c.alumnos}</td>
                    <td data-label="Con horas">{c.con_horas}</td>
                    <td data-label="Promedio">{c.promedio_horas} h</td>
                    <td data-label="Liberaciones">{c.liberaciones}</td>
                    <td data-label="Completos">{c.completos}</td>
                    <td data-label="Listos">{c.listos_liberar}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </>
      )}

      {vista === 'rezago' && rezago && (
        <section className="bloque">
          <h2>Alumnos activos en rezago (&gt; {rezago.dias_umbral} días sin actividad)</h2>
          {rezago.alumnos.length === 0 ? (
            <p className="vacio">No hay alumnos en rezago.</p>
          ) : (
            <table className="tabla-responsiva">
              <thead>
                <tr>
                  <th>Matrícula</th>
                  <th>Alumno</th>
                  <th>Carrera</th>
                  <th>Horas válidas</th>
                  <th>AE liberadas</th>
                  <th>Última actividad</th>
                  <th>Motivo</th>
                </tr>
              </thead>
              <tbody>
                {rezago.alumnos.map((a) => (
                  <tr key={a.alumno_id}>
                    <td data-label="Matrícula">{a.matricula}</td>
                    <td data-label="Alumno">{a.nombre}</td>
                    <td data-label="Carrera">{a.carrera}</td>
                    <td data-label="Horas">{a.horas_validas_totales} h</td>
                    <td data-label="AE">{a.niveles_liberados} / 6</td>
                    <td data-label="Última">
                      {a.ultima_actividad ? soloDia(a.ultima_actividad) : 'Sin registros'}
                    </td>
                    <td data-label="Motivo">{a.motivo}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}
    </>
  )
}

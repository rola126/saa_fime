import { useState } from 'react'
import { ApiError, api, urlApi } from '../api/client'
import { primerMensaje } from '../api/errores'
import type { PaginaDeAlumno, PortalExtracurriculares } from '../api/types'
import { soloDia } from '../utils/fecha'

interface Props {
  datos: PortalExtracurriculares
  onCambio: (nuevo: PaginaDeAlumno) => void
  onSalir: (motivo?: string) => Promise<void>
}

export default function ExtracurricularesAlumno({ datos, onCambio, onSalir }: Props) {
  const { progreso, inscripciones, disponibles } = datos
  const [enviando, setEnviando] = useState(false)
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')

  async function inscribirse(actividad: number) {
    setEnviando(true)
    setError('')
    setAviso('')
    try {
      const resp = await api.publico<PaginaDeAlumno>('/extracurriculares/portal/inscribirse/', {
        actividad,
      })
      setAviso(resp.aviso_ae || 'Te inscribiste correctamente en la actividad.')
      onCambio(resp)
    } catch (e) {
      if (e instanceof ApiError && e.status === 401)
        return void onSalir('Tu sesión terminó. Vuelve a entrar para continuar.')
      setError(primerMensaje(e))
    }
    setEnviando(false)
  }

  async function cancelar(inscripcion: number) {
    setEnviando(true)
    setError('')
    setAviso('')
    try {
      const resp = await api.publico<PaginaDeAlumno>(
        '/extracurriculares/portal/cancelar-inscripcion/',
        { inscripcion },
      )
      setAviso('Tu inscripción se canceló.')
      onCambio(resp)
    } catch (e) {
      if (e instanceof ApiError && e.status === 401)
        return void onSalir('Tu sesión terminó. Vuelve a entrar para continuar.')
      setError(primerMensaje(e))
    }
    setEnviando(false)
  }

  return (
    <div role="tabpanel" aria-label="Extracurriculares">
      <div className="cifras">
        <div className="cifra">
          <strong>
            {progreso.horas_validas_totales} / {progreso.max_horas_total} h
          </strong>
          <span>horas válidas acumuladas</span>
        </div>
        <div className="cifra">
          <strong>
            {progreso.niveles_liberados} / {progreso.total_niveles}
          </strong>
          <span>materias AE liberadas</span>
        </div>
        <div className="cifra">
          <strong>
            {progreso.liberadas_en_periodo} / {progreso.max_liberaciones_por_semestre}
          </strong>
          <span>liberaciones este semestre</span>
        </div>
      </div>

      <p className="ayuda">
        Cada 40 horas válidas acreditan el siguiente nivel (AE1 a AE6). Cada área tiene tope de 40
        horas; si cubres un área y sigues participando, esas horas adicionales no se contabilizarán.
      </p>

      {progreso.horas_perdidas_totales > 0 && (
        <p className="aviso alerta">
          Tienes {progreso.horas_perdidas_totales} h fuera de tope que no se contabilizan para AE.
        </p>
      )}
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
        <h2>Avance por área</h2>
        <ul className="barras">
          {progreso.areas.map((a) => {
            const pct = Math.min(100, Math.round((a.horas_validas / a.tope_horas) * 100))
            return (
              <li key={a.area_id}>
                <span className="barra-nombre">
                  {a.nombre} {a.cubierta && <span className="etiqueta pagado">Cubierta</span>}
                </span>
                <span className="barra-valor">
                  {a.horas_validas} / {a.tope_horas} h
                  {a.horas_perdidas > 0 && <small> · {a.horas_perdidas} h no contadas</small>}
                </span>
                <span className="barra-pista" aria-hidden="true">
                  <span className="barra-relleno" style={{ width: `${pct}%` }} />
                </span>
              </li>
            )
          })}
        </ul>
      </section>

      {progreso.liberadas.length > 0 && (
        <section className="bloque">
          <h2>Mis liberaciones AE</h2>
          <ul className="derivaciones">
            {progreso.liberadas.map((lib) => (
              <li key={lib.id}>
                <strong>
                  {lib.clave} ({lib.folio})
                </strong>
                <span>Periodo {lib.periodo}</span>
                <span className="entero">
                  <a
                    className="btn secundario pequeno"
                    href={urlApi(`/extracurriculares/portal/liberaciones/${lib.id}/pdf/`)}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Constancia PDF
                  </a>
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="bloque">
        <h2>Mis inscripciones ({inscripciones.length})</h2>
        {inscripciones.length === 0 ? (
          <p className="vacio">No estás inscrito en actividades activas.</p>
        ) : (
          <ul className="derivaciones">
            {inscripciones.map((i) => (
              <li key={i.id}>
                <strong>{i.actividad_nombre}</strong>
                <span>
                  {i.area_nombre} · {i.horas_acreditadas} / {i.horas_valor} h
                </span>
                {i.puede_cancelar && (
                  <span className="entero">
                    <button
                      type="button"
                      className="btn secundario pequeno"
                      disabled={enviando}
                      onClick={() => void cancelar(i.id)}
                    >
                      Cancelar inscripción
                    </button>
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="bloque">
        <h2>Actividades disponibles ({disponibles.length})</h2>
        {disponibles.length === 0 ? (
          <p className="vacio">No hay actividades abiertas para tu carrera en este momento.</p>
        ) : (
          <ul className="derivaciones">
            {disponibles.map((act) => (
              <li key={act.id}>
                <strong>{act.nombre}</strong>
                <span>
                  {act.area_nombre} · {act.horas_valor} h · {soloDia(act.fecha_inicio)} –{' '}
                  {soloDia(act.fecha_fin)}
                  {act.cupo_disponible !== null ? ` · Cupo: ${act.cupo_disponible}` : ''}
                </span>
                {act.aviso_tope && <span className="entero aviso alerta">{act.aviso_tope}</span>}
                <span className="entero acciones">
                  {act.con_programa && (
                    <a
                      className="btn secundario pequeno"
                      href={urlApi(`/extracurriculares/portal/actividades/${act.id}/programa/`)}
                      target="_blank"
                      rel="noreferrer"
                    >
                      Ver programa
                    </a>
                  )}
                  {act.inscrito ? (
                    <span className="etiqueta pagado">Inscrito</span>
                  ) : act.inscripcion_abierta &&
                    (act.cupo_disponible === null || act.cupo_disponible > 0) ? (
                    <button
                      type="button"
                      className="btn pequeno"
                      disabled={enviando}
                      aria-label={`Inscribirme a ${act.nombre}`}
                      onClick={() => void inscribirse(act.id)}
                    >
                      Inscribirme
                    </button>
                  ) : null}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}

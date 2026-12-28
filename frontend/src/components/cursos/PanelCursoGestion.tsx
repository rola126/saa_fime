import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, api } from '../../api/client'
import type {
  AvisoCursoItem,
  CursoAdmin,
  EstadisticasCurso,
  MensajeCursoItem,
  SesionCursoAdmin,
} from '../../api/types'
import { Campo } from '../administracion/Formulario'
import MarkdownSeguro from '../MarkdownSeguro'

interface ParticipanteLista {
  id: number
  folio: string
  participante_nombre: string
  asistencia_pct: number
  presente: boolean
}

const esUrlSegura = (url: string) => {
  try {
    const parsed = new URL(url)
    return parsed.protocol === 'http:' || parsed.protocol === 'https:'
  } catch {
    return false
  }
}

const fechaLegible = (iso: string) =>
  new Date(iso).toLocaleDateString('es-MX', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  })

interface Props {
  curso: CursoAdmin
  puedeEditar: boolean
  onAviso: (texto: string) => void
  onError: (texto: string) => void
  onRecargar: () => Promise<void>
}

/** Panel operativo del curso: estadísticas, sesiones/pase de lista, avisos y dudas. */
export default function PanelCursoGestion({
  curso,
  puedeEditar,
  onAviso,
  onError,
  onRecargar,
}: Props) {
  const [stats, setStats] = useState<EstadisticasCurso | null>(null)
  const [avisos, setAvisos] = useState<AvisoCursoItem[]>([])
  const [mensajes, setMensajes] = useState<MensajeCursoItem[]>([])
  const [sesiones, setSesiones] = useState<SesionCursoAdmin[]>([])

  const [formAviso, setFormAviso] = useState({ titulo: '', mensaje: '', fijado: false })
  const [respuestaTexto, setRespuestaTexto] = useState('')
  const [respuestaLeccion, setRespuestaLeccion] = useState('')
  const [formSesion, setFormSesion] = useState({
    titulo: '',
    fecha: '',
    hora_inicio: '',
    hora_fin: '',
    lugar_o_enlace: '',
    orden: '1',
  })

  const [listaActiva, setListaActiva] = useState<SesionCursoAdmin | null>(null)
  const [inscritosLista, setInscritosLista] = useState<ParticipanteLista[]>([])
  const [presentes, setPresentes] = useState<number[]>([])
  const [cargandoLista, setCargandoLista] = useState(false)

  const cargarTodo = useCallback(async () => {
    try {
      const [st, av, ms, ss] = await Promise.all([
        api.get<EstadisticasCurso>(`/cursos/catalogo/${curso.id}/estadisticas/`),
        api.get<AvisoCursoItem[]>(`/cursos/catalogo/${curso.id}/avisos/`),
        api.get<MensajeCursoItem[]>(`/cursos/catalogo/${curso.id}/mensajes/`),
        api.get<SesionCursoAdmin[]>(`/cursos/catalogo/${curso.id}/sesiones/`),
      ])
      setStats(st)
      setAvisos(av)
      setMensajes(ms)
      setSesiones(ss)
    } catch (err) {
      onError(
        err instanceof ApiError
          ? err.message
          : 'No se pudo cargar la información operativa del curso.',
      )
    }
  }, [curso.id, onError])

  useEffect(() => {
    void cargarTodo()
    setListaActiva(null)
  }, [cargarTodo])

  const publicarAviso = async (e: FormEvent) => {
    e.preventDefault()
    onError('')
    try {
      await api.post(`/cursos/catalogo/${curso.id}/avisos/`, {
        titulo: formAviso.titulo.trim(),
        mensaje: formAviso.mensaje.trim(),
        fijado: formAviso.fijado,
      })
      setFormAviso({ titulo: '', mensaje: '', fijado: false })
      onAviso('Aviso publicado.')
      await cargarTodo()
    } catch (err) {
      onError(
        err instanceof ApiError
          ? (Object.values(err.campos())[0] ?? err.message)
          : 'No se pudo publicar el aviso.',
      )
    }
  }

  const toggleFijarAviso = async (aviso: AvisoCursoItem) => {
    onError('')
    try {
      await api.patch(`/cursos/avisos/${aviso.id}/`, { fijado: !aviso.fijado })
      await cargarTodo()
    } catch (err) {
      onError(err instanceof ApiError ? err.message : 'No se pudo actualizar el aviso.')
    }
  }

  const borrarAviso = async (avisoId: number) => {
    onError('')
    try {
      await api.delete(`/cursos/avisos/${avisoId}/`)
      onAviso('Aviso eliminado.')
      await cargarTodo()
    } catch (err) {
      onError(err instanceof ApiError ? err.message : 'No se pudo eliminar el aviso.')
    }
  }

  const responderForo = async (e: FormEvent) => {
    e.preventDefault()
    onError('')
    try {
      await api.post(`/cursos/catalogo/${curso.id}/mensajes/`, {
        leccion: respuestaLeccion ? Number(respuestaLeccion) : null,
        texto: respuestaTexto.trim(),
      })
      setRespuestaTexto('')
      setRespuestaLeccion('')
      onAviso('Respuesta publicada en el foro.')
      await cargarTodo()
    } catch (err) {
      onError(
        err instanceof ApiError
          ? (Object.values(err.campos())[0] ?? err.message)
          : 'No se pudo publicar la respuesta.',
      )
    }
  }

  const borrarMensaje = async (mensajeId: number) => {
    onError('')
    try {
      await api.delete(`/cursos/mensajes/${mensajeId}/`)
      await cargarTodo()
    } catch (err) {
      onError(err instanceof ApiError ? err.message : 'No se pudo eliminar el mensaje.')
    }
  }

  const crearSesion = async (e: FormEvent) => {
    e.preventDefault()
    onError('')
    try {
      await api.post(`/cursos/catalogo/${curso.id}/sesiones/`, {
        titulo: formSesion.titulo.trim(),
        fecha: formSesion.fecha,
        hora_inicio: formSesion.hora_inicio || null,
        hora_fin: formSesion.hora_fin || null,
        lugar_o_enlace: formSesion.lugar_o_enlace.trim(),
        orden: Number(formSesion.orden) || sesiones.length + 1,
      })
      setFormSesion({
        titulo: '',
        fecha: '',
        hora_inicio: '',
        hora_fin: '',
        lugar_o_enlace: '',
        orden: String(sesiones.length + 2),
      })
      onAviso('Sesión programada.')
      await cargarTodo()
    } catch (err) {
      onError(
        err instanceof ApiError
          ? (Object.values(err.campos())[0] ?? err.message)
          : 'No se pudo crear la sesión.',
      )
    }
  }

  const borrarSesion = async (sesionId: number) => {
    onError('')
    try {
      await api.delete(`/cursos/sesiones/${sesionId}/`)
      if (listaActiva?.id === sesionId) setListaActiva(null)
      onAviso('Sesión eliminada y asistencia recalculada.')
      await cargarTodo()
      await onRecargar()
    } catch (err) {
      onError(err instanceof ApiError ? err.message : 'No se pudo eliminar la sesión.')
    }
  }

  const abrirLista = async (sesion: SesionCursoAdmin) => {
    setListaActiva(sesion)
    setPresentes(sesion.presentes_ids)
    setCargandoLista(true)
    onError('')
    try {
      const res = await api.get<{ sesion: number; participantes: ParticipanteLista[] }>(
        `/cursos/sesiones/${sesion.id}/lista/`,
      )
      setInscritosLista(res.participantes)
      setPresentes(res.participantes.filter((p) => p.presente).map((p) => p.id))
    } catch (err) {
      onError(err instanceof ApiError ? err.message : 'No se pudo cargar la lista de inscritos.')
    } finally {
      setCargandoLista(false)
    }
  }

  const togglePresente = (insId: number) => {
    setPresentes((prev) =>
      prev.includes(insId) ? prev.filter((id) => id !== insId) : [...prev, insId],
    )
  }

  const guardarLista = async () => {
    if (!listaActiva) return
    onError('')
    try {
      const res = await api.post<{ total_inscritos: number; presentes: number }>(
        `/cursos/sesiones/${listaActiva.id}/lista/`,
        { presentes },
      )
      onAviso(
        `Lista guardada (${res.presentes}/${res.total_inscritos} presentes). Asistencias recalculadas.`,
      )
      setListaActiva(null)
      await cargarTodo()
      await onRecargar()
    } catch (err) {
      onError(err instanceof ApiError ? err.message : 'No se pudo guardar el pase de lista.')
    }
  }

  const leccionesCurso = (curso.modulos ?? []).flatMap((m) =>
    m.lecciones.map((l) => ({ id: l.id, titulo: `${m.orden}. ${l.titulo}` })),
  )

  return (
    <div style={{ marginTop: '1.5rem' }}>
      <div
        className="encabezado-seccion"
        style={{ borderTop: '2px solid var(--borde)', paddingTop: '1rem' }}
      >
        <h3>Estadísticas del curso</h3>
        {curso.publicado && (
          <Link className="btn secundario" to={`/cursos/${curso.clave}`}>
            Ver en /cursos
          </Link>
        )}
      </div>

      {stats && (
        <div className="cifras" style={{ marginBottom: '1rem' }}>
          <div className="cifra">
            <strong>{stats.total_inscritos}</strong>
            <span>inscritos vigentes</span>
          </div>
          <div className="cifra">
            <strong>{stats.tasa_completado_pct}%</strong>
            <span>tasa de terminación</span>
          </div>
          <div className="cifra">
            <strong>{stats.avance_promedio_pct}%</strong>
            <span>avance promedio</span>
          </div>
          <div className="cifra">
            <strong>
              {stats.promedio_calificacion !== null ? `${stats.promedio_calificacion}%` : '—'}
            </strong>
            <span>promedio final</span>
          </div>
          <div className={stats.entregas_por_revisar > 0 ? 'cifra alerta' : 'cifra'}>
            <strong>{stats.entregas_por_revisar}</strong>
            <span>entregas por revisar</span>
          </div>
          <div className="cifra">
            <strong>{stats.badges_emitidas}</strong>
            <span>insignias emitidas</span>
          </div>
        </div>
      )}

      <h3 style={{ marginTop: '1.5rem' }}>Sesiones y pase de lista</h3>
      <p className="ayuda">
        Al pasar lista por sesión, el sistema recalcula automáticamente el porcentaje de asistencia
        de cada participante y concluye a quienes cumplan los requisitos.
      </p>
      {sesiones.length === 0 ? (
        <p className="vacio">Sin sesiones programadas.</p>
      ) : (
        <table className="tabla-responsiva" style={{ marginBottom: '0.75rem' }}>
          <thead>
            <tr>
              <th>Sesión</th>
              <th>Fecha y horario</th>
              <th>Lugar o enlace</th>
              <th>Presentes</th>
              <th>Acciones</th>
            </tr>
          </thead>
          <tbody>
            {sesiones.map((s) => (
              <tr key={s.id}>
                <td data-label="Sesión">
                  <strong>
                    {s.orden}. {s.titulo}
                  </strong>
                </td>
                <td data-label="Fecha y horario">
                  {s.fecha}
                  {s.hora_inicio ? ` · ${s.hora_inicio.slice(0, 5)}` : ''}
                  {s.hora_fin ? `–${s.hora_fin.slice(0, 5)}` : ''}
                </td>
                <td data-label="Lugar o enlace">
                  {s.lugar_o_enlace ? (
                    esUrlSegura(s.lugar_o_enlace) ? (
                      <a href={s.lugar_o_enlace} target="_blank" rel="noopener noreferrer">
                        Abrir enlace
                      </a>
                    ) : (
                      s.lugar_o_enlace
                    )
                  ) : (
                    '—'
                  )}
                </td>
                <td data-label="Presentes">{s.total_presentes}</td>
                <td data-label="Acciones">
                  {puedeEditar && (
                    <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
                      <button
                        className="btn secundario"
                        type="button"
                        onClick={() => void abrirLista(s)}
                      >
                        Pasar lista
                      </button>
                      <button
                        className="btn secundario"
                        type="button"
                        onClick={() => void borrarSesion(s.id)}
                      >
                        Borrar
                      </button>
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {listaActiva && puedeEditar && (
        <div
          className="aviso-curso"
          style={{ marginBottom: '1rem', padding: '0.75rem', border: '2px solid var(--azul)' }}
        >
          <div className="encabezado-seccion">
            <strong>Pase de lista: {listaActiva.titulo}</strong>
            <button className="btn secundario" type="button" onClick={() => setListaActiva(null)}>
              Cerrar
            </button>
          </div>
          {cargandoLista ? (
            <p>Cargando participantes…</p>
          ) : inscritosLista.length === 0 ? (
            <p className="vacio">No hay participantes activos en este curso.</p>
          ) : (
            <>
              <div style={{ display: 'grid', gap: '0.35rem', margin: '0.5rem 0' }}>
                {inscritosLista.map((ins) => (
                  <label
                    key={ins.id}
                    style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}
                  >
                    <input
                      type="checkbox"
                      checked={presentes.includes(ins.id)}
                      onChange={() => togglePresente(ins.id)}
                    />
                    <span>
                      <strong>{ins.folio}</strong> · {ins.participante_nombre} ({ins.asistencia_pct}
                      %)
                    </span>
                  </label>
                ))}
              </div>
              <button className="btn" type="button" onClick={() => void guardarLista()}>
                Guardar lista ({presentes.length} presentes)
              </button>
            </>
          )}
        </div>
      )}

      {puedeEditar && (
        <form onSubmit={(e) => void crearSesion(e)} style={{ marginBottom: '1.25rem' }}>
          <h4>Programar sesión</h4>
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
              gap: '0.5rem',
            }}
          >
            <Campo etiqueta="Título de la sesión">
              <input
                value={formSesion.titulo}
                onChange={(e) => setFormSesion({ ...formSesion, titulo: e.target.value })}
                required
              />
            </Campo>
            <Campo etiqueta="Fecha">
              <input
                type="date"
                value={formSesion.fecha}
                onChange={(e) => setFormSesion({ ...formSesion, fecha: e.target.value })}
                required
              />
            </Campo>
            <Campo etiqueta="Hora inicio">
              <input
                type="time"
                value={formSesion.hora_inicio}
                onChange={(e) => setFormSesion({ ...formSesion, hora_inicio: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Hora fin">
              <input
                type="time"
                value={formSesion.hora_fin}
                onChange={(e) => setFormSesion({ ...formSesion, hora_fin: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Salón o enlace (https://...)">
              <input
                value={formSesion.lugar_o_enlace}
                onChange={(e) => setFormSesion({ ...formSesion, lugar_o_enlace: e.target.value })}
                placeholder="Ej. Lab 3 o https://..."
              />
            </Campo>
            <Campo etiqueta="Orden">
              <input
                type="number"
                min={1}
                value={formSesion.orden}
                onChange={(e) => setFormSesion({ ...formSesion, orden: e.target.value })}
              />
            </Campo>
          </div>
          <button className="btn" type="submit">
            Agregar sesión
          </button>
        </form>
      )}

      <h3 style={{ marginTop: '1.5rem' }}>Avisos del curso</h3>
      {avisos.length === 0 ? (
        <p className="vacio">Sin avisos publicados para este curso.</p>
      ) : (
        <div className="foro-lista" style={{ marginBottom: '0.75rem' }}>
          {avisos.map((av) => (
            <article key={av.id} className="aviso-curso">
              <div className="encabezado-seccion">
                <div>
                  <strong>{av.titulo}</strong>{' '}
                  {av.fijado && <span className="etiqueta pagado">Fijado</span>}
                  <div className="ayuda">
                    {av.creado_por_nombre} · {fechaLegible(av.creado)}
                  </div>
                </div>
                {puedeEditar && (
                  <div style={{ display: 'flex', gap: '0.4rem' }}>
                    <button
                      className="btn secundario"
                      type="button"
                      onClick={() => void toggleFijarAviso(av)}
                    >
                      {av.fijado ? 'Desfijar' : 'Fijar'}
                    </button>
                    <button
                      className="btn secundario"
                      type="button"
                      onClick={() => void borrarAviso(av.id)}
                    >
                      Borrar
                    </button>
                  </div>
                )}
              </div>
              <MarkdownSeguro texto={av.mensaje} />
            </article>
          ))}
        </div>
      )}

      {puedeEditar && (
        <form onSubmit={(e) => void publicarAviso(e)} style={{ marginBottom: '1.25rem' }}>
          <h4>Publicar aviso</h4>
          <Campo etiqueta="Título del aviso">
            <input
              value={formAviso.titulo}
              onChange={(e) => setFormAviso({ ...formAviso, titulo: e.target.value })}
              required
            />
          </Campo>
          <Campo etiqueta="Mensaje (soporta Markdown básico)">
            <textarea
              rows={2}
              value={formAviso.mensaje}
              onChange={(e) => setFormAviso({ ...formAviso, mensaje: e.target.value })}
              required
            />
          </Campo>
          <div style={{ display: 'flex', gap: '1rem', alignItems: 'center', flexWrap: 'wrap' }}>
            <label>
              <input
                type="checkbox"
                checked={formAviso.fijado}
                onChange={(e) => setFormAviso({ ...formAviso, fijado: e.target.checked })}
              />{' '}
              Fijar arriba
            </label>
            <button className="btn" type="submit">
              Publicar aviso
            </button>
          </div>
        </form>
      )}

      <h3 style={{ marginTop: '1.5rem' }}>Dudas y comentarios</h3>
      {mensajes.length === 0 ? (
        <p className="vacio">Aún no hay dudas ni comentarios en este curso.</p>
      ) : (
        <div className="foro-lista" style={{ marginBottom: '0.75rem' }}>
          {mensajes.map((m) => (
            <article key={m.id} className={m.es_instructor ? 'foro-item instructor' : 'foro-item'}>
              <div className="encabezado-seccion">
                <div>
                  <strong>{m.autor_nombre}</strong>{' '}
                  {m.es_instructor && <span className="etiqueta pagado">Instructor</span>}{' '}
                  {m.leccion_titulo && (
                    <span className="etiqueta">Lección: {m.leccion_titulo}</span>
                  )}
                  <div className="ayuda">{fechaLegible(m.creado)}</div>
                </div>
                {puedeEditar && (
                  <button
                    className="btn secundario"
                    type="button"
                    onClick={() => void borrarMensaje(m.id)}
                  >
                    Borrar
                  </button>
                )}
              </div>
              <p style={{ margin: '0.35rem 0 0' }}>{m.texto}</p>
            </article>
          ))}
        </div>
      )}

      {puedeEditar && (
        <form onSubmit={(e) => void responderForo(e)}>
          <h4>Responder como instructor</h4>
          {leccionesCurso.length > 0 && (
            <Campo etiqueta="Asociar a lección (opcional)">
              <select
                value={respuestaLeccion}
                onChange={(e) => setRespuestaLeccion(e.target.value)}
              >
                <option value="">Foro general del curso</option>
                {leccionesCurso.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.titulo}
                  </option>
                ))}
              </select>
            </Campo>
          )}
          <Campo etiqueta="Respuesta">
            <textarea
              rows={2}
              value={respuestaTexto}
              onChange={(e) => setRespuestaTexto(e.target.value)}
              maxLength={1500}
              required
            />
          </Campo>
          <button className="btn" type="submit">
            Publicar respuesta
          </button>
        </form>
      )}
    </div>
  )
}

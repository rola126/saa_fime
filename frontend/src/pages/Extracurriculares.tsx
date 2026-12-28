import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ApiError, api } from '../api/client'
import { primerMensaje } from '../api/errores'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import type {
  ActividadAE,
  ActividadAEDetalle,
  AreaAE,
  AsistenciaRegistroAE,
  Carrera,
  EstadoActividadAE,
  ModalidadAE,
  Pagina,
  ResumenAE,
} from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Campo } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import Paginacion from '../components/Paginacion'
import { coordinaAE } from '../modulos'
import { comoCampo, soloDia } from '../utils/fecha'

const ETIQUETA_ESTADO: Record<EstadoActividadAE, string> = {
  pendiente: 'Pendiente',
  aprobada: 'Aprobada',
  rechazada: 'Rechazada',
  cancelada: 'Cancelada',
}

const CLASE_ESTADO: Record<EstadoActividadAE, string> = {
  aprobada: 'etiqueta pagado',
  pendiente: 'etiqueta pendiente',
  rechazada: 'etiqueta cancelado',
  cancelada: 'etiqueta cancelado',
}

const ETIQUETA_MODALIDAD: Record<ModalidadAE, string> = {
  presencial: 'Presencial',
  virtual: 'Virtual',
  hibrida: 'Híbrida',
}

const FILTROS_ESTADO: [string, string][] = [
  ['', 'Todas'],
  ['pendiente', 'Pendientes'],
  ['aprobada', 'Aprobadas'],
  ['rechazada', 'Rechazadas'],
  ['cancelada', 'Canceladas'],
]

interface PersonaOpcion {
  id: number
  username: string
  nombre: string
}

const hoy = comoCampo()

export default function Extracurriculares() {
  const { perfil } = useAuth()
  const esCoord = Boolean(perfil && coordinaAE(perfil))
  const [params, setParams] = useSearchParams()
  const [pagina, setPagina] = useState(1)
  const [lista, setLista] = useState<Pagina<ActividadAE> | null>(null)
  const [areas, setAreas] = useState<AreaAE[]>([])
  const [carreras, setCarreras] = useState<Carrera[]>([])
  const [personas, setPersonas] = useState<PersonaOpcion[]>([])
  const [resumen, setResumen] = useState<ResumenAE | null>(null)
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')

  const [filtroPeriodo, setFiltroPeriodo] = useState('')
  const [filtroArea, setFiltroArea] = useState('')
  const [filtroEstado, setFiltroEstado] = useState('')
  const [filtroModalidad, setFiltroModalidad] = useState('')
  const [filtroQ, setFiltroQ] = useState('')

  const [abiertaId, setAbiertaId] = useState<number | null>(() => {
    const id = params.get('actividad')
    return id && /^\d+$/.test(id) ? Number(id) : null
  })
  const [detalle, setDetalle] = useState<ActividadAEDetalle | null>(null)
  const [creando, setCreando] = useState(false)
  const [verAreas, setVerAreas] = useState(false)

  const [nueva, setNueva] = useState({
    area: '',
    nombre: '',
    descripcion: '',
    periodo: '',
    horas_valor: '10',
    modalidad: 'presencial' as ModalidadAE,
    ubicacion: '',
    link_virtual: '',
    fecha_inicio: hoy,
    fecha_fin: hoy,
    fecha_limite_inscripcion: '',
    cupo_maximo: '',
    requisitos: '',
    costo: '0',
    carreras: [] as number[],
    encargados: [] as number[],
  })

  const [motivoRechazo, setMotivoRechazo] = useState('')
  const [matriculaInsc, setMatriculaInsc] = useState('')
  const [avisoInscripcion, setAvisoInscripcion] = useState('')
  const [nuevaSesion, setNuevaSesion] = useState({
    titulo: '',
    fecha: hoy,
    hora_inicio: '',
    hora_fin: '',
    horas_valor: '2',
    ubicacion: '',
  })
  const [sesionId, setSesionId] = useState<number | null>(null)
  const [paseLista, setPaseLista] = useState<AsistenciaRegistroAE[]>([])
  const [topesEdit, setTopesEdit] = useState<Record<number, number>>({})

  const cargarBase = useCallback(async () => {
    try {
      const [resAreas, resResumen, resCarreras, resPersonas] = await Promise.all([
        api.get<AreaAE[]>('/extracurriculares/areas/'),
        api.get<ResumenAE>('/extracurriculares/resumen/'),
        api.get<Carrera[]>('/carreras/'),
        api.get<PersonaOpcion[]>('/extracurriculares/personas/'),
      ])
      setAreas(resAreas)
      setResumen(resResumen)
      setCarreras(resCarreras)
      setPersonas(resPersonas)
      setNueva((prev) => ({
        ...prev,
        area: prev.area || (resAreas[0] ? String(resAreas[0].id) : ''),
        periodo: prev.periodo || resResumen.periodo,
      }))
    } catch (e) {
      setError(primerMensaje(e))
    }
  }, [])

  const cargarLista = useCallback(async () => {
    const qs = new URLSearchParams({ page: String(pagina) })
    if (filtroPeriodo.trim()) qs.set('periodo', filtroPeriodo.trim())
    if (filtroArea) qs.set('area', filtroArea)
    if (filtroEstado) qs.set('estado', filtroEstado)
    if (filtroModalidad) qs.set('modalidad', filtroModalidad)
    if (filtroQ.trim()) qs.set('q', filtroQ.trim())
    try {
      setLista(await api.get<Pagina<ActividadAE>>(`/extracurriculares/actividades/?${qs}`))
    } catch (e) {
      setError(primerMensaje(e))
    }
  }, [pagina, filtroPeriodo, filtroArea, filtroEstado, filtroModalidad, filtroQ])

  const cargarDetalle = useCallback(async (id: number) => {
    try {
      const data = await api.get<ActividadAEDetalle>(`/extracurriculares/actividades/${id}/`)
      setDetalle(data)
      if (data.sesiones.length > 0) {
        setSesionId((prev) =>
          prev && data.sesiones.some((s) => s.id === prev) ? prev : data.sesiones[0].id,
        )
      } else {
        setSesionId(null)
        setPaseLista([])
      }
    } catch (e) {
      setError(primerMensaje(e))
    }
  }, [])

  const cargarAsistencia = useCallback(async (actId: number, sid: number) => {
    try {
      const data = await api.get<{ registros: AsistenciaRegistroAE[] }>(
        `/extracurriculares/actividades/${actId}/asistencia/?sesion=${sid}`,
      )
      setPaseLista(data.registros)
    } catch (e) {
      setError(primerMensaje(e))
    }
  }, [])

  useEffect(() => {
    void cargarBase()
  }, [cargarBase])

  useEffect(() => {
    void cargarLista()
  }, [cargarLista])

  useEffect(() => {
    if (abiertaId !== null) void cargarDetalle(abiertaId)
    else setDetalle(null)
  }, [abiertaId, cargarDetalle])

  useEffect(() => {
    if (detalle && sesionId !== null) void cargarAsistencia(detalle.id, sesionId)
  }, [detalle, sesionId, cargarAsistencia])

  function abrirActividad(id: number) {
    setAbiertaId(id)
    setAvisoInscripcion('')
    setMotivoRechazo('')
    const next = new URLSearchParams(params)
    next.set('actividad', String(id))
    setParams(next, { replace: true })
  }

  function cerrarActividad() {
    setAbiertaId(null)
    setDetalle(null)
    const next = new URLSearchParams(params)
    next.delete('actividad')
    setParams(next, { replace: true })
  }

  async function proponer(e: FormEvent) {
    e.preventDefault()
    setError('')
    setAviso('')
    try {
      const creada = await api.post<ActividadAE>('/extracurriculares/actividades/', {
        area: Number(nueva.area),
        nombre: nueva.nombre.trim(),
        descripcion: nueva.descripcion.trim(),
        periodo: nueva.periodo.trim(),
        horas_valor: nueva.horas_valor,
        modalidad: nueva.modalidad,
        ubicacion: nueva.ubicacion.trim(),
        link_virtual: nueva.link_virtual.trim(),
        fecha_inicio: nueva.fecha_inicio,
        fecha_fin: nueva.fecha_fin,
        fecha_limite_inscripcion: nueva.fecha_limite_inscripcion || null,
        cupo_maximo: nueva.cupo_maximo ? Number(nueva.cupo_maximo) : null,
        requisitos: nueva.requisitos.trim(),
        costo: nueva.costo || '0',
        carreras: nueva.carreras,
        encargados: nueva.encargados,
      })
      setCreando(false)
      setAviso(`Actividad «${creada.nombre}» propuesta. Quedó pendiente de aprobación.`)
      setNueva((prev) => ({
        ...prev,
        nombre: '',
        descripcion: '',
        ubicacion: '',
        link_virtual: '',
        requisitos: '',
        cupo_maximo: '',
        carreras: [],
        encargados: [],
      }))
      await Promise.all([cargarLista(), cargarBase()])
      abrirActividad(creada.id)
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function accionEstado(accion: 'aprobar' | 'rechazar' | 'cancelar') {
    if (!detalle) return
    setError('')
    setAviso('')
    try {
      const body = accion === 'rechazar' ? { motivo: motivoRechazo.trim() } : {}
      await api.post(`/extracurriculares/actividades/${detalle.id}/${accion}/`, body)
      setMotivoRechazo('')
      setAviso(`Actividad actualizada (${accion}).`)
      await Promise.all([cargarDetalle(detalle.id), cargarLista(), cargarBase()])
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function subirPrograma(archivo: File) {
    if (!detalle) return
    setError('')
    const forma = new FormData()
    forma.append('archivo', archivo)
    try {
      await api.postForm(`/extracurriculares/actividades/${detalle.id}/programa/`, forma)
      setAviso('Programa PDF guardado.')
      await cargarDetalle(detalle.id)
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function verPrograma() {
    if (!detalle) return
    try {
      await abrirArchivo(`/extracurriculares/actividades/${detalle.id}/programa/`)
    } catch (err) {
      setError(mensajeDePdf(err))
    }
  }

  async function quitarPrograma() {
    if (!detalle) return
    setError('')
    try {
      await api.delete(`/extracurriculares/actividades/${detalle.id}/programa/`)
      setAviso('Programa PDF eliminado.')
      await cargarDetalle(detalle.id)
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function agregarSesion(e: FormEvent) {
    e.preventDefault()
    if (!detalle) return
    setError('')
    try {
      const ses = await api.post<{ id: number }>(
        `/extracurriculares/actividades/${detalle.id}/sesiones/`,
        {
          titulo: nuevaSesion.titulo.trim(),
          fecha: nuevaSesion.fecha,
          hora_inicio: nuevaSesion.hora_inicio || null,
          hora_fin: nuevaSesion.hora_fin || null,
          horas_valor: nuevaSesion.horas_valor,
          ubicacion: nuevaSesion.ubicacion.trim(),
          orden: detalle.sesiones.length + 1,
        },
      )
      setNuevaSesion((prev) => ({ ...prev, titulo: '', ubicacion: '' }))
      setSesionId(ses.id)
      await cargarDetalle(detalle.id)
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function borrarSesion(sid: number) {
    if (!detalle) return
    setError('')
    try {
      await api.delete(`/extracurriculares/actividades/${detalle.id}/sesiones/${sid}/`)
      await cargarDetalle(detalle.id)
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function inscribirAlumno(e: FormEvent) {
    e.preventDefault()
    if (!detalle) return
    setError('')
    setAvisoInscripcion('')
    try {
      const res = await api.post<{ aviso_ae: string }>(
        `/extracurriculares/actividades/${detalle.id}/inscribir/`,
        { matricula: matriculaInsc.trim() },
      )
      setMatriculaInsc('')
      setAvisoInscripcion(res.aviso_ae || 'Alumno inscrito correctamente.')
      await Promise.all([cargarDetalle(detalle.id), cargarLista(), cargarBase()])
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function cancelarInscripcion(inscId: number) {
    if (!detalle) return
    setError('')
    try {
      await api.post(`/extracurriculares/actividades/${detalle.id}/cancelar-inscripcion/`, {
        inscripcion: inscId,
      })
      await Promise.all([cargarDetalle(detalle.id), cargarLista(), cargarBase()])
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function guardarAsistencia() {
    if (!detalle || sesionId === null) return
    setError('')
    setAviso('')
    try {
      await api.post(`/extracurriculares/actividades/${detalle.id}/asistencia/`, {
        sesion: sesionId,
        registros: paseLista.map((r) => ({
          inscripcion: r.inscripcion,
          asistio: r.asistio,
          horas_acreditadas: r.asistio ? r.horas_acreditadas : 0,
          observacion: r.observacion,
        })),
      })
      setAviso('Asistencia guardada correctamente.')
      await Promise.all([cargarDetalle(detalle.id), cargarBase()])
    } catch (err) {
      if (err instanceof ApiError) setError(primerMensaje(err))
    }
  }

  async function guardarArea(area: AreaAE) {
    setError('')
    try {
      const tope = topesEdit[area.id] ?? area.tope_horas
      await api.patch(`/extracurriculares/areas/${area.id}/`, {
        tope_horas: tope,
        activa: area.activa,
      })
      setAviso(`Área «${area.nombre}» actualizada.`)
      await cargarBase()
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  const toggleLista = (listaIds: number[], id: number) =>
    listaIds.includes(id) ? listaIds.filter((x) => x !== id) : [...listaIds, id]

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Actividades extracurriculares</h1>
        <div className="acciones">
          {esCoord && (
            <button className="btn secundario" type="button" onClick={() => setVerAreas(true)}>
              Áreas y topes
            </button>
          )}
          <button className="btn" type="button" onClick={() => setCreando(true)}>
            Proponer actividad
          </button>
        </div>
      </div>

      <p className="ayuda">
        Las horas válidas se acumulan entre las 6 áreas (tope de 40 h por área). Cada 40 h válidas
        acreditan el siguiente nivel (AE1 a AE6). Si un alumno cubre un área, puede inscribirse,
        pero el excedente no se contabiliza.
      </p>

      {resumen && (
        <div className="cifras">
          <div className={resumen.actividades_pendientes > 0 ? 'cifra alerta' : 'cifra'}>
            <strong>{resumen.actividades_pendientes}</strong>
            <span>pendientes de aprobar</span>
          </div>
          <div className="cifra">
            <strong>{resumen.actividades_aprobadas}</strong>
            <span>actividades aprobadas</span>
          </div>
          <div className="cifra">
            <strong>{resumen.inscripciones_activas}</strong>
            <span>inscripciones activas</span>
          </div>
          <div className="cifra">
            <strong>{resumen.candidatos_liberacion}</strong>
            <span>listos para liberar</span>
          </div>
        </div>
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

      <div className="herramientas">
        <input
          type="search"
          placeholder="Buscar actividad o área"
          aria-label="Buscar actividad"
          value={filtroQ}
          onChange={(e) => {
            setFiltroQ(e.target.value)
            setPagina(1)
          }}
        />
        <input
          placeholder="Periodo (ej. 2027-1)"
          aria-label="Filtrar por periodo"
          value={filtroPeriodo}
          onChange={(e) => {
            setFiltroPeriodo(e.target.value)
            setPagina(1)
          }}
        />
        <select
          aria-label="Filtrar por área"
          value={filtroArea}
          onChange={(e) => {
            setFiltroArea(e.target.value)
            setPagina(1)
          }}
        >
          <option value="">Todas las áreas</option>
          {areas.map((a) => (
            <option key={a.id} value={a.id}>
              {a.nombre}
            </option>
          ))}
        </select>
        <select
          aria-label="Filtrar por modalidad"
          value={filtroModalidad}
          onChange={(e) => {
            setFiltroModalidad(e.target.value)
            setPagina(1)
          }}
        >
          <option value="">Todas las modalidades</option>
          <option value="presencial">Presencial</option>
          <option value="virtual">Virtual</option>
          <option value="hibrida">Híbrida</option>
        </select>
        <div className="chips" role="group" aria-label="Filtrar por estado">
          {FILTROS_ESTADO.map(([clave, texto]) => (
            <button
              key={clave || 'todas'}
              type="button"
              className={filtroEstado === clave ? 'chip activo' : 'chip'}
              aria-pressed={filtroEstado === clave}
              onClick={() => {
                setFiltroEstado(clave)
                setPagina(1)
              }}
            >
              {texto}
            </button>
          ))}
        </div>
      </div>

      {!lista ? (
        <p role="status">Cargando actividades…</p>
      ) : lista.results.length === 0 ? (
        <p className="vacio">No hay actividades con esos filtros.</p>
      ) : (
        <>
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Actividad</th>
                <th>Área</th>
                <th>Periodo</th>
                <th>Horas</th>
                <th>Fechas</th>
                <th>Inscritos</th>
                <th>Estado</th>
              </tr>
            </thead>
            <tbody>
              {lista.results.map((act) => (
                <tr key={act.id}>
                  <td data-label="Actividad">
                    <button
                      type="button"
                      className="como-enlace"
                      onClick={() => abrirActividad(act.id)}
                    >
                      {act.nombre}
                    </button>
                  </td>
                  <td data-label="Área">{act.area_nombre}</td>
                  <td data-label="Periodo">{act.periodo}</td>
                  <td data-label="Horas">{Number(act.horas_valor)} h</td>
                  <td data-label="Fechas">
                    {soloDia(act.fecha_inicio)} – {soloDia(act.fecha_fin)}
                  </td>
                  <td data-label="Inscritos">
                    {act.inscritos_activos}
                    {act.cupo_maximo ? ` / ${act.cupo_maximo}` : ''}
                  </td>
                  <td data-label="Estado">
                    <span className={CLASE_ESTADO[act.estado]}>{ETIQUETA_ESTADO[act.estado]}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Paginacion pagina={pagina} total={lista.count} onCambio={setPagina} />
        </>
      )}

      {esCoord && verAreas && (
        <Panel titulo="Áreas oficiales y topes de horas" ancho onCerrar={() => setVerAreas(false)}>
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Área</th>
                <th>Tope (h)</th>
                <th>Activa</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {areas.map((a) => (
                <tr key={a.id}>
                  <td data-label="Área">{a.nombre}</td>
                  <td data-label="Tope (h)">
                    <input
                      type="number"
                      min={1}
                      max={240}
                      value={topesEdit[a.id] ?? a.tope_horas}
                      onChange={(e) =>
                        setTopesEdit({ ...topesEdit, [a.id]: Number(e.target.value) })
                      }
                      aria-label={`Tope de ${a.nombre}`}
                    />
                  </td>
                  <td data-label="Activa">
                    <input
                      type="checkbox"
                      checked={a.activa}
                      onChange={(e) =>
                        setAreas((prev) =>
                          prev.map((x) => (x.id === a.id ? { ...x, activa: e.target.checked } : x)),
                        )
                      }
                      aria-label={`Activar ${a.nombre}`}
                    />
                  </td>
                  <td data-label="Acción">
                    <button
                      type="button"
                      className="btn secundario pequeno"
                      onClick={() => void guardarArea(a)}
                    >
                      Guardar
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>
      )}

      {creando && (
        <Panel titulo="Proponer nueva actividad" ancho onCerrar={() => setCreando(false)}>
          <form onSubmit={proponer} className="edicion-campos">
            <Campo etiqueta="Área">
              <select
                value={nueva.area}
                onChange={(e) => setNueva({ ...nueva, area: e.target.value })}
                required
              >
                {areas.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.nombre} ({a.tope_horas} h)
                  </option>
                ))}
              </select>
            </Campo>
            <Campo etiqueta="Periodo (semestre)">
              <input
                value={nueva.periodo}
                onChange={(e) => setNueva({ ...nueva, periodo: e.target.value })}
                placeholder="2027-1"
                required
              />
            </Campo>
            <Campo etiqueta="Nombre de la actividad">
              <input
                value={nueva.nombre}
                onChange={(e) => setNueva({ ...nueva, nombre: e.target.value })}
                required
              />
            </Campo>
            <Campo etiqueta="Descripción">
              <textarea
                value={nueva.descripcion}
                onChange={(e) => setNueva({ ...nueva, descripcion: e.target.value })}
                rows={2}
              />
            </Campo>
            <Campo etiqueta="Valor en horas (1 a 40)">
              <input
                type="number"
                step="0.5"
                min={1}
                max={40}
                value={nueva.horas_valor}
                onChange={(e) => setNueva({ ...nueva, horas_valor: e.target.value })}
                required
              />
            </Campo>
            <Campo etiqueta="Modalidad">
              <select
                value={nueva.modalidad}
                onChange={(e) => setNueva({ ...nueva, modalidad: e.target.value as ModalidadAE })}
              >
                <option value="presencial">Presencial</option>
                <option value="virtual">Virtual</option>
                <option value="hibrida">Híbrida</option>
              </select>
            </Campo>
            <Campo etiqueta="Cupo máximo (vacío = sin límite)">
              <input
                type="number"
                min={1}
                value={nueva.cupo_maximo}
                onChange={(e) => setNueva({ ...nueva, cupo_maximo: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Costo ($)">
              <input
                type="number"
                step="0.01"
                min={0}
                value={nueva.costo}
                onChange={(e) => setNueva({ ...nueva, costo: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Fecha inicio">
              <input
                type="date"
                value={nueva.fecha_inicio}
                onChange={(e) => setNueva({ ...nueva, fecha_inicio: e.target.value })}
                required
              />
            </Campo>
            <Campo etiqueta="Fecha fin">
              <input
                type="date"
                value={nueva.fecha_fin}
                onChange={(e) => setNueva({ ...nueva, fecha_fin: e.target.value })}
                required
              />
            </Campo>
            <Campo etiqueta="Límite de inscripción">
              <input
                type="date"
                value={nueva.fecha_limite_inscripcion}
                onChange={(e) => setNueva({ ...nueva, fecha_limite_inscripcion: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Ubicación">
              <input
                value={nueva.ubicacion}
                onChange={(e) => setNueva({ ...nueva, ubicacion: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Enlace virtual (https://)">
              <input
                value={nueva.link_virtual}
                onChange={(e) => setNueva({ ...nueva, link_virtual: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Requisitos">
              <textarea
                value={nueva.requisitos}
                onChange={(e) => setNueva({ ...nueva, requisitos: e.target.value })}
                rows={2}
              />
            </Campo>
            {carreras.length > 0 && (
              <fieldset>
                <legend>Carreras permitidas (si no marcas ninguna, todas)</legend>
                <div className="chips">
                  {carreras.map((c) => (
                    <label key={c.id} className="casilla-linea">
                      <input
                        type="checkbox"
                        checked={nueva.carreras.includes(c.id)}
                        onChange={() =>
                          setNueva({
                            ...nueva,
                            carreras: toggleLista(nueva.carreras, c.id),
                          })
                        }
                      />
                      {c.siglas || c.nombre}
                    </label>
                  ))}
                </div>
              </fieldset>
            )}
            {personas.length > 0 && (
              <fieldset>
                <legend>Encargados</legend>
                <div className="chips">
                  {personas.map((p) => (
                    <label key={p.id} className="casilla-linea">
                      <input
                        type="checkbox"
                        checked={nueva.encargados.includes(p.id)}
                        onChange={() =>
                          setNueva({
                            ...nueva,
                            encargados: toggleLista(nueva.encargados, p.id),
                          })
                        }
                      />
                      {p.nombre}
                    </label>
                  ))}
                </div>
              </fieldset>
            )}
            <div className="acciones">
              <button type="submit" className="btn">
                Guardar propuesta
              </button>
              <button type="button" className="btn secundario" onClick={() => setCreando(false)}>
                Cancelar
              </button>
            </div>
          </form>
        </Panel>
      )}

      {detalle && (
        <Panel titulo={detalle.nombre} ancho onCerrar={cerrarActividad}>
          <p>
            <strong>{detalle.area_nombre}</strong> · {detalle.periodo} ·{' '}
            {Number(detalle.horas_valor)} h · {ETIQUETA_MODALIDAD[detalle.modalidad]} ·{' '}
            <span className={CLASE_ESTADO[detalle.estado]}>{ETIQUETA_ESTADO[detalle.estado]}</span>
          </p>
          {detalle.descripcion && <p>{detalle.descripcion}</p>}
          {detalle.motivo_rechazo && (
            <p className="aviso alerta">Motivo de rechazo: {detalle.motivo_rechazo}</p>
          )}
          <p className="ayuda">
            Fechas: {soloDia(detalle.fecha_inicio)} al {soloDia(detalle.fecha_fin)}
            {detalle.ubicacion ? ` · Lugar: ${detalle.ubicacion}` : ''}
            {detalle.requisitos ? ` · Requisitos: ${detalle.requisitos}` : ''}
          </p>

          {esCoord && (
            <div className="bloque">
              <h3>Aprobación</h3>
              <div className="acciones">
                {(detalle.estado === 'pendiente' || detalle.estado === 'rechazada') && (
                  <button
                    type="button"
                    className="btn"
                    onClick={() => void accionEstado('aprobar')}
                  >
                    Aprobar actividad
                  </button>
                )}
                {detalle.estado !== 'cancelada' && (
                  <>
                    <input
                      placeholder="Motivo si se rechaza"
                      aria-label="Motivo de rechazo"
                      value={motivoRechazo}
                      onChange={(e) => setMotivoRechazo(e.target.value)}
                    />
                    <button
                      type="button"
                      className="btn secundario"
                      onClick={() => void accionEstado('rechazar')}
                    >
                      Rechazar
                    </button>
                    <button
                      type="button"
                      className="btn peligro"
                      onClick={() => void accionEstado('cancelar')}
                    >
                      Cancelar actividad
                    </button>
                  </>
                )}
              </div>
            </div>
          )}

          <section className="bloque">
            <h3>Programa en PDF</h3>
            <div className="acciones">
              {detalle.con_programa ? (
                <>
                  <button
                    type="button"
                    className="btn secundario"
                    onClick={() => void verPrograma()}
                  >
                    Ver programa ({detalle.programa_nombre || 'PDF'})
                  </button>
                  {detalle.puede_operar && (
                    <button
                      type="button"
                      className="btn secundario"
                      onClick={() => void quitarPrograma()}
                    >
                      Quitar PDF
                    </button>
                  )}
                </>
              ) : (
                <span className="ayuda">Sin programa cargado.</span>
              )}
              {detalle.puede_operar && (
                <label className="btn secundario">
                  Subir PDF
                  <input
                    type="file"
                    accept="application/pdf"
                    hidden
                    onChange={(e) => {
                      const f = e.target.files?.[0]
                      if (f) void subirPrograma(f)
                    }}
                  />
                </label>
              )}
            </div>
          </section>

          <section className="bloque">
            <h3>Sesiones ({detalle.sesiones.length})</h3>
            {detalle.sesiones.length > 0 && (
              <ul className="derivaciones">
                {detalle.sesiones.map((s) => (
                  <li key={s.id}>
                    <strong>{s.titulo}</strong>
                    <span>
                      {soloDia(s.fecha)} · {Number(s.horas_valor)} h
                    </span>
                    {detalle.puede_operar && (
                      <span className="entero">
                        <button
                          type="button"
                          className="btn secundario pequeno"
                          onClick={() => void borrarSesion(s.id)}
                        >
                          Quitar
                        </button>
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            )}
            {detalle.puede_operar && (
              <form onSubmit={agregarSesion} className="edicion-campos">
                <Campo etiqueta="Título de la sesión">
                  <input
                    placeholder="Sesión 1"
                    value={nuevaSesion.titulo}
                    onChange={(e) => setNuevaSesion({ ...nuevaSesion, titulo: e.target.value })}
                    required
                  />
                </Campo>
                <Campo etiqueta="Fecha">
                  <input
                    type="date"
                    value={nuevaSesion.fecha}
                    onChange={(e) => setNuevaSesion({ ...nuevaSesion, fecha: e.target.value })}
                    required
                  />
                </Campo>
                <Campo etiqueta="Horas de la sesión">
                  <input
                    type="number"
                    step="0.5"
                    min={0.5}
                    max={40}
                    value={nuevaSesion.horas_valor}
                    onChange={(e) =>
                      setNuevaSesion({ ...nuevaSesion, horas_valor: e.target.value })
                    }
                    required
                    aria-label="Horas de la sesión"
                  />
                </Campo>
                <div className="acciones">
                  <button type="submit" className="btn secundario">
                    Agregar sesión
                  </button>
                </div>
              </form>
            )}
          </section>

          <section className="bloque">
            <h3>Inscritos ({detalle.inscripciones.length})</h3>
            {avisoInscripcion && (
              <p className="aviso alerta" role="status">
                {avisoInscripcion}
              </p>
            )}
            {detalle.puede_operar && detalle.estado === 'aprobada' && (
              <form onSubmit={inscribirAlumno} className="herramientas">
                <input
                  placeholder="Matrícula del alumno"
                  aria-label="Matrícula del alumno"
                  value={matriculaInsc}
                  onChange={(e) => setMatriculaInsc(e.target.value)}
                  required
                />
                <button type="submit" className="btn">
                  Inscribir alumno
                </button>
              </form>
            )}
            {detalle.inscripciones.length === 0 ? (
              <p className="vacio">Sin alumnos inscritos todavía.</p>
            ) : (
              <table className="tabla-responsiva">
                <thead>
                  <tr>
                    <th>Matrícula</th>
                    <th>Alumno</th>
                    <th>Carrera</th>
                    <th>Horas</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {detalle.inscripciones.map((i) => (
                    <tr key={i.id}>
                      <td data-label="Matrícula">{i.matricula}</td>
                      <td data-label="Alumno">{i.alumno_nombre}</td>
                      <td data-label="Carrera">{i.carrera}</td>
                      <td data-label="Horas">{i.horas_acreditadas} h</td>
                      <td data-label="Acción">
                        {detalle.puede_operar && (
                          <button
                            type="button"
                            className="btn secundario pequeno"
                            onClick={() => void cancelarInscripcion(i.id)}
                          >
                            Quitar
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>

          {detalle.sesiones.length > 0 && (
            <section className="bloque">
              <h3>Pase de lista</h3>
              <div className="herramientas">
                <select
                  aria-label="Sesión para asistencia"
                  value={sesionId ?? ''}
                  onChange={(e) => setSesionId(Number(e.target.value))}
                >
                  {detalle.sesiones.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.titulo} ({soloDia(s.fecha)}, {Number(s.horas_valor)} h)
                    </option>
                  ))}
                </select>
                {detalle.puede_operar && paseLista.length > 0 && (
                  <button type="button" className="btn" onClick={() => void guardarAsistencia()}>
                    Guardar asistencia
                  </button>
                )}
              </div>
              {paseLista.length === 0 ? (
                <p className="vacio">Inscribe alumnos para pasar lista.</p>
              ) : (
                <table className="tabla-responsiva">
                  <thead>
                    <tr>
                      <th>Asistió</th>
                      <th>Alumno</th>
                      <th>Horas</th>
                      <th>Observación</th>
                    </tr>
                  </thead>
                  <tbody>
                    {paseLista.map((r, idx) => (
                      <tr key={r.inscripcion}>
                        <td data-label="Asistió">
                          <input
                            type="checkbox"
                            checked={r.asistio}
                            disabled={!detalle.puede_operar}
                            aria-label={`Asistencia de ${r.alumno_nombre}`}
                            onChange={(e) =>
                              setPaseLista((prev) =>
                                prev.map((x, i) =>
                                  i === idx ? { ...x, asistio: e.target.checked } : x,
                                ),
                              )
                            }
                          />
                        </td>
                        <td data-label="Alumno">
                          {r.alumno_nombre} ({r.matricula})
                        </td>
                        <td data-label="Horas">
                          <input
                            type="number"
                            step="0.5"
                            min={0}
                            disabled={!detalle.puede_operar || !r.asistio}
                            value={r.horas_acreditadas}
                            onChange={(e) =>
                              setPaseLista((prev) =>
                                prev.map((x, i) =>
                                  i === idx
                                    ? { ...x, horas_acreditadas: Number(e.target.value) }
                                    : x,
                                ),
                              )
                            }
                          />
                        </td>
                        <td data-label="Observación">
                          <input
                            disabled={!detalle.puede_operar}
                            value={r.observacion}
                            onChange={(e) =>
                              setPaseLista((prev) =>
                                prev.map((x, i) =>
                                  i === idx ? { ...x, observacion: e.target.value } : x,
                                ),
                              )
                            }
                          />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>
          )}
        </Panel>
      )}
    </>
  )
}

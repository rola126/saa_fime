import { useCallback, useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ApiError, api, urlApi } from '../api/client'
import type { AulaCursoDetalle, AulaYo, CursoPublico } from '../api/types'
import { Campo } from '../components/administracion/Formulario'
import Encabezado from '../components/Encabezado'
import MarkdownSeguro from '../components/MarkdownSeguro'

const esUrlSegura = (url: string) => {
  try {
    const parsed = new URL(url)
    return parsed.protocol === 'http:' || parsed.protocol === 'https:'
  } catch {
    return false
  }
}

const ETIQUETA_ESTADO: Record<string, string> = {
  pendiente_pago: 'Pendiente de pago',
  activa: 'En curso',
  completada: 'Completado',
  cancelada: 'Cancelada',
}

const CLASE_ESTADO: Record<string, string> = {
  pendiente_pago: 'etiqueta pendiente',
  activa: 'etiqueta',
  completada: 'etiqueta pagado',
  cancelada: 'etiqueta cancelado',
}

function etiquetaTarifa(curso: {
  es_gratuito: boolean
  precio: string | null
  precio_alumno?: string | null
  precio_externo?: string | null
}): string {
  const al = curso.precio_alumno ?? curso.precio
  const ex = curso.precio_externo ?? curso.precio
  if (curso.es_gratuito || (!al && !ex)) return 'Gratuito'
  if (al === ex) return `$${al}`
  return `Alumnos: ${al ? `$${al}` : 'Gratis'} · Externos: ${ex ? `$${ex}` : 'Gratis'}`
}

interface ResultadoIntento {
  aciertos: number
  total: number
  calificacion: number
  aprobado: boolean
}

type VistaAula =
  { tipo: 'leccion'; id: number } | { tipo: 'evaluacion'; id: number } | { tipo: 'proyecto' }

/** Catálogo público, acceso externo y aula LMS ligera enfocada lección por lección. */
export default function CursosPublico() {
  const { clave = '' } = useParams()
  const navegar = useNavigate()
  const [catalogo, setCatalogo] = useState<CursoPublico[]>([])
  const [cargandoCatalogo, setCargandoCatalogo] = useState(true)
  const [errorCatalogo, setErrorCatalogo] = useState('')
  const [filtroTipo, setFiltroTipo] = useState('')
  const [busqueda, setBusqueda] = useState('')

  const [aula, setAula] = useState<AulaYo | null>(null)
  const [modoAcceso, setModoAcceso] = useState<'entrar' | 'registro' | 'recuperar'>('entrar')
  const [formAcceso, setFormAcceso] = useState({
    nombre: '',
    correo: '',
    telefono: '',
    contrasena: '',
    codigo: '',
  })
  const [mensajeRecuperacion, setMensajeRecuperacion] = useState('')
  const [errorAcceso, setErrorAcceso] = useState('')
  const [enviandoAcceso, setEnviandoAcceso] = useState(false)

  const [mostrarCambioClave, setMostrarCambioClave] = useState(false)
  const [formClave, setFormClave] = useState({ actual: '', nueva: '' })
  const [enviandoClave, setEnviandoClave] = useState(false)

  const [cursoPub, setCursoPub] = useState<CursoPublico | null>(null)
  const [detalleAula, setDetalleAula] = useState<AulaCursoDetalle | null>(null)
  const [vistaActiva, setVistaActiva] = useState<VistaAula | null>(null)
  const [cargandoCurso, setCargandoCurso] = useState(false)
  const [aviso, setAviso] = useState('')
  const [errorAccion, setErrorAccion] = useState('')

  const [respuestas, setRespuestas] = useState<Record<number, Record<number, number>>>({})
  const [ultimoResultado, setUltimoResultado] = useState<Record<number, ResultadoIntento>>({})
  const [urlEntrega, setUrlEntrega] = useState('')
  const [notaEntrega, setNotaEntrega] = useState('')
  const [archivoEntrega, setArchivoEntrega] = useState<File | null>(null)
  const [enviandoEntrega, setEnviandoEntrega] = useState(false)

  const cargarYo = useCallback(async () => {
    try {
      const yo = await api.publico<AulaYo>('/cursos/aula/yo/')
      setAula(yo)
    } catch {
      setAula(null)
    }
  }, [])

  const cargarCatalogo = useCallback(async () => {
    setCargandoCatalogo(true)
    setErrorCatalogo('')
    try {
      const params = new URLSearchParams()
      if (filtroTipo) params.set('tipo', filtroTipo)
      if (busqueda.trim()) params.set('q', busqueda.trim())
      const qs = params.toString()
      const lista = await api.publico<CursoPublico[]>(
        `/cursos/publico/catalogo/${qs ? `?${qs}` : ''}`,
      )
      setCatalogo(lista)
    } catch (e) {
      setErrorCatalogo(
        e instanceof ApiError ? e.message : 'El catálogo de cursos no está disponible.',
      )
    } finally {
      setCargandoCatalogo(false)
    }
  }, [filtroTipo, busqueda])

  const cargarCurso = useCallback(async () => {
    if (!clave) {
      setCursoPub(null)
      setDetalleAula(null)
      return
    }
    setCargandoCurso(true)
    setErrorAccion('')
    try {
      const pub = await api.publico<CursoPublico>(
        `/cursos/publico/catalogo/${encodeURIComponent(clave)}/`,
      )
      setCursoPub(pub)
    } catch (e) {
      setCursoPub(null)
      setErrorAccion(e instanceof ApiError ? e.message : 'No se encontró este curso.')
    }
    try {
      const det = await api.publico<AulaCursoDetalle>(
        `/cursos/aula/cursos/${encodeURIComponent(clave)}/`,
      )
      setDetalleAula(det)
      if (det.entrega) {
        setUrlEntrega(det.entrega.url_entrega)
        setNotaEntrega(det.entrega.nota)
      }
    } catch {
      setDetalleAula(null)
    } finally {
      setCargandoCurso(false)
    }
  }, [clave])

  useEffect(() => {
    void cargarCatalogo().then(() => cargarYo())
  }, [cargarCatalogo, cargarYo])

  useEffect(() => {
    void cargarCurso()
  }, [cargarCurso])

  const listaLecciones = useMemo(() => {
    if (!detalleAula) return []
    return detalleAula.modulos.flatMap((mod) =>
      mod.lecciones.map((lec) => ({ ...lec, moduloTitulo: mod.titulo, moduloOrden: mod.orden })),
    )
  }, [detalleAula])

  const vistaEfectiva: VistaAula | null = useMemo(() => {
    if (!detalleAula || !detalleAula.inscripcion.pago_cubierto) return null
    if (vistaActiva) {
      if (vistaActiva.tipo === 'leccion' && listaLecciones.some((l) => l.id === vistaActiva.id)) {
        return vistaActiva
      }
      if (
        vistaActiva.tipo === 'evaluacion' &&
        detalleAula.evaluaciones.some((ev) => ev.id === vistaActiva.id)
      ) {
        return vistaActiva
      }
      if (vistaActiva.tipo === 'proyecto' && detalleAula.curso.requiere_proyecto) {
        return vistaActiva
      }
    }
    const primeraPendiente = listaLecciones.find((l) => !l.completada) ?? listaLecciones[0]
    if (primeraPendiente) return { tipo: 'leccion', id: primeraPendiente.id }
    if (detalleAula.evaluaciones[0]) {
      return { tipo: 'evaluacion', id: detalleAula.evaluaciones[0].id }
    }
    if (detalleAula.curso.requiere_proyecto) return { tipo: 'proyecto' }
    return null
  }, [detalleAula, vistaActiva, listaLecciones])

  const enviarAcceso = async (e: FormEvent) => {
    e.preventDefault()
    setErrorAcceso('')
    setMensajeRecuperacion('')
    setEnviandoAcceso(true)
    try {
      if (modoAcceso === 'recuperar') {
        await api.publico('/cursos/publico/restablecer/', {
          correo: formAcceso.correo,
          codigo: formAcceso.codigo,
          contrasena: formAcceso.contrasena,
        })
        setAviso('Tu contraseña se actualizó y ya entraste al aula.')
      } else {
        const ruta =
          modoAcceso === 'entrar' ? '/cursos/publico/entrar/' : '/cursos/publico/registro/'
        const cuerpo =
          modoAcceso === 'entrar'
            ? { correo: formAcceso.correo, contrasena: formAcceso.contrasena }
            : {
                nombre: formAcceso.nombre,
                correo: formAcceso.correo,
                telefono: formAcceso.telefono,
                contrasena: formAcceso.contrasena,
              }
        await api.publico(ruta, cuerpo)
      }
      setFormAcceso({ nombre: '', correo: '', telefono: '', contrasena: '', codigo: '' })
      setModoAcceso('entrar')
      await cargarYo()
      if (clave) await cargarCurso()
    } catch (err) {
      setErrorAcceso(
        err instanceof ApiError
          ? (Object.values(err.campos())[0] ?? err.message)
          : 'No se pudo completar la operación.',
      )
    } finally {
      setEnviandoAcceso(false)
    }
  }

  const pedirCodigo = async () => {
    setErrorAcceso('')
    setMensajeRecuperacion('')
    if (!formAcceso.correo.trim()) {
      setErrorAcceso('Escribe tu correo primero para solicitar el código.')
      return
    }
    try {
      const res = await api.publico<{ mensaje: string }>('/cursos/publico/recuperar-codigo/', {
        correo: formAcceso.correo.trim(),
      })
      setMensajeRecuperacion(res.mensaje)
    } catch (err) {
      setErrorAcceso(
        err instanceof ApiError
          ? (Object.values(err.campos())[0] ?? err.message)
          : 'No se pudo solicitar el código.',
      )
    }
  }

  const cambiarClave = async (e: FormEvent) => {
    e.preventDefault()
    setErrorAccion('')
    setAviso('')
    setEnviandoClave(true)
    try {
      await api.publico('/cursos/aula/cambiar-contrasena/', {
        contrasena_actual: formClave.actual,
        contrasena_nueva: formClave.nueva,
      })
      setFormClave({ actual: '', nueva: '' })
      setMostrarCambioClave(false)
      setAviso('Tu contraseña se actualizó y las demás sesiones se cerraron.')
    } catch (err) {
      setErrorAccion(
        err instanceof ApiError
          ? (Object.values(err.campos())[0] ?? err.message)
          : 'No se pudo cambiar la contraseña.',
      )
    } finally {
      setEnviandoClave(false)
    }
  }

  const salir = async () => {
    await api.publico('/cursos/aula/salir/', {}).catch(() => undefined)
    setAula(null)
    setDetalleAula(null)
    setMostrarCambioClave(false)
    setAviso('Cerraste tu sesión del aula.')
  }

  const inscribirse = async (cursoClave: string) => {
    setErrorAccion('')
    setAviso('')
    try {
      const res = await api.publico<{
        folio: string
        estado: string
        ficha_referencia: string | null
        ficha_codigo: string | null
      }>('/cursos/aula/inscribirse/', { curso_clave: cursoClave })
      setAviso(
        res.estado === 'pendiente_pago' && res.ficha_referencia
          ? `Inscripción ${res.folio} registrada. Cubre la ficha ${res.ficha_referencia} para desbloquear el aula.`
          : `Inscripción ${res.folio} activada. Ya puedes ingresar al contenido.`,
      )
      await cargarYo()
      await cargarCurso()
      if (!clave) navegar(`/cursos/${encodeURIComponent(cursoClave)}`)
    } catch (err) {
      setErrorAccion(
        err instanceof ApiError
          ? (Object.values(err.campos())[0] ?? err.message)
          : 'No se pudo completar la inscripción.',
      )
    }
  }

  const regenerarFicha = async (inscripcionId: number) => {
    setErrorAccion('')
    setAviso('')
    try {
      const res = await api.publico<{
        ficha_referencia: string | null
        estado: string
      }>(`/cursos/aula/inscripciones/${inscripcionId}/regenerar-ficha/`, {})
      setAviso(
        res.ficha_referencia
          ? `Se generó una nueva ficha: ${res.ficha_referencia}.`
          : 'Tu inscripción ya quedó activa.',
      )
      await cargarCurso()
      await cargarYo()
    } catch (err) {
      setErrorAccion(
        err instanceof ApiError
          ? (Object.values(err.campos())[0] ?? err.message)
          : 'No se pudo generar una nueva ficha.',
      )
    }
  }

  const toggleLeccion = async (leccionId: number, completada: boolean) => {
    setErrorAccion('')
    setAviso('')
    try {
      const res = await api.publico<{
        estado_inscripcion: string
      }>(`/cursos/aula/lecciones/${leccionId}/completar/`, { completada })
      if (res.estado_inscripcion === 'completada') {
        setAviso('¡Felicidades! Completaste todos los requisitos y tu constancia ya está lista.')
      }
      await cargarCurso()
      await cargarYo()
    } catch (err) {
      setErrorAccion(err instanceof ApiError ? err.message : 'No se pudo actualizar la lección.')
    }
  }

  const enviarExamen = async (evalId: number) => {
    setErrorAccion('')
    setAviso('')
    try {
      const elegidas = respuestas[evalId] ?? {}
      const res = await api.publico<{
        intento: ResultadoIntento
        estado_inscripcion: string
      }>(`/cursos/aula/evaluaciones/${evalId}/intentar/`, { respuestas: elegidas })
      setUltimoResultado((prev) => ({ ...prev, [evalId]: res.intento }))
      setAviso(
        res.intento.aprobado
          ? `Examen aprobado con ${res.intento.calificacion} / 100.`
          : `Obtuviste ${res.intento.calificacion} / 100. Puedes volver a intentarlo si te quedan oportunidades.`,
      )
      await cargarCurso()
      await cargarYo()
    } catch (err) {
      setErrorAccion(err instanceof ApiError ? err.message : 'No se pudo calificar el examen.')
    }
  }

  const enviarProyecto = async (e: FormEvent, cursoId: number) => {
    e.preventDefault()
    setErrorAccion('')
    setAviso('')
    setEnviandoEntrega(true)
    try {
      const fd = new FormData()
      fd.append('url_entrega', urlEntrega)
      fd.append('nota', notaEntrega)
      if (archivoEntrega) fd.append('archivo', archivoEntrega)
      await api.publicoForm(`/cursos/aula/cursos/${cursoId}/entrega/`, fd)
      setArchivoEntrega(null)
      setAviso('Tu proyecto se envió y quedó en revisión.')
      await cargarCurso()
    } catch (err) {
      setErrorAccion(
        err instanceof ApiError
          ? (Object.values(err.campos())[0] ?? err.message)
          : 'No se pudo subir la entrega.',
      )
    } finally {
      setEnviandoEntrega(false)
    }
  }

  const inscripcionDe = (cClave: string) =>
    aula?.inscripciones.find((i) => i.curso_clave === cClave)

  const indiceLeccionActiva =
    vistaEfectiva?.tipo === 'leccion'
      ? listaLecciones.findIndex((l) => l.id === vistaEfectiva.id)
      : -1
  const leccionActiva = indiceLeccionActiva >= 0 ? listaLecciones[indiceLeccionActiva] : null
  const evalActiva =
    vistaEfectiva?.tipo === 'evaluacion'
      ? (detalleAula?.evaluaciones.find((ev) => ev.id === vistaEfectiva.id) ?? null)
      : null

  return (
    <div className="pagina-publica">
      <Encabezado titulo="Cursos y diplomados" />
      <main className="contenido medio">
        <div className="encabezado-seccion">
          <div>
            <h1>{clave ? (cursoPub?.titulo ?? 'Aula del curso') : 'Cursos y diplomados'}</h1>
            <p className="ayuda">
              Aula virtual ligera FIME · Alumnos con cuenta institucional y participantes externos.
            </p>
          </div>
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
            {clave && (
              <Link className="btn secundario" to="/cursos">
                Volver al catálogo
              </Link>
            )}
            <Link className="btn secundario" to="/constancia-curso">
              Verificar constancia
            </Link>
            <Link className="btn secundario" to="/alumnos">
              Soy alumno
            </Link>
          </div>
        </div>

        {aviso && (
          <p className="aviso" role="status">
            {aviso}
          </p>
        )}
        {errorAccion && (
          <p className="error" role="alert">
            {errorAccion}
          </p>
        )}

        <section className="bloque" style={{ marginBottom: '1rem' }}>
          {aula ? (
            <>
              <div className="encabezado-seccion">
                <div>
                  <strong>{aula.perfil.nombre}</strong>{' '}
                  <span className="etiqueta">
                    {aula.perfil.tipo === 'alumno' ? 'Alumno' : 'Participante externo'}
                  </span>
                  <p className="ayuda">
                    {aula.perfil.matricula
                      ? `Matrícula ${aula.perfil.matricula}`
                      : aula.perfil.correo}
                  </p>
                </div>
                <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                  {aula.perfil.tipo === 'externo' && (
                    <button
                      className="btn secundario"
                      type="button"
                      onClick={() => setMostrarCambioClave(!mostrarCambioClave)}
                    >
                      Cambiar contraseña
                    </button>
                  )}
                  <button className="btn secundario" type="button" onClick={() => void salir()}>
                    Cerrar sesión
                  </button>
                </div>
              </div>
              {mostrarCambioClave && aula.perfil.tipo === 'externo' && (
                <form
                  onSubmit={cambiarClave}
                  style={{
                    borderTop: '1px solid var(--borde)',
                    paddingTop: '0.75rem',
                    marginTop: '0.75rem',
                  }}
                >
                  <Campo etiqueta="Contraseña actual">
                    <input
                      type="password"
                      value={formClave.actual}
                      onChange={(e) => setFormClave({ ...formClave, actual: e.target.value })}
                      required
                    />
                  </Campo>
                  <Campo etiqueta="Nueva contraseña" ayuda="Mínimo 8 caracteres, no solo números.">
                    <input
                      type="password"
                      value={formClave.nueva}
                      onChange={(e) => setFormClave({ ...formClave, nueva: e.target.value })}
                      required
                    />
                  </Campo>
                  <button className="btn" type="submit" disabled={enviandoClave}>
                    {enviandoClave ? 'Guardando…' : 'Guardar nueva contraseña'}
                  </button>
                </form>
              )}
            </>
          ) : (
            <>
              <div className="encabezado-seccion">
                <h2>
                  {modoAcceso === 'entrar'
                    ? 'Acceso externos'
                    : modoAcceso === 'registro'
                      ? 'Crear cuenta externa'
                      : 'Recuperar contraseña'}
                </h2>
                <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
                  {modoAcceso !== 'entrar' && (
                    <button
                      className="btn secundario"
                      type="button"
                      onClick={() => {
                        setModoAcceso('entrar')
                        setErrorAcceso('')
                        setMensajeRecuperacion('')
                      }}
                    >
                      Ya tengo cuenta
                    </button>
                  )}
                  {modoAcceso !== 'registro' && (
                    <button
                      className="btn secundario"
                      type="button"
                      onClick={() => {
                        setModoAcceso('registro')
                        setErrorAcceso('')
                        setMensajeRecuperacion('')
                      }}
                    >
                      Crear cuenta
                    </button>
                  )}
                  {modoAcceso !== 'recuperar' && (
                    <button
                      className="btn secundario"
                      type="button"
                      onClick={() => {
                        setModoAcceso('recuperar')
                        setErrorAcceso('')
                        setMensajeRecuperacion('')
                      }}
                    >
                      Olvidé mi contraseña
                    </button>
                  )}
                </div>
              </div>
              <p className="ayuda">
                Si eres alumno de la FIME, inicia sesión primero en{' '}
                <Link to="/alumnos">/alumnos</Link> y vuelve aquí: tu matrícula se reconoce sola.
              </p>
              <form onSubmit={enviarAcceso}>
                {modoAcceso === 'registro' && (
                  <>
                    <Campo etiqueta="Nombre completo">
                      <input
                        value={formAcceso.nombre}
                        onChange={(e) => setFormAcceso({ ...formAcceso, nombre: e.target.value })}
                        required
                      />
                    </Campo>
                    <Campo etiqueta="Teléfono (opcional)">
                      <input
                        value={formAcceso.telefono}
                        onChange={(e) => setFormAcceso({ ...formAcceso, telefono: e.target.value })}
                      />
                    </Campo>
                  </>
                )}
                <Campo etiqueta="Correo electrónico">
                  <input
                    type="email"
                    value={formAcceso.correo}
                    onChange={(e) => setFormAcceso({ ...formAcceso, correo: e.target.value })}
                    required
                  />
                </Campo>
                {modoAcceso === 'recuperar' && (
                  <>
                    <div style={{ marginBottom: '0.75rem' }}>
                      <button
                        className="btn secundario"
                        type="button"
                        onClick={() => void pedirCodigo()}
                      >
                        Enviarme código por correo
                      </button>
                    </div>
                    {mensajeRecuperacion && (
                      <p className="aviso" role="status">
                        {mensajeRecuperacion}
                      </p>
                    )}
                    <Campo etiqueta="Código de 8 dígitos">
                      <input
                        value={formAcceso.codigo}
                        onChange={(e) =>
                          setFormAcceso({
                            ...formAcceso,
                            codigo: e.target.value.replace(/\D/g, '').slice(0, 8),
                          })
                        }
                        inputMode="numeric"
                        required
                      />
                    </Campo>
                  </>
                )}
                <Campo
                  etiqueta={modoAcceso === 'recuperar' ? 'Nueva contraseña' : 'Contraseña'}
                  ayuda={
                    modoAcceso !== 'entrar' ? 'Mínimo 8 caracteres, no solo números.' : undefined
                  }
                >
                  <input
                    type="password"
                    value={formAcceso.contrasena}
                    onChange={(e) => setFormAcceso({ ...formAcceso, contrasena: e.target.value })}
                    required
                  />
                </Campo>
                {errorAcceso && (
                  <p className="error" role="alert">
                    {errorAcceso}
                  </p>
                )}
                <button className="btn" type="submit" disabled={enviandoAcceso}>
                  {enviandoAcceso
                    ? 'Un momento…'
                    : modoAcceso === 'entrar'
                      ? 'Entrar al aula'
                      : modoAcceso === 'registro'
                        ? 'Registrarme y entrar'
                        : 'Restablecer y entrar'}
                </button>
              </form>
            </>
          )}
        </section>

        {!clave && (
          <>
            <div className="bloque" style={{ marginBottom: '1rem' }}>
              <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
                <Campo etiqueta="Buscar curso">
                  <input
                    value={busqueda}
                    onChange={(e) => setBusqueda(e.target.value)}
                    placeholder="Título o instructor"
                  />
                </Campo>
                <Campo etiqueta="Tipo">
                  <select value={filtroTipo} onChange={(e) => setFiltroTipo(e.target.value)}>
                    <option value="">Todos</option>
                    <option value="curso">Curso</option>
                    <option value="taller">Taller</option>
                    <option value="diplomado">Diplomado</option>
                  </select>
                </Campo>
              </div>
            </div>

            {errorCatalogo && <p className="error">{errorCatalogo}</p>}
            {cargandoCatalogo ? (
              <p>Cargando oferta…</p>
            ) : catalogo.length === 0 ? (
              <div className="bloque">
                <p className="vacio">
                  Por el momento no hay cursos o diplomados publicados en el catálogo.
                </p>
              </div>
            ) : (
              catalogo.map((curso) => {
                const ins = inscripcionDe(curso.clave)
                return (
                  <article className="bloque" key={curso.id} style={{ marginBottom: '1rem' }}>
                    <div className="encabezado-seccion">
                      <div>
                        <h2>{curso.titulo}</h2>
                        <p className="ayuda">
                          {curso.tipo_texto} · {curso.modalidad_texto} · {curso.duracion_horas} h
                          {curso.instructor_nombre ? ` · ${curso.instructor_nombre}` : ''}
                        </p>
                      </div>
                      <span className={curso.es_gratuito ? 'etiqueta pagado' : 'etiqueta'}>
                        {etiquetaTarifa(curso)}
                      </span>
                    </div>
                    {curso.descripcion && <p>{curso.descripcion}</p>}
                    <p className="ayuda">
                      {curso.cupo !== null
                        ? `Cupo disponible: ${curso.cupo_disponible} de ${curso.cupo}`
                        : 'Sin límite de cupo'}
                      {curso.insignia_nombre ? ` · Incluye insignia: ${curso.insignia_nombre}` : ''}
                    </p>
                    <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                      <Link className="btn secundario" to={`/cursos/${curso.clave}`}>
                        {ins ? 'Abrir aula' : 'Ver temario'}
                      </Link>
                      {aula && !ins && (
                        <button
                          className="btn"
                          type="button"
                          onClick={() => void inscribirse(curso.clave)}
                          disabled={curso.cupo_disponible === 0}
                        >
                          {curso.cupo_disponible === 0 ? 'Cupo lleno' : 'Inscribirme'}
                        </button>
                      )}
                      {ins && (
                        <span className={CLASE_ESTADO[ins.estado] ?? 'etiqueta'}>
                          {ETIQUETA_ESTADO[ins.estado] ?? ins.estado} ({ins.porcentaje}%)
                        </span>
                      )}
                    </div>
                  </article>
                )
              })
            )}
          </>
        )}

        {clave && cargandoCurso && <p>Cargando curso…</p>}

        {clave && !cargandoCurso && cursoPub && !detalleAula && (
          <section className="bloque">
            <div className="encabezado-seccion">
              <div>
                <p className="ayuda">
                  {cursoPub.tipo_texto} · {cursoPub.modalidad_texto} · {cursoPub.duracion_horas} h
                </p>
                {cursoPub.instructor_nombre && <p>Instructor: {cursoPub.instructor_nombre}</p>}
              </div>
              <span className={cursoPub.es_gratuito ? 'etiqueta pagado' : 'etiqueta'}>
                {etiquetaTarifa(cursoPub)}
              </span>
            </div>
            {cursoPub.descripcion && <p>{cursoPub.descripcion}</p>}
            {cursoPub.objetivos && (
              <>
                <h3>Objetivos</h3>
                <p>{cursoPub.objetivos}</p>
              </>
            )}
            {cursoPub.temario.length > 0 && (
              <>
                <h3>Temario</h3>
                {cursoPub.temario.map((m) => (
                  <div key={m.id} style={{ marginBottom: '0.75rem' }}>
                    <strong>
                      {m.orden}. {m.titulo}
                    </strong>
                    <ul>
                      {m.lecciones.map((l) => (
                        <li key={l.id}>
                          {l.titulo} ({l.duracion_min} min)
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </>
            )}
            {aula ? (
              <button
                className="btn"
                type="button"
                onClick={() => void inscribirse(cursoPub.clave)}
                disabled={cursoPub.cupo_disponible === 0}
              >
                {cursoPub.cupo_disponible === 0 ? 'Cupo lleno' : 'Inscribirme en este curso'}
              </button>
            ) : (
              <p className="aviso">
                Inicia sesión como alumno en <Link to="/alumnos">/alumnos</Link> o regístrate arriba
                como participante externo para inscribirte.
              </p>
            )}
          </section>
        )}

        {clave && detalleAula && (
          <>
            <section className="bloque" style={{ marginBottom: '1rem' }}>
              <div className="encabezado-seccion">
                <div>
                  <span className={CLASE_ESTADO[detalleAula.inscripcion.estado] ?? 'etiqueta'}>
                    {ETIQUETA_ESTADO[detalleAula.inscripcion.estado] ??
                      detalleAula.inscripcion.estado}
                  </span>{' '}
                  {detalleAula.inscripcion.ficha_vencida && (
                    <span className="etiqueta cancelado">Ficha vencida</span>
                  )}
                  <p className="ayuda">
                    Folio {detalleAula.inscripcion.folio} · {detalleAula.curso.modalidad_texto} ·{' '}
                    {detalleAula.curso.duracion_horas} h
                  </p>
                </div>
                <div className="cifras">
                  <div className="cifra">
                    <strong>{detalleAula.progreso.porcentaje_lecciones}%</strong>
                    <span>lecciones</span>
                  </div>
                  {detalleAula.progreso.evaluaciones_totales > 0 && (
                    <div className="cifra">
                      <strong>
                        {detalleAula.progreso.evaluaciones_aprobadas}/
                        {detalleAula.progreso.evaluaciones_totales}
                      </strong>
                      <span>exámenes</span>
                    </div>
                  )}
                  {detalleAula.curso.requiere_asistencia && (
                    <div className="cifra">
                      <strong>{detalleAula.inscripcion.asistencia_pct}%</strong>
                      <span>asistencia (mín. {detalleAula.curso.asistencia_minima_pct}%)</span>
                    </div>
                  )}
                </div>
              </div>

              <div
                className="barra-progreso"
                role="progressbar"
                aria-valuenow={detalleAula.progreso.porcentaje_lecciones}
                aria-valuemin={0}
                aria-valuemax={100}
              >
                <div
                  className="barra-progreso-lleno"
                  style={{ width: `${detalleAula.progreso.porcentaje_lecciones}%` }}
                />
              </div>

              {!detalleAula.inscripcion.pago_cubierto && (
                <div className="aviso alerta" role="status" style={{ marginTop: '0.75rem' }}>
                  <p>
                    {detalleAula.inscripcion.ficha_vencida ? (
                      <>
                        Tu ficha <strong>{detalleAula.inscripcion.ficha_referencia}</strong> venció
                        sin pago registrado. Genera una nueva ficha para conservar tu lugar y cubrir
                        el importe (${detalleAula.inscripcion.ficha_monto}).
                      </>
                    ) : (
                      <>
                        El contenido de este curso está bloqueado hasta que Caja valide el pago de
                        la ficha <strong>{detalleAula.inscripcion.ficha_referencia}</strong> ($
                        {detalleAula.inscripcion.ficha_monto}).
                      </>
                    )}
                  </p>
                  <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                    {detalleAula.inscripcion.ficha_vencida ? (
                      <button
                        className="btn"
                        type="button"
                        onClick={() => void regenerarFicha(detalleAula.inscripcion.id)}
                      >
                        Generar nueva ficha
                      </button>
                    ) : (
                      detalleAula.inscripcion.ficha_codigo && (
                        <Link
                          className="btn secundario"
                          to={`/avisar/${detalleAula.inscripcion.ficha_codigo}`}
                        >
                          Avisar pago / ver ficha
                        </Link>
                      )
                    )}
                  </div>
                </div>
              )}

              {detalleAula.inscripcion.estado === 'completada' && (
                <div
                  style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginTop: '0.75rem' }}
                >
                  <a
                    className="btn"
                    href={urlApi(
                      `/cursos/aula/inscripciones/${detalleAula.inscripcion.id}/constancia.pdf`,
                    )}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Descargar constancia PDF
                  </a>
                  {detalleAula.inscripcion.codigo_constancia && (
                    <Link
                      className="btn secundario"
                      to={`/constancia-curso/${detalleAula.inscripcion.codigo_constancia}`}
                    >
                      Verificar constancia QR
                    </Link>
                  )}
                  {detalleAula.inscripcion.badge_codigo && (
                    <Link
                      className="btn secundario"
                      to={`/insignia/${detalleAula.inscripcion.badge_codigo}`}
                    >
                      Ver insignia Open Badges 3.0
                    </Link>
                  )}
                </div>
              )}
            </section>

            {detalleAula.inscripcion.pago_cubierto && (
              <div className="aula-grid">
                <aside className="bloque" aria-label="Índice del curso">
                  <div className="aula-nav">
                    {detalleAula.modulos.map((mod) => (
                      <div key={mod.id}>
                        <div className="aula-nav-grupo">
                          {mod.orden}. {mod.titulo}
                        </div>
                        {mod.lecciones.map((lec) => {
                          const activa =
                            vistaEfectiva?.tipo === 'leccion' && vistaEfectiva.id === lec.id
                          return (
                            <button
                              key={lec.id}
                              type="button"
                              className={activa ? 'aula-nav-item activo' : 'aula-nav-item'}
                              onClick={() => setVistaActiva({ tipo: 'leccion', id: lec.id })}
                            >
                              <span>{lec.titulo}</span>
                              <span>{lec.completada ? '✓' : '○'}</span>
                            </button>
                          )
                        })}
                      </div>
                    ))}
                    {detalleAula.evaluaciones.length > 0 && (
                      <div>
                        <div className="aula-nav-grupo">Evaluaciones</div>
                        {detalleAula.evaluaciones.map((ev) => {
                          const activa =
                            vistaEfectiva?.tipo === 'evaluacion' && vistaEfectiva.id === ev.id
                          return (
                            <button
                              key={ev.id}
                              type="button"
                              className={activa ? 'aula-nav-item activo' : 'aula-nav-item'}
                              onClick={() => setVistaActiva({ tipo: 'evaluacion', id: ev.id })}
                            >
                              <span>{ev.titulo}</span>
                              <span>{ev.aprobada ? '✓' : '•'}</span>
                            </button>
                          )
                        })}
                      </div>
                    )}
                    {detalleAula.curso.requiere_proyecto && (
                      <div>
                        <div className="aula-nav-grupo">Proyecto</div>
                        <button
                          type="button"
                          className={
                            vistaEfectiva?.tipo === 'proyecto'
                              ? 'aula-nav-item activo'
                              : 'aula-nav-item'
                          }
                          onClick={() => setVistaActiva({ tipo: 'proyecto' })}
                        >
                          <span>Entrega de proyecto</span>
                          <span>{detalleAula.entrega?.estado === 'aprobada' ? '✓' : '•'}</span>
                        </button>
                      </div>
                    )}
                  </div>
                </aside>

                <section className="bloque" aria-live="polite">
                  {leccionActiva && (
                    <>
                      <div className="encabezado-seccion">
                        <div>
                          <p className="ayuda">
                            Módulo {leccionActiva.moduloOrden}: {leccionActiva.moduloTitulo} ·{' '}
                            {leccionActiva.duracion_min} min
                            {leccionActiva.obligatoria ? ' · Obligatoria' : ' · Opcional'}
                          </p>
                          <h2>{leccionActiva.titulo}</h2>
                        </div>
                        {leccionActiva.completada && (
                          <span className="etiqueta pagado">Completada</span>
                        )}
                      </div>

                      {leccionActiva.contenido && (
                        <MarkdownSeguro texto={leccionActiva.contenido} />
                      )}

                      <div
                        style={{
                          display: 'flex',
                          gap: '0.5rem',
                          flexWrap: 'wrap',
                          marginTop: '1rem',
                        }}
                      >
                        {leccionActiva.video_url && esUrlSegura(leccionActiva.video_url) && (
                          <a
                            className="btn secundario"
                            href={leccionActiva.video_url}
                            target="_blank"
                            rel="noopener noreferrer"
                          >
                            Ver video / clase
                          </a>
                        )}
                        {leccionActiva.enlace_url && esUrlSegura(leccionActiva.enlace_url) && (
                          <a
                            className="btn secundario"
                            href={leccionActiva.enlace_url}
                            target="_blank"
                            rel="noopener noreferrer"
                          >
                            Recurso externo
                          </a>
                        )}
                        {leccionActiva.con_pdf && (
                          <a
                            className="btn secundario"
                            href={urlApi(`/cursos/aula/lecciones/${leccionActiva.id}/pdf/`)}
                            target="_blank"
                            rel="noreferrer"
                          >
                            Descargar PDF ({leccionActiva.archivo_nombre})
                          </a>
                        )}
                      </div>

                      <div
                        className="encabezado-seccion"
                        style={{
                          marginTop: '1.25rem',
                          paddingTop: '0.75rem',
                          borderTop: '1px solid var(--borde)',
                        }}
                      >
                        <button
                          className="btn secundario"
                          type="button"
                          disabled={indiceLeccionActiva <= 0}
                          onClick={() =>
                            setVistaActiva({
                              tipo: 'leccion',
                              id: listaLecciones[indiceLeccionActiva - 1].id,
                            })
                          }
                        >
                          ← Anterior
                        </button>
                        <button
                          className={leccionActiva.completada ? 'btn secundario' : 'btn'}
                          type="button"
                          onClick={() =>
                            void toggleLeccion(leccionActiva.id, !leccionActiva.completada)
                          }
                        >
                          {leccionActiva.completada ? 'Desmarcar' : 'Marcar completada'}
                        </button>
                        <button
                          className="btn secundario"
                          type="button"
                          disabled={
                            indiceLeccionActiva >= listaLecciones.length - 1 &&
                            detalleAula.evaluaciones.length === 0 &&
                            !detalleAula.curso.requiere_proyecto
                          }
                          onClick={() => {
                            if (indiceLeccionActiva < listaLecciones.length - 1) {
                              setVistaActiva({
                                tipo: 'leccion',
                                id: listaLecciones[indiceLeccionActiva + 1].id,
                              })
                            } else if (detalleAula.evaluaciones[0]) {
                              setVistaActiva({
                                tipo: 'evaluacion',
                                id: detalleAula.evaluaciones[0].id,
                              })
                            } else if (detalleAula.curso.requiere_proyecto) {
                              setVistaActiva({ tipo: 'proyecto' })
                            }
                          }}
                        >
                          Siguiente →
                        </button>
                      </div>
                    </>
                  )}

                  {evalActiva &&
                    (() => {
                      const sel = respuestas[evalActiva.id] ?? {}
                      const res = ultimoResultado[evalActiva.id]
                      return (
                        <>
                          <div className="encabezado-seccion">
                            <div>
                              <h2>{evalActiva.titulo}</h2>
                              <p className="ayuda">
                                Mínimo aprobatorio: {evalActiva.calificacion_minima}% · Intentos:{' '}
                                {evalActiva.intentos_usados}/{evalActiva.intentos_maximos}
                                {evalActiva.mejor_calificacion !== null
                                  ? ` · Mejor calificación: ${evalActiva.mejor_calificacion}%`
                                  : ''}
                              </p>
                            </div>
                            {evalActiva.aprobada && (
                              <span className="etiqueta pagado">Aprobada</span>
                            )}
                          </div>
                          {evalActiva.instrucciones && (
                            <MarkdownSeguro texto={evalActiva.instrucciones} />
                          )}
                          {res && (
                            <p className={res.aprobado ? 'aviso' : 'error'} role="status">
                              Último intento: {res.aciertos}/{res.total} aciertos (
                              {res.calificacion}
                              %).
                            </p>
                          )}
                          {evalActiva.preguntas.map((p, idx) => (
                            <fieldset key={p.id} style={{ marginBottom: '0.75rem' }}>
                              <legend>
                                {idx + 1}. {p.enunciado}
                              </legend>
                              {p.opciones.map((opc, oIdx) => (
                                <label
                                  key={`${p.id}-${oIdx}`}
                                  style={{ display: 'block', marginBottom: '0.25rem' }}
                                >
                                  <input
                                    type="radio"
                                    name={`preg-${evalActiva.id}-${p.id}`}
                                    checked={sel[p.id] === oIdx}
                                    onChange={() =>
                                      setRespuestas((prev) => ({
                                        ...prev,
                                        [evalActiva.id]: {
                                          ...(prev[evalActiva.id] ?? {}),
                                          [p.id]: oIdx,
                                        },
                                      }))
                                    }
                                  />{' '}
                                  {opc}
                                </label>
                              ))}
                            </fieldset>
                          ))}
                          {evalActiva.intentos_restantes > 0 && evalActiva.preguntas.length > 0 && (
                            <button
                              className="btn"
                              type="button"
                              onClick={() => void enviarExamen(evalActiva.id)}
                            >
                              Enviar evaluación
                            </button>
                          )}
                        </>
                      )
                    })()}

                  {vistaEfectiva?.tipo === 'proyecto' && (
                    <>
                      <h2>Entrega de proyecto</h2>
                      {detalleAula.curso.instrucciones_proyecto && (
                        <MarkdownSeguro texto={detalleAula.curso.instrucciones_proyecto} />
                      )}
                      {detalleAula.entrega && (
                        <div className="aviso" style={{ marginBottom: '0.75rem' }}>
                          <strong>Estado actual:</strong> {detalleAula.entrega.estado_texto}
                          {detalleAula.entrega.retroalimentacion && (
                            <p>Retroalimentación: {detalleAula.entrega.retroalimentacion}</p>
                          )}
                        </div>
                      )}
                      <form onSubmit={(e) => void enviarProyecto(e, detalleAula.curso.id)}>
                        <Campo etiqueta="Enlace al proyecto (opcional, https://...)">
                          <input
                            value={urlEntrega}
                            onChange={(e) => setUrlEntrega(e.target.value)}
                            placeholder="https://github.com/..."
                          />
                        </Campo>
                        <Campo etiqueta="Archivo PDF del proyecto (opcional, máx. 5 MB)">
                          <input
                            type="file"
                            accept="application/pdf,.pdf"
                            onChange={(e) => setArchivoEntrega(e.target.files?.[0] ?? null)}
                          />
                        </Campo>
                        <Campo etiqueta="Notas para el instructor">
                          <textarea
                            rows={3}
                            value={notaEntrega}
                            onChange={(e) => setNotaEntrega(e.target.value)}
                          />
                        </Campo>
                        <button className="btn" type="submit" disabled={enviandoEntrega}>
                          {enviandoEntrega ? 'Enviando…' : 'Enviar entrega'}
                        </button>
                      </form>
                    </>
                  )}
                </section>
              </div>
            )}
          </>
        )}
      </main>
    </div>
  )
}

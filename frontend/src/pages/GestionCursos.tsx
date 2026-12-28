import { useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ApiError, api } from '../api/client'
import type {
  CursoAdmin,
  EvaluacionAdmin,
  LeccionAdmin,
  MaterialLeccion,
  ModalidadCurso,
  ModuloCursoAdmin,
  OpcionesCursos,
  PreguntaAdmin,
  TipoCurso,
} from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Campo } from '../components/administracion/Formulario'
import { formatearTamano } from '../components/cursos/MaterialesLeccion'
import PanelCursoGestion from '../components/cursos/PanelCursoGestion'
import VistaPreviaAulaCurso from '../components/cursos/VistaPreviaAulaCurso'
import MarkdownSeguro from '../components/MarkdownSeguro'
import { manejaCursos } from '../modulos'

const FORMATOS_MATERIAL = '.pdf,.pptx,.docx,.xlsx,.png,.jpg,.jpeg,.webp,.zip,.txt,.csv'

const CURSO_VACIO = {
  clave: '',
  titulo: '',
  tipo: 'curso' as TipoCurso,
  modalidad: 'en_linea' as ModalidadCurso,
  descripcion: '',
  objetivos: '',
  instructor_nombre: '',
  instructor_usuario: '',
  duracion_horas: '10',
  fecha_inicio: '',
  fecha_fin: '',
  cupo: '',
  concepto: '',
  concepto_externo: '',
  insignia: '',
  requiere_proyecto: false,
  instrucciones_proyecto: '',
  requiere_asistencia: false,
  asistencia_minima_pct: '80',
}

const LECCION_VACIA = {
  titulo: '',
  contenido: '',
  video_url: '',
  enlace_url: '',
  duracion_min: '15',
  orden: '1',
  obligatoria: true,
}

const EVAL_VACIA = {
  titulo: '',
  modulo: '',
  instrucciones: '',
  calificacion_minima: '70',
  intentos_maximos: '3',
  orden: '1',
  activa: true,
}

const PREGUNTA_VACIA = {
  enunciado: '',
  opcionesTexto: '',
  correcta: '0',
  explicacion: '',
  orden: '1',
}

function descargarBlob(blob: Blob, nombre: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = nombre
  a.click()
  URL.revokeObjectURL(url)
}

function etiquetaCosto(c: CursoAdmin): string {
  if (c.es_gratuito) return 'Gratuito'
  const al = c.precio_alumno
  const ex = c.precio_externo
  if (al === ex) return `$${al}`
  return `Al: ${al ? `$${al}` : 'Gratis'} / Ext: ${ex ? `$${ex}` : 'Gratis'}`
}

/** Gestión del catálogo de cursos, módulos, lecciones, evaluaciones y operación. */
export default function GestionCursos() {
  const { perfil } = useAuth()
  const [params] = useSearchParams()
  const puedeManejar = perfil ? manejaCursos(perfil) : false

  const [cursos, setCursos] = useState<CursoAdmin[]>([])
  const [opciones, setOpciones] = useState<OpcionesCursos>({
    conceptos: [],
    insignias: [],
    instructores: [],
  })
  const [seleccionId, setSeleccionId] = useState<number | null>(
    params.get('curso') ? Number(params.get('curso')) : null,
  )
  const [detalle, setDetalle] = useState<CursoAdmin | null>(null)
  const [mostrarFormCurso, setMostrarFormCurso] = useState(false)
  const [editandoId, setEditandoId] = useState<number | null>(null)
  const [formCurso, setFormCurso] = useState(CURSO_VACIO)
  const [duplicando, setDuplicando] = useState<{
    curso: CursoAdmin
    clave: string
    titulo: string
  } | null>(null)

  const [formModulo, setFormModulo] = useState({ titulo: '', descripcion: '', orden: '1' })
  const [editandoModuloId, setEditandoModuloId] = useState<number | null>(null)
  const [moduloParaLeccion, setModuloParaLeccion] = useState<number | null>(null)
  const [editandoLeccionId, setEditandoLeccionId] = useState<number | null>(null)
  const [formLeccion, setFormLeccion] = useState(LECCION_VACIA)
  const [vistaPreviaMd, setVistaPreviaMd] = useState(false)
  const [colaArchivos, setColaArchivos] = useState<File[]>([])
  const [subiendoArchivos, setSubiendoArchivos] = useState(false)
  const [mostrarVistaPreviaAula, setMostrarVistaPreviaAula] = useState(false)
  const [scrollPendienteId, setScrollPendienteId] = useState<number | null>(null)
  const detalleRef = useRef<HTMLElement | null>(null)

  const [formEval, setFormEval] = useState(EVAL_VACIA)
  const [editandoEvalId, setEditandoEvalId] = useState<number | null>(null)
  const [evalParaPregunta, setEvalParaPregunta] = useState<number | null>(null)
  const [editandoPreguntaId, setEditandoPreguntaId] = useState<number | null>(null)
  const [formPregunta, setFormPregunta] = useState(PREGUNTA_VACIA)

  const [cargando, setCargando] = useState(true)
  const [aviso, setAviso] = useState('')
  const [error, setError] = useState('')

  const cargarCursos = useCallback(async () => {
    setCargando(true)
    try {
      const [lista, ops] = await Promise.all([
        api.get<CursoAdmin[]>('/cursos/catalogo/'),
        api.get<OpcionesCursos>('/cursos/opciones/'),
      ])
      setCursos(lista)
      setOpciones(ops)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'No se pudo cargar el catálogo de cursos.')
    } finally {
      setCargando(false)
    }
  }, [])

  const cargarDetalle = useCallback(async (id: number | null) => {
    if (!id) {
      setDetalle(null)
      return
    }
    try {
      const d = await api.get<CursoAdmin>(`/cursos/catalogo/${id}/`)
      setDetalle(d)
    } catch {
      setDetalle(null)
    }
  }, [])

  useEffect(() => {
    void cargarCursos()
  }, [cargarCursos])

  useEffect(() => {
    void cargarDetalle(seleccionId)
  }, [seleccionId, cargarDetalle])

  useEffect(() => {
    if (scrollPendienteId && detalle?.id === scrollPendienteId) {
      if (typeof detalleRef.current?.scrollIntoView === 'function') {
        detalleRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' })
      }
      setScrollPendienteId(null)
    }
  }, [scrollPendienteId, detalle])

  const abrirContenido = (id: number) => {
    setSeleccionId(id)
    setMostrarVistaPreviaAula(false)
    if (detalle?.id === id) {
      if (typeof detalleRef.current?.scrollIntoView === 'function') {
        detalleRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' })
      }
    } else {
      setScrollPendienteId(id)
    }
  }

  const abrirNuevo = () => {
    setEditandoId(null)
    setFormCurso(CURSO_VACIO)
    setMostrarFormCurso(true)
    setError('')
    setAviso('')
  }

  const abrirEditar = (c: CursoAdmin) => {
    setEditandoId(c.id)
    setFormCurso({
      clave: c.clave,
      titulo: c.titulo,
      tipo: c.tipo,
      modalidad: c.modalidad,
      descripcion: c.descripcion,
      objetivos: c.objetivos,
      instructor_nombre: c.instructor_nombre,
      instructor_usuario: c.instructor_usuario ? String(c.instructor_usuario) : '',
      duracion_horas: String(c.duracion_horas),
      fecha_inicio: c.fecha_inicio ?? '',
      fecha_fin: c.fecha_fin ?? '',
      cupo: c.cupo !== null ? String(c.cupo) : '',
      concepto: c.concepto !== null ? String(c.concepto) : '',
      concepto_externo: c.concepto_externo !== null ? String(c.concepto_externo) : '',
      insignia: c.insignia !== null ? String(c.insignia) : '',
      requiere_proyecto: c.requiere_proyecto,
      instrucciones_proyecto: c.instrucciones_proyecto,
      requiere_asistencia: c.requiere_asistencia,
      asistencia_minima_pct: String(c.asistencia_minima_pct),
    })
    setMostrarFormCurso(true)
    setError('')
    setAviso('')
  }

  const guardarCurso = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setAviso('')
    const cuerpo = {
      clave: formCurso.clave.trim(),
      titulo: formCurso.titulo.trim(),
      tipo: formCurso.tipo,
      modalidad: formCurso.modalidad,
      descripcion: formCurso.descripcion.trim(),
      objetivos: formCurso.objetivos.trim(),
      instructor_nombre: formCurso.instructor_nombre.trim(),
      instructor_usuario: formCurso.instructor_usuario
        ? Number(formCurso.instructor_usuario)
        : null,
      duracion_horas: Number(formCurso.duracion_horas) || 1,
      fecha_inicio: formCurso.fecha_inicio || null,
      fecha_fin: formCurso.fecha_fin || null,
      cupo: formCurso.cupo ? Number(formCurso.cupo) : null,
      concepto: formCurso.concepto ? Number(formCurso.concepto) : null,
      concepto_externo: formCurso.concepto_externo ? Number(formCurso.concepto_externo) : null,
      insignia: formCurso.insignia ? Number(formCurso.insignia) : null,
      requiere_proyecto: formCurso.requiere_proyecto,
      instrucciones_proyecto: formCurso.instrucciones_proyecto.trim(),
      requiere_asistencia: formCurso.requiere_asistencia,
      asistencia_minima_pct: Number(formCurso.asistencia_minima_pct) || 80,
    }
    try {
      const guardado = editandoId
        ? await api.patch<CursoAdmin>(`/cursos/catalogo/${editandoId}/`, cuerpo)
        : await api.post<CursoAdmin>('/cursos/catalogo/', cuerpo)
      setMostrarFormCurso(false)
      setAviso(editandoId ? 'Curso actualizado.' : 'Curso creado en borrador.')
      await cargarCursos()
      setSeleccionId(guardado.id)
      await cargarDetalle(guardado.id)
    } catch (err) {
      setError(
        err instanceof ApiError
          ? (Object.values(err.campos())[0] ?? err.message)
          : 'No se pudo guardar el curso.',
      )
    }
  }

  const confirmarDuplicar = async (e: FormEvent) => {
    e.preventDefault()
    if (!duplicando) return
    setError('')
    setAviso('')
    try {
      const copia = await api.post<CursoAdmin>(
        `/cursos/catalogo/${duplicando.curso.id}/duplicar/`,
        {
          clave: duplicando.clave.trim(),
          titulo: duplicando.titulo.trim(),
        },
      )
      setDuplicando(null)
      setAviso(`Curso duplicado como borrador: ${copia.titulo} (${copia.clave}).`)
      await cargarCursos()
      setSeleccionId(copia.id)
      await cargarDetalle(copia.id)
    } catch (err) {
      setError(
        err instanceof ApiError
          ? (Object.values(err.campos())[0] ?? err.message)
          : 'No se pudo duplicar el curso.',
      )
    }
  }

  const togglePublicar = async (c: CursoAdmin) => {
    setError('')
    setAviso('')
    try {
      await api.post(`/cursos/catalogo/${c.id}/publicar/`, { publicado: !c.publicado })
      setAviso(
        !c.publicado ? 'Curso publicado en /cursos.' : 'Curso ocultado del catálogo público.',
      )
      await cargarCursos()
      if (seleccionId === c.id) await cargarDetalle(c.id)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo cambiar la publicación.')
    }
  }

  const guardarModulo = async (e: FormEvent) => {
    e.preventDefault()
    if (!detalle) return
    setError('')
    try {
      const cuerpo = {
        titulo: formModulo.titulo.trim(),
        descripcion: formModulo.descripcion.trim(),
        orden: Number(formModulo.orden) || 1,
      }
      if (editandoModuloId) {
        await api.patch(`/cursos/modulos/${editandoModuloId}/`, cuerpo)
        setEditandoModuloId(null)
        setAviso('Módulo actualizado.')
      } else {
        await api.post(`/cursos/catalogo/${detalle.id}/modulos/`, cuerpo)
        setAviso('Módulo agregado.')
      }
      setFormModulo({
        titulo: '',
        descripcion: '',
        orden: String((detalle.modulos?.length ?? 0) + 2),
      })
      await cargarDetalle(detalle.id)
      await cargarCursos()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo guardar el módulo.')
    }
  }

  const editarModulo = (mod: ModuloCursoAdmin) => {
    setEditandoModuloId(mod.id)
    setFormModulo({
      titulo: mod.titulo,
      descripcion: mod.descripcion,
      orden: String(mod.orden),
    })
  }

  const borrarModulo = async (mod: ModuloCursoAdmin) => {
    if (!detalle) return
    try {
      await api.delete(`/cursos/modulos/${mod.id}/`)
      if (editandoModuloId === mod.id) {
        setEditandoModuloId(null)
        setFormModulo({ titulo: '', descripcion: '', orden: '1' })
      }
      await cargarDetalle(detalle.id)
      await cargarCursos()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo eliminar el módulo.')
    }
  }

  const subirMaterialesLeccion = async (leccionId: number, archivos: File[]) => {
    if (!detalle || archivos.length === 0) return
    setSubiendoArchivos(true)
    setError('')
    let subidos = 0
    const errores: string[] = []
    for (const archivo of archivos) {
      try {
        const fd = new FormData()
        fd.append('archivo', archivo)
        await api.postForm<MaterialLeccion>(`/cursos/lecciones/${leccionId}/materiales/`, fd)
        subidos += 1
      } catch (err) {
        const msg =
          err instanceof ApiError
            ? (Object.values(err.campos())[0] ?? err.message)
            : 'Error al subir archivo.'
        errores.push(`${archivo.name}: ${msg}`)
      }
    }
    setSubiendoArchivos(false)
    if (subidos > 0) {
      setAviso(
        subidos === 1
          ? '1 archivo subido a la lección.'
          : `${subidos} archivos subidos a la lección.`,
      )
    }
    if (errores.length > 0) setError(errores.join(' · '))
    await cargarDetalle(detalle.id)
  }

  const bajarMaterialLeccion = async (mat: MaterialLeccion) => {
    setError('')
    try {
      descargarBlob(await api.blob(`/cursos/materiales/${mat.id}/`), mat.nombre_archivo)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo descargar el archivo.')
    }
  }

  const quitarMaterialLeccion = async (matId: number) => {
    if (!detalle) return
    setError('')
    try {
      await api.delete(`/cursos/materiales/${matId}/`)
      setAviso('Archivo eliminado.')
      await cargarDetalle(detalle.id)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo eliminar el archivo.')
    }
  }

  const guardarLeccion = async (e: FormEvent, moduloId: number) => {
    e.preventDefault()
    if (!detalle) return
    setError('')
    const cuerpo = {
      titulo: formLeccion.titulo.trim(),
      contenido: formLeccion.contenido.trim(),
      video_url: formLeccion.video_url.trim(),
      enlace_url: formLeccion.enlace_url.trim(),
      duracion_min: Number(formLeccion.duracion_min) || 15,
      orden: Number(formLeccion.orden) || 1,
      obligatoria: formLeccion.obligatoria,
    }
    try {
      let leccionId = editandoLeccionId
      if (editandoLeccionId) {
        await api.patch(`/cursos/lecciones/${editandoLeccionId}/`, cuerpo)
        setAviso('Lección actualizada.')
      } else {
        const creada = await api.post<LeccionAdmin>(
          `/cursos/modulos/${moduloId}/lecciones/`,
          cuerpo,
        )
        leccionId = creada.id
        setAviso('Lección agregada.')
      }
      const pendientes = [...colaArchivos]
      setColaArchivos([])
      setFormLeccion(LECCION_VACIA)
      setModuloParaLeccion(null)
      setEditandoLeccionId(null)
      setVistaPreviaMd(false)
      if (leccionId && pendientes.length > 0) {
        await subirMaterialesLeccion(leccionId, pendientes)
      } else {
        await cargarDetalle(detalle.id)
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? (Object.values(err.campos())[0] ?? err.message)
          : 'No se pudo guardar la lección.',
      )
    }
  }

  const editarLeccion = (lec: LeccionAdmin) => {
    setModuloParaLeccion(lec.modulo)
    setEditandoLeccionId(lec.id)
    setVistaPreviaMd(false)
    setColaArchivos([])
    setFormLeccion({
      titulo: lec.titulo,
      contenido: lec.contenido,
      video_url: lec.video_url,
      enlace_url: lec.enlace_url,
      duracion_min: String(lec.duracion_min),
      orden: String(lec.orden),
      obligatoria: lec.obligatoria,
    })
  }

  const bajarPdfLeccion = async (leccionId: number, nombre: string) => {
    try {
      descargarBlob(await api.blob(`/cursos/lecciones/${leccionId}/pdf/`), nombre || 'leccion.pdf')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo descargar el PDF.')
    }
  }

  const quitarPdfLeccion = async (leccionId: number) => {
    if (!detalle) return
    try {
      await api.delete(`/cursos/lecciones/${leccionId}/pdf/`)
      await cargarDetalle(detalle.id)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo quitar el PDF.')
    }
  }

  const borrarLeccion = async (leccionId: number) => {
    if (!detalle) return
    try {
      await api.delete(`/cursos/lecciones/${leccionId}/`)
      if (editandoLeccionId === leccionId) {
        setEditandoLeccionId(null)
        setModuloParaLeccion(null)
        setFormLeccion(LECCION_VACIA)
        setColaArchivos([])
      }
      await cargarDetalle(detalle.id)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo eliminar la lección.')
    }
  }

  const guardarEvaluacion = async (e: FormEvent) => {
    e.preventDefault()
    if (!detalle) return
    setError('')
    const cuerpo = {
      titulo: formEval.titulo.trim(),
      modulo: formEval.modulo ? Number(formEval.modulo) : null,
      instrucciones: formEval.instrucciones.trim(),
      calificacion_minima: Number(formEval.calificacion_minima) || 70,
      intentos_maximos: Number(formEval.intentos_maximos) || 3,
      orden: Number(formEval.orden) || 1,
      activa: formEval.activa,
    }
    try {
      if (editandoEvalId) {
        await api.patch(`/cursos/evaluaciones/${editandoEvalId}/`, cuerpo)
        setEditandoEvalId(null)
        setAviso('Evaluación actualizada.')
      } else {
        await api.post(`/cursos/catalogo/${detalle.id}/evaluaciones/`, cuerpo)
        setAviso('Evaluación creada.')
      }
      setFormEval(EVAL_VACIA)
      await cargarDetalle(detalle.id)
      await cargarCursos()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo guardar la evaluación.')
    }
  }

  const editarEvaluacion = (ev: EvaluacionAdmin) => {
    setEditandoEvalId(ev.id)
    setFormEval({
      titulo: ev.titulo,
      modulo: ev.modulo ? String(ev.modulo) : '',
      instrucciones: ev.instrucciones,
      calificacion_minima: String(ev.calificacion_minima),
      intentos_maximos: String(ev.intentos_maximos),
      orden: String(ev.orden),
      activa: ev.activa,
    })
  }

  const borrarEvaluacion = async (ev: EvaluacionAdmin) => {
    if (!detalle) return
    try {
      await api.delete(`/cursos/evaluaciones/${ev.id}/`)
      if (editandoEvalId === ev.id) {
        setEditandoEvalId(null)
        setFormEval(EVAL_VACIA)
      }
      await cargarDetalle(detalle.id)
      await cargarCursos()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo eliminar la evaluación.')
    }
  }

  const guardarPregunta = async (e: FormEvent, evalId: number) => {
    e.preventDefault()
    if (!detalle) return
    setError('')
    const opcionesLista = formPregunta.opcionesTexto
      .split('\n')
      .map((l) => l.trim())
      .filter(Boolean)
    const cuerpo = {
      enunciado: formPregunta.enunciado.trim(),
      opciones: opcionesLista,
      correcta: Number(formPregunta.correcta) || 0,
      explicacion: formPregunta.explicacion.trim(),
      orden: Number(formPregunta.orden) || 1,
    }
    try {
      if (editandoPreguntaId) {
        await api.patch(`/cursos/preguntas/${editandoPreguntaId}/`, cuerpo)
        setAviso('Pregunta actualizada.')
      } else {
        await api.post(`/cursos/evaluaciones/${evalId}/preguntas/`, cuerpo)
        setAviso('Pregunta agregada.')
      }
      setFormPregunta(PREGUNTA_VACIA)
      setEvalParaPregunta(null)
      setEditandoPreguntaId(null)
      await cargarDetalle(detalle.id)
    } catch (err) {
      setError(
        err instanceof ApiError
          ? (Object.values(err.campos())[0] ?? err.message)
          : 'No se pudo guardar la pregunta.',
      )
    }
  }

  const editarPregunta = (p: PreguntaAdmin) => {
    setEvalParaPregunta(p.evaluacion)
    setEditandoPreguntaId(p.id)
    setFormPregunta({
      enunciado: p.enunciado,
      opcionesTexto: p.opciones.join('\n'),
      correcta: String(p.correcta),
      explicacion: p.explicacion ?? '',
      orden: String(p.orden),
    })
  }

  const borrarPregunta = async (preguntaId: number) => {
    if (!detalle) return
    try {
      await api.delete(`/cursos/preguntas/${preguntaId}/`)
      if (editandoPreguntaId === preguntaId) {
        setEditandoPreguntaId(null)
        setEvalParaPregunta(null)
        setFormPregunta(PREGUNTA_VACIA)
      }
      await cargarDetalle(detalle.id)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo borrar la pregunta.')
    }
  }

  const puedeEditarDetalle = Boolean(puedeManejar || detalle?.puede_editar)

  return (
    <>
      <div className="encabezado-seccion">
        <div>
          <h1>Cursos y diplomados</h1>
          <p className="ayuda">
            Catálogo LMS ligero. Los cursos publicados aparecen en <Link to="/cursos">/cursos</Link>
            .
          </p>
        </div>
        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
          <Link className="btn secundario" to="/inscripciones-cursos">
            Inscritos y revisiones
          </Link>
          {puedeManejar && (
            <button className="btn" type="button" onClick={abrirNuevo}>
              Nuevo curso
            </button>
          )}
        </div>
      </div>

      {aviso && (
        <p className="aviso" role="status">
          {aviso}
        </p>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {duplicando && puedeManejar && (
        <form onSubmit={confirmarDuplicar} className="bloque" style={{ marginBottom: '1rem' }}>
          <h2>Duplicar: {duplicando.curso.titulo}</h2>
          <p className="ayuda">
            Clona módulos, lecciones (con sus PDFs), evaluaciones y preguntas en un nuevo curso en
            borrador, sin copiar inscripciones.
          </p>
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
              gap: '0.75rem',
            }}
          >
            <Campo etiqueta="Nueva clave (slug)">
              <input
                value={duplicando.clave}
                onChange={(e) => setDuplicando({ ...duplicando, clave: e.target.value })}
                required
              />
            </Campo>
            <Campo etiqueta="Nuevo título">
              <input
                value={duplicando.titulo}
                onChange={(e) => setDuplicando({ ...duplicando, titulo: e.target.value })}
                required
              />
            </Campo>
          </div>
          <div style={{ display: 'flex', gap: '0.5rem' }}>
            <button className="btn" type="submit">
              Crear copia
            </button>
            <button className="btn secundario" type="button" onClick={() => setDuplicando(null)}>
              Cancelar
            </button>
          </div>
        </form>
      )}

      {mostrarFormCurso && puedeManejar && (
        <form onSubmit={guardarCurso} className="bloque" style={{ marginBottom: '1rem' }}>
          <h2>{editandoId ? 'Editar curso' : 'Nuevo curso o diplomado'}</h2>
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
              gap: '0.75rem',
            }}
          >
            <Campo etiqueta="Clave (slug único)">
              <input
                value={formCurso.clave}
                onChange={(e) => setFormCurso({ ...formCurso, clave: e.target.value })}
                placeholder="python-jr-2027"
                required
              />
            </Campo>
            <Campo etiqueta="Título">
              <input
                value={formCurso.titulo}
                onChange={(e) => setFormCurso({ ...formCurso, titulo: e.target.value })}
                required
              />
            </Campo>
            <Campo etiqueta="Tipo">
              <select
                value={formCurso.tipo}
                onChange={(e) => setFormCurso({ ...formCurso, tipo: e.target.value as TipoCurso })}
              >
                <option value="curso">Curso</option>
                <option value="taller">Taller</option>
                <option value="diplomado">Diplomado</option>
              </select>
            </Campo>
            <Campo etiqueta="Modalidad">
              <select
                value={formCurso.modalidad}
                onChange={(e) =>
                  setFormCurso({ ...formCurso, modalidad: e.target.value as ModalidadCurso })
                }
              >
                <option value="en_linea">En línea</option>
                <option value="presencial">Presencial</option>
                <option value="hibrido">Híbrido</option>
              </select>
            </Campo>
            <Campo etiqueta="Instructor (nombre visible)">
              <input
                value={formCurso.instructor_nombre}
                onChange={(e) => setFormCurso({ ...formCurso, instructor_nombre: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Usuario instructor (opcional)">
              <select
                value={formCurso.instructor_usuario}
                onChange={(e) => setFormCurso({ ...formCurso, instructor_usuario: e.target.value })}
              >
                <option value="">Sin vincular</option>
                {opciones.instructores.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.nombre}
                  </option>
                ))}
              </select>
            </Campo>
            <Campo etiqueta="Duración (horas)">
              <input
                type="number"
                min={1}
                value={formCurso.duracion_horas}
                onChange={(e) => setFormCurso({ ...formCurso, duracion_horas: e.target.value })}
                required
              />
            </Campo>
            <Campo etiqueta="Cupo máximo (vacío = ilimitado)">
              <input
                type="number"
                min={1}
                value={formCurso.cupo}
                onChange={(e) => setFormCurso({ ...formCurso, cupo: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Tarifa alumnos / general (vacío = gratuito)">
              <select
                value={formCurso.concepto}
                onChange={(e) => setFormCurso({ ...formCurso, concepto: e.target.value })}
              >
                <option value="">Gratuito</option>
                {opciones.conceptos.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.nombre} (${c.precio})
                  </option>
                ))}
              </select>
            </Campo>
            <Campo etiqueta="Tarifa externos (opcional)">
              <select
                value={formCurso.concepto_externo}
                onChange={(e) => setFormCurso({ ...formCurso, concepto_externo: e.target.value })}
              >
                <option value="">Igual que alumnos</option>
                {opciones.conceptos.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.nombre} (${c.precio})
                  </option>
                ))}
              </select>
            </Campo>
            <Campo etiqueta="Insignia Open Badges 3.0 (opcional)">
              <select
                value={formCurso.insignia}
                onChange={(e) => setFormCurso({ ...formCurso, insignia: e.target.value })}
              >
                <option value="">Sin insignia</option>
                {opciones.insignias.map((ins) => (
                  <option key={ins.id} value={ins.id}>
                    {ins.nombre}
                  </option>
                ))}
              </select>
            </Campo>
            <Campo etiqueta="Fecha de inicio (opcional)">
              <input
                type="date"
                value={formCurso.fecha_inicio}
                onChange={(e) => setFormCurso({ ...formCurso, fecha_inicio: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Fecha de fin (opcional)">
              <input
                type="date"
                value={formCurso.fecha_fin}
                onChange={(e) => setFormCurso({ ...formCurso, fecha_fin: e.target.value })}
              />
            </Campo>
          </div>
          <Campo etiqueta="Descripción">
            <textarea
              rows={2}
              value={formCurso.descripcion}
              onChange={(e) => setFormCurso({ ...formCurso, descripcion: e.target.value })}
            />
          </Campo>
          <Campo etiqueta="Objetivos">
            <textarea
              rows={2}
              value={formCurso.objetivos}
              onChange={(e) => setFormCurso({ ...formCurso, objetivos: e.target.value })}
            />
          </Campo>
          <div
            style={{ display: 'flex', gap: '1.5rem', flexWrap: 'wrap', marginBottom: '0.75rem' }}
          >
            <label>
              <input
                type="checkbox"
                checked={formCurso.requiere_proyecto}
                onChange={(e) =>
                  setFormCurso({ ...formCurso, requiere_proyecto: e.target.checked })
                }
              />{' '}
              Requiere entrega de proyecto
            </label>
            <label>
              <input
                type="checkbox"
                checked={formCurso.requiere_asistencia}
                onChange={(e) =>
                  setFormCurso({ ...formCurso, requiere_asistencia: e.target.checked })
                }
              />{' '}
              Requiere asistencia mínima (%)
            </label>
          </div>
          {formCurso.requiere_proyecto && (
            <Campo etiqueta="Instrucciones del proyecto">
              <textarea
                rows={2}
                value={formCurso.instrucciones_proyecto}
                onChange={(e) =>
                  setFormCurso({ ...formCurso, instrucciones_proyecto: e.target.value })
                }
              />
            </Campo>
          )}
          {formCurso.requiere_asistencia && (
            <Campo etiqueta="Asistencia mínima (%)">
              <input
                type="number"
                min={0}
                max={100}
                value={formCurso.asistencia_minima_pct}
                onChange={(e) =>
                  setFormCurso({ ...formCurso, asistencia_minima_pct: e.target.value })
                }
              />
            </Campo>
          )}
          <div style={{ display: 'flex', gap: '0.5rem' }}>
            <button className="btn" type="submit">
              Guardar
            </button>
            <button
              className="btn secundario"
              type="button"
              onClick={() => setMostrarFormCurso(false)}
            >
              Cancelar
            </button>
          </div>
        </form>
      )}

      {cargando ? (
        <p>Cargando cursos…</p>
      ) : cursos.length === 0 ? (
        <div className="bloque">
          <p className="vacio">
            El catálogo está vacío. Crea tu primer curso, taller o diplomado cuando definas tu
            oferta.
          </p>
        </div>
      ) : (
        <table className="tabla-responsiva" style={{ marginBottom: '1rem' }}>
          <thead>
            <tr>
              <th>Curso</th>
              <th>Tipo / Modalidad</th>
              <th>Costo</th>
              <th>Inscritos</th>
              <th>Estado</th>
              <th>Acciones</th>
            </tr>
          </thead>
          <tbody>
            {cursos.map((c) => (
              <tr key={c.id}>
                <td data-label="Curso">
                  <strong>{c.titulo}</strong>
                  <div className="ayuda">{c.clave}</div>
                </td>
                <td data-label="Tipo / Modalidad">
                  {c.tipo_texto} · {c.modalidad_texto}
                </td>
                <td data-label="Costo">{etiquetaCosto(c)}</td>
                <td data-label="Inscritos">
                  {c.inscritos}
                  {c.cupo !== null ? ` / ${c.cupo}` : ''}
                </td>
                <td data-label="Estado">
                  <span className={c.publicado ? 'etiqueta pagado' : 'etiqueta pendiente'}>
                    {c.publicado ? 'Publicado' : 'Borrador'}
                  </span>
                </td>
                <td data-label="Acciones">
                  <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
                    <button className="btn" type="button" onClick={() => abrirContenido(c.id)}>
                      Contenido y lecciones
                    </button>
                    {puedeManejar && (
                      <>
                        <button
                          className="btn secundario"
                          type="button"
                          onClick={() => abrirEditar(c)}
                        >
                          Editar
                        </button>
                        <button
                          className="btn secundario"
                          type="button"
                          onClick={() =>
                            setDuplicando({
                              curso: c,
                              clave: `${c.clave}-copia`,
                              titulo: `${c.titulo} (Copia)`,
                            })
                          }
                        >
                          Duplicar
                        </button>
                        <button
                          className="btn secundario"
                          type="button"
                          onClick={() => void togglePublicar(c)}
                        >
                          {c.publicado ? 'Ocultar' : 'Publicar'}
                        </button>
                      </>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {detalle && (
        <section ref={detalleRef} className="bloque" aria-label="Editor de temario y evaluaciones">
          <div className="encabezado-seccion">
            <div>
              <h2>Contenido de: {detalle.titulo}</h2>
              <p className="ayuda">
                {detalle.insignia_nombre
                  ? `Insignia vinculada: ${detalle.insignia_nombre}`
                  : 'Sin insignia vinculada'}
                {!puedeManejar && detalle.puede_editar
                  ? ' · Editando como instructor asignado'
                  : ''}
              </p>
            </div>
            <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
              <button className="btn" type="button" onClick={() => setMostrarVistaPreviaAula(true)}>
                Ver como alumno
              </button>
              <button
                className="btn secundario"
                type="button"
                onClick={() => {
                  setMostrarVistaPreviaAula(false)
                  setSeleccionId(null)
                }}
              >
                Cerrar
              </button>
            </div>
          </div>

          <h3>Módulos y lecciones</h3>
          {(detalle.modulos ?? []).length === 0 ? (
            <div className="guia-contenido-curso">
              <h4>Cómo cargar contenido en este curso</h4>
              <p className="ayuda">
                Este curso aún no tiene módulos ni materiales. Sigue estos pasos:
              </p>
              <ol>
                <li>Crea el primer módulo con el formulario «Agregar módulo» de abajo.</li>
                <li>
                  Agrega lecciones y adjunta archivos (PDF, PowerPoint, Word, Excel, imágenes, ZIP o
                  texto; máx. 5 MB c/u y 15 por lección).
                </li>
                <li>Revisa cómo se ve con «Ver como alumno» y publica el curso.</li>
              </ol>
            </div>
          ) : (
            (detalle.modulos ?? []).map((mod) => (
              <div
                key={mod.id}
                style={{
                  borderTop: '2px solid var(--borde)',
                  paddingTop: '0.75rem',
                  marginTop: '0.75rem',
                }}
              >
                <div className="encabezado-seccion">
                  <div>
                    <strong>
                      {mod.orden}. {mod.titulo}
                    </strong>
                    {mod.descripcion && <div className="ayuda">{mod.descripcion}</div>}
                  </div>
                  {puedeEditarDetalle && (
                    <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
                      <button
                        className="btn secundario"
                        type="button"
                        onClick={() => editarModulo(mod)}
                      >
                        Editar módulo
                      </button>
                      <button
                        className="btn secundario"
                        type="button"
                        onClick={() => {
                          setEditandoLeccionId(null)
                          setFormLeccion(LECCION_VACIA)
                          setColaArchivos([])
                          setVistaPreviaMd(false)
                          setModuloParaLeccion(mod.id)
                        }}
                      >
                        Agregar lección
                      </button>
                      <button
                        className="btn secundario"
                        type="button"
                        onClick={() => void borrarModulo(mod)}
                      >
                        Borrar módulo
                      </button>
                    </div>
                  )}
                </div>
                {mod.lecciones.map((lec) => {
                  const materialesLec = lec.materiales ?? []
                  return (
                    <div
                      key={lec.id}
                      style={{
                        borderLeft: '2px solid var(--borde)',
                        paddingLeft: '0.75rem',
                        margin: '0.5rem 0',
                      }}
                    >
                      <div className="encabezado-seccion">
                        <div>
                          <span>
                            {lec.orden}. {lec.titulo} ({lec.duracion_min} min)
                            {lec.obligatoria ? '' : ' · Opcional'}
                            {lec.con_pdf ? ` · PDF: ${lec.archivo_nombre}` : ''}
                          </span>
                          {materialesLec.length > 0 && (
                            <div className="lista-materiales-resumen">
                              {materialesLec.map((mat) => (
                                <span key={mat.id} className="etiqueta" title={mat.nombre_archivo}>
                                  {mat.tipo_texto}: {mat.titulo || mat.nombre_archivo} (
                                  {formatearTamano(mat.tamano)})
                                </span>
                              ))}
                            </div>
                          )}
                        </div>
                        {puedeEditarDetalle && (
                          <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
                            <button
                              className="btn secundario"
                              type="button"
                              onClick={() => editarLeccion(lec)}
                            >
                              Editar lección
                            </button>
                            {lec.con_pdf && (
                              <>
                                <button
                                  className="btn secundario"
                                  type="button"
                                  onClick={() => void bajarPdfLeccion(lec.id, lec.archivo_nombre)}
                                >
                                  Ver PDF
                                </button>
                                <button
                                  className="btn secundario"
                                  type="button"
                                  onClick={() => void quitarPdfLeccion(lec.id)}
                                >
                                  Quitar PDF
                                </button>
                              </>
                            )}
                            <label className="btn secundario" style={{ cursor: 'pointer' }}>
                              + Subir archivos
                              <input
                                type="file"
                                multiple
                                accept={FORMATOS_MATERIAL}
                                hidden
                                disabled={subiendoArchivos}
                                onChange={(e) => {
                                  const elegidos = Array.from(e.target.files ?? [])
                                  e.target.value = ''
                                  if (elegidos.length > 0) {
                                    void subirMaterialesLeccion(lec.id, elegidos)
                                  }
                                }}
                              />
                            </label>
                            <button
                              className="btn secundario"
                              type="button"
                              onClick={() => void borrarLeccion(lec.id)}
                            >
                              Borrar
                            </button>
                          </div>
                        )}
                      </div>
                    </div>
                  )
                })}
                {puedeEditarDetalle && moduloParaLeccion === mod.id && (
                  <form
                    onSubmit={(e) => void guardarLeccion(e, mod.id)}
                    style={{ marginTop: '0.5rem' }}
                  >
                    <h4>{editandoLeccionId ? 'Editar lección' : 'Nueva lección'}</h4>
                    <div
                      style={{
                        display: 'grid',
                        gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
                        gap: '0.5rem',
                      }}
                    >
                      <Campo etiqueta="Título de la lección">
                        <input
                          value={formLeccion.titulo}
                          onChange={(e) =>
                            setFormLeccion({ ...formLeccion, titulo: e.target.value })
                          }
                          required
                        />
                      </Campo>
                      <Campo etiqueta="Duración (min)">
                        <input
                          type="number"
                          min={1}
                          value={formLeccion.duracion_min}
                          onChange={(e) =>
                            setFormLeccion({ ...formLeccion, duracion_min: e.target.value })
                          }
                        />
                      </Campo>
                      <Campo etiqueta="Orden">
                        <input
                          type="number"
                          min={1}
                          value={formLeccion.orden}
                          onChange={(e) =>
                            setFormLeccion({ ...formLeccion, orden: e.target.value })
                          }
                        />
                      </Campo>
                    </div>
                    <div
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        marginTop: '0.4rem',
                      }}
                    >
                      <span className="ayuda">
                        Contenido en Markdown (#, **negrita**, *cursiva*, ```código```, listas,
                        enlaces https://).
                      </span>
                      <button
                        className="btn secundario"
                        type="button"
                        onClick={() => setVistaPreviaMd((v) => !v)}
                      >
                        {vistaPreviaMd ? 'Editar texto' : 'Vista previa'}
                      </button>
                    </div>
                    {vistaPreviaMd ? (
                      <div
                        style={{
                          padding: '0.75rem',
                          border: '2px solid var(--borde)',
                          background: '#fff',
                          margin: '0.4rem 0 0.75rem',
                        }}
                      >
                        {formLeccion.contenido.trim() ? (
                          <MarkdownSeguro texto={formLeccion.contenido} />
                        ) : (
                          <p className="vacio">Sin contenido para previsualizar.</p>
                        )}
                      </div>
                    ) : (
                      <Campo etiqueta="Contenido o guía">
                        <textarea
                          rows={4}
                          value={formLeccion.contenido}
                          onChange={(e) =>
                            setFormLeccion({ ...formLeccion, contenido: e.target.value })
                          }
                        />
                      </Campo>
                    )}
                    <Campo etiqueta="Enlace de video/clase (https://...)">
                      <input
                        value={formLeccion.video_url}
                        onChange={(e) =>
                          setFormLeccion({ ...formLeccion, video_url: e.target.value })
                        }
                      />
                    </Campo>
                    <Campo etiqueta="Enlace de recurso adicional (https://...)">
                      <input
                        value={formLeccion.enlace_url}
                        onChange={(e) =>
                          setFormLeccion({ ...formLeccion, enlace_url: e.target.value })
                        }
                      />
                    </Campo>

                    <div className="cola-archivos">
                      <div className="encabezado-seccion">
                        <div>
                          <strong>Archivos y materiales de la lección</strong>
                          <div className="ayuda">
                            PDF, PPTX, DOCX, XLSX, PNG, JPG, WEBP, ZIP, TXT o CSV (máx. 5 MB c/u,
                            hasta 15 por lección).
                          </div>
                        </div>
                        <label className="btn secundario" style={{ cursor: 'pointer' }}>
                          {subiendoArchivos ? 'Subiendo...' : 'Seleccionar archivos'}
                          <input
                            type="file"
                            multiple
                            accept={FORMATOS_MATERIAL}
                            hidden
                            disabled={subiendoArchivos}
                            onChange={(e) => {
                              const elegidos = Array.from(e.target.files ?? [])
                              e.target.value = ''
                              if (elegidos.length === 0) return
                              if (editandoLeccionId) {
                                void subirMaterialesLeccion(editandoLeccionId, elegidos)
                              } else {
                                setColaArchivos((prev) => [...prev, ...elegidos])
                              }
                            }}
                          />
                        </label>
                      </div>

                      {!editandoLeccionId && colaArchivos.length > 0 && (
                        <ul className="cola-archivos-lista">
                          {colaArchivos.map((arch, idx) => (
                            <li key={`${arch.name}-${idx}`} className="cola-archivos-item">
                              <span>
                                <strong>{arch.name}</strong> ({formatearTamano(arch.size)}) · se
                                subirá al guardar
                              </span>
                              <button
                                className="btn secundario"
                                type="button"
                                aria-label={`Quitar ${arch.name} de la cola`}
                                onClick={() =>
                                  setColaArchivos((prev) => prev.filter((_, i) => i !== idx))
                                }
                              >
                                Quitar
                              </button>
                            </li>
                          ))}
                        </ul>
                      )}

                      {editandoLeccionId &&
                        (() => {
                          const lecActual = mod.lecciones.find((l) => l.id === editandoLeccionId)
                          const mats = lecActual?.materiales ?? []
                          if (mats.length === 0) {
                            return (
                              <p className="ayuda" style={{ margin: 0 }}>
                                Sin archivos adjuntos todavía.
                              </p>
                            )
                          }
                          return (
                            <ul className="cola-archivos-lista">
                              {mats.map((mat) => (
                                <li key={mat.id} className="cola-archivos-item">
                                  <span>
                                    <span className="etiqueta">{mat.tipo_texto}</span>{' '}
                                    <strong>{mat.titulo || mat.nombre_archivo}</strong> (
                                    {formatearTamano(mat.tamano)})
                                  </span>
                                  <div style={{ display: 'flex', gap: '0.35rem' }}>
                                    <button
                                      className="btn secundario"
                                      type="button"
                                      onClick={() => void bajarMaterialLeccion(mat)}
                                    >
                                      Descargar
                                    </button>
                                    <button
                                      className="btn secundario"
                                      type="button"
                                      onClick={() => void quitarMaterialLeccion(mat.id)}
                                    >
                                      Eliminar
                                    </button>
                                  </div>
                                </li>
                              ))}
                            </ul>
                          )
                        })()}
                    </div>

                    <label style={{ display: 'block', marginBottom: '0.5rem' }}>
                      <input
                        type="checkbox"
                        checked={formLeccion.obligatoria}
                        onChange={(e) =>
                          setFormLeccion({ ...formLeccion, obligatoria: e.target.checked })
                        }
                      />{' '}
                      Lección obligatoria para acreditar
                    </label>
                    <div style={{ display: 'flex', gap: '0.5rem' }}>
                      <button className="btn" type="submit" disabled={subiendoArchivos}>
                        {editandoLeccionId ? 'Actualizar lección' : 'Guardar lección'}
                      </button>
                      <button
                        className="btn secundario"
                        type="button"
                        onClick={() => {
                          setModuloParaLeccion(null)
                          setEditandoLeccionId(null)
                          setVistaPreviaMd(false)
                          setColaArchivos([])
                          setFormLeccion(LECCION_VACIA)
                        }}
                      >
                        Cancelar
                      </button>
                    </div>
                  </form>
                )}
              </div>
            ))
          )}

          {puedeEditarDetalle && (
            <form onSubmit={guardarModulo} style={{ marginTop: '1rem' }}>
              <h4>{editandoModuloId ? 'Editar módulo' : 'Agregar módulo'}</h4>
              <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', alignItems: 'end' }}>
                <Campo etiqueta="Título">
                  <input
                    value={formModulo.titulo}
                    onChange={(e) => setFormModulo({ ...formModulo, titulo: e.target.value })}
                    required
                  />
                </Campo>
                <Campo etiqueta="Descripción (opcional)">
                  <input
                    value={formModulo.descripcion}
                    onChange={(e) => setFormModulo({ ...formModulo, descripcion: e.target.value })}
                  />
                </Campo>
                <Campo etiqueta="Orden">
                  <input
                    type="number"
                    min={1}
                    value={formModulo.orden}
                    onChange={(e) => setFormModulo({ ...formModulo, orden: e.target.value })}
                  />
                </Campo>
                <button className="btn" type="submit">
                  {editandoModuloId ? 'Guardar módulo' : 'Agregar módulo'}
                </button>
                {editandoModuloId && (
                  <button
                    className="btn secundario"
                    type="button"
                    onClick={() => {
                      setEditandoModuloId(null)
                      setFormModulo({ titulo: '', descripcion: '', orden: '1' })
                    }}
                  >
                    Cancelar
                  </button>
                )}
              </div>
            </form>
          )}

          <h3 style={{ marginTop: '1.5rem' }}>Evaluaciones autocalificables</h3>
          {(detalle.evaluaciones ?? []).length === 0 ? (
            <p className="vacio">Sin evaluaciones todavía.</p>
          ) : (
            (detalle.evaluaciones ?? []).map((ev) => (
              <div
                key={ev.id}
                style={{
                  borderTop: '2px solid var(--borde)',
                  paddingTop: '0.75rem',
                  marginTop: '0.75rem',
                }}
              >
                <div className="encabezado-seccion">
                  <div>
                    <strong>
                      {ev.titulo} (mín. {ev.calificacion_minima}% · {ev.intentos_maximos} intentos)
                    </strong>{' '}
                    {!ev.activa && <span className="etiqueta cancelado">Inactiva</span>}
                    {ev.instrucciones && <div className="ayuda">{ev.instrucciones}</div>}
                  </div>
                  {puedeEditarDetalle && (
                    <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
                      <button
                        className="btn secundario"
                        type="button"
                        onClick={() => editarEvaluacion(ev)}
                      >
                        Editar evaluación
                      </button>
                      <button
                        className="btn secundario"
                        type="button"
                        onClick={() => {
                          setEditandoPreguntaId(null)
                          setFormPregunta(PREGUNTA_VACIA)
                          setEvalParaPregunta(ev.id)
                        }}
                      >
                        Agregar pregunta
                      </button>
                      <button
                        className="btn secundario"
                        type="button"
                        onClick={() => void borrarEvaluacion(ev)}
                      >
                        Borrar evaluación
                      </button>
                    </div>
                  )}
                </div>
                {ev.preguntas.map((p) => (
                  <div key={p.id} style={{ margin: '0.4rem 0' }}>
                    <span>
                      {p.orden}. {p.enunciado} ({p.opciones.length} opciones, correcta: índice{' '}
                      {p.correcta}){p.explicacion ? ' · Con explicación' : ''}
                    </span>{' '}
                    {puedeEditarDetalle && (
                      <>
                        <button
                          className="btn secundario"
                          type="button"
                          onClick={() => editarPregunta(p)}
                        >
                          Editar
                        </button>{' '}
                        <button
                          className="btn secundario"
                          type="button"
                          onClick={() => void borrarPregunta(p.id)}
                        >
                          Quitar
                        </button>
                      </>
                    )}
                  </div>
                ))}
                {puedeEditarDetalle && evalParaPregunta === ev.id && (
                  <form
                    onSubmit={(e) => void guardarPregunta(e, ev.id)}
                    style={{ marginTop: '0.5rem' }}
                  >
                    <h4>{editandoPreguntaId ? 'Editar pregunta' : 'Nueva pregunta'}</h4>
                    <Campo etiqueta="Pregunta">
                      <input
                        value={formPregunta.enunciado}
                        onChange={(e) =>
                          setFormPregunta({ ...formPregunta, enunciado: e.target.value })
                        }
                        required
                      />
                    </Campo>
                    <Campo etiqueta="Opciones (una por línea, entre 2 y 6)">
                      <textarea
                        rows={3}
                        value={formPregunta.opcionesTexto}
                        onChange={(e) =>
                          setFormPregunta({ ...formPregunta, opcionesTexto: e.target.value })
                        }
                        required
                      />
                    </Campo>
                    <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
                      <Campo etiqueta="Índice de la opción correcta (0 = primera)">
                        <input
                          type="number"
                          min={0}
                          max={5}
                          value={formPregunta.correcta}
                          onChange={(e) =>
                            setFormPregunta({ ...formPregunta, correcta: e.target.value })
                          }
                          required
                        />
                      </Campo>
                      <Campo etiqueta="Orden">
                        <input
                          type="number"
                          min={1}
                          value={formPregunta.orden}
                          onChange={(e) =>
                            setFormPregunta({ ...formPregunta, orden: e.target.value })
                          }
                        />
                      </Campo>
                    </div>
                    <Campo
                      etiqueta="Explicación al concluir o aprobar (opcional)"
                      ayuda="Solo se revela al participante cuando aprueba o agota sus intentos."
                    >
                      <textarea
                        rows={2}
                        value={formPregunta.explicacion}
                        onChange={(e) =>
                          setFormPregunta({ ...formPregunta, explicacion: e.target.value })
                        }
                      />
                    </Campo>
                    <div style={{ display: 'flex', gap: '0.5rem' }}>
                      <button className="btn" type="submit">
                        {editandoPreguntaId ? 'Actualizar pregunta' : 'Guardar pregunta'}
                      </button>
                      <button
                        className="btn secundario"
                        type="button"
                        onClick={() => {
                          setEvalParaPregunta(null)
                          setEditandoPreguntaId(null)
                          setFormPregunta(PREGUNTA_VACIA)
                        }}
                      >
                        Cancelar
                      </button>
                    </div>
                  </form>
                )}
              </div>
            ))
          )}

          {puedeEditarDetalle && (
            <form onSubmit={guardarEvaluacion} style={{ marginTop: '1rem' }}>
              <h4>{editandoEvalId ? 'Editar evaluación' : 'Agregar evaluación'}</h4>
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
                  gap: '0.5rem',
                }}
              >
                <Campo etiqueta="Título">
                  <input
                    value={formEval.titulo}
                    onChange={(e) => setFormEval({ ...formEval, titulo: e.target.value })}
                    required
                  />
                </Campo>
                <Campo etiqueta="Módulo asociado (opcional)">
                  <select
                    value={formEval.modulo}
                    onChange={(e) => setFormEval({ ...formEval, modulo: e.target.value })}
                  >
                    <option value="">Evaluación general</option>
                    {(detalle.modulos ?? []).map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.orden}. {m.titulo}
                      </option>
                    ))}
                  </select>
                </Campo>
                <Campo etiqueta="Mínimo %">
                  <input
                    type="number"
                    min={1}
                    max={100}
                    value={formEval.calificacion_minima}
                    onChange={(e) =>
                      setFormEval({ ...formEval, calificacion_minima: e.target.value })
                    }
                  />
                </Campo>
                <Campo etiqueta="Intentos">
                  <input
                    type="number"
                    min={1}
                    max={20}
                    value={formEval.intentos_maximos}
                    onChange={(e) => setFormEval({ ...formEval, intentos_maximos: e.target.value })}
                  />
                </Campo>
                <Campo etiqueta="Orden">
                  <input
                    type="number"
                    min={1}
                    value={formEval.orden}
                    onChange={(e) => setFormEval({ ...formEval, orden: e.target.value })}
                  />
                </Campo>
              </div>
              <Campo etiqueta="Instrucciones (opcional)">
                <textarea
                  rows={2}
                  value={formEval.instrucciones}
                  onChange={(e) => setFormEval({ ...formEval, instrucciones: e.target.value })}
                />
              </Campo>
              <div style={{ display: 'flex', gap: '1rem', alignItems: 'center', flexWrap: 'wrap' }}>
                <label>
                  <input
                    type="checkbox"
                    checked={formEval.activa}
                    onChange={(e) => setFormEval({ ...formEval, activa: e.target.checked })}
                  />{' '}
                  Evaluación activa
                </label>
                <button className="btn" type="submit">
                  {editandoEvalId ? 'Guardar evaluación' : 'Crear evaluación'}
                </button>
                {editandoEvalId && (
                  <button
                    className="btn secundario"
                    type="button"
                    onClick={() => {
                      setEditandoEvalId(null)
                      setFormEval(EVAL_VACIA)
                    }}
                  >
                    Cancelar
                  </button>
                )}
              </div>
            </form>
          )}

          <PanelCursoGestion
            curso={detalle}
            puedeEditar={puedeEditarDetalle}
            onAviso={setAviso}
            onError={setError}
            onRecargar={() => cargarDetalle(detalle.id)}
          />
        </section>
      )}

      {mostrarVistaPreviaAula && detalle && (
        <VistaPreviaAulaCurso curso={detalle} onCerrar={() => setMostrarVistaPreviaAula(false)} />
      )}
    </>
  )
}

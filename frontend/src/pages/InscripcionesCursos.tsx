import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, api } from '../api/client'
import type { CursoAdmin, InscripcionCursoAdmin, Pagina, ResumenCursos } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Campo } from '../components/administracion/Formulario'
import { manejaCursos } from '../modulos'

const esUrlSegura = (url: string) => {
  try {
    const parsed = new URL(url)
    return parsed.protocol === 'http:' || parsed.protocol === 'https:'
  } catch {
    return false
  }
}

const CLASE_ESTADO: Record<string, string> = {
  pendiente_pago: 'etiqueta pendiente',
  activa: 'etiqueta',
  completada: 'etiqueta pagado',
  cancelada: 'etiqueta cancelado',
}

function descargarBlob(blob: Blob, nombre: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = nombre
  a.click()
  URL.revokeObjectURL(url)
}

interface ResultadoMasivo {
  inscritos: number
  ya_inscritos: number
  errores: { matricula: string; motivo: string }[]
}

/** Seguimiento de inscripciones, asistencia exacta, revisión de proyectos, lote, constancias y Excel. */
export default function InscripcionesCursos() {
  const { perfil } = useAuth()
  const puedeManejar = perfil ? manejaCursos(perfil) : false

  const [resumen, setResumen] = useState<ResumenCursos | null>(null)
  const [cursos, setCursos] = useState<CursoAdmin[]>([])
  const [items, setItems] = useState<InscripcionCursoAdmin[]>([])
  const [filtroCurso, setFiltroCurso] = useState('')
  const [filtroEstado, setFiltroEstado] = useState('')
  const [filtroTipo, setFiltroTipo] = useState('')
  const [filtroEntrega, setFiltroEntrega] = useState('')
  const [busqueda, setBusqueda] = useState('')

  const [pagina, setPagina] = useState(1)
  const [total, setTotal] = useState(0)
  const [haySiguiente, setHaySiguiente] = useState(false)
  const [hayAnterior, setHayAnterior] = useState(false)

  const [modoAlta, setModoAlta] = useState<'individual' | 'masivo'>('individual')
  const [cursoAlta, setCursoAlta] = useState('')
  const [matriculaAlta, setMatriculaAlta] = useState('')
  const [matriculasLote, setMatriculasLote] = useState('')
  const [resultadoLote, setResultadoLote] = useState<ResultadoMasivo | null>(null)

  const [asistenciasEdit, setAsistenciasEdit] = useState<Record<number, string>>({})
  const [revision, setRevision] = useState<{
    ins: InscripcionCursoAdmin
    estado: 'aprobada' | 'observaciones'
    retroalimentacion: string
  } | null>(null)
  const [cancelacion, setCancelacion] = useState<{
    ins: InscripcionCursoAdmin
    motivo: string
  } | null>(null)
  const [codigoGenerado, setCodigoGenerado] = useState<{
    correo: string
    codigo: string
    vence: string
  } | null>(null)

  const [cargando, setCargando] = useState(true)
  const [aviso, setAviso] = useState('')
  const [error, setError] = useState('')

  const construirFiltros = useCallback(
    (incluirPagina: boolean) => {
      const qs = new URLSearchParams()
      if (filtroCurso) qs.set('curso', filtroCurso)
      if (filtroEstado) qs.set('estado', filtroEstado)
      if (filtroTipo) qs.set('tipo', filtroTipo)
      if (filtroEntrega) qs.set('entrega', filtroEntrega)
      if (busqueda.trim()) qs.set('q', busqueda.trim())
      if (incluirPagina && pagina > 1) qs.set('page', String(pagina))
      return qs.toString()
    },
    [filtroCurso, filtroEstado, filtroTipo, filtroEntrega, busqueda, pagina],
  )

  const cargar = useCallback(async () => {
    setCargando(true)
    setError('')
    try {
      const qStr = construirFiltros(true)
      const [res, listaCursos, pag] = await Promise.all([
        api.get<ResumenCursos>('/cursos/resumen/'),
        api.get<CursoAdmin[]>('/cursos/catalogo/'),
        api.get<Pagina<InscripcionCursoAdmin>>(`/cursos/inscripciones/${qStr ? `?${qStr}` : ''}`),
      ])
      setResumen(res)
      setCursos(listaCursos)
      setItems(pag.results)
      setTotal(pag.count)
      setHaySiguiente(Boolean(pag.next))
      setHayAnterior(Boolean(pag.previous))
      setAsistenciasEdit({})
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'No se pudieron cargar las inscripciones.')
    } finally {
      setCargando(false)
    }
  }, [construirFiltros])

  useEffect(() => {
    void cargar()
  }, [cargar])

  const cambiarFiltro = (setter: (v: string) => void, valor: string) => {
    setter(valor)
    setPagina(1)
  }

  const inscribirManual = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setAviso('')
    try {
      await api.post('/cursos/inscripciones/', {
        curso: Number(cursoAlta),
        matricula: matriculaAlta.trim(),
      })
      setMatriculaAlta('')
      setAviso('Alumno inscrito.')
      await cargar()
    } catch (err) {
      setError(
        err instanceof ApiError
          ? (Object.values(err.campos())[0] ?? err.message)
          : 'No se pudo inscribir al alumno.',
      )
    }
  }

  const inscribirLote = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setAviso('')
    setResultadoLote(null)
    try {
      const res = await api.post<ResultadoMasivo>('/cursos/inscripciones/inscribir-masivo/', {
        curso: Number(cursoAlta),
        matriculas: matriculasLote,
      })
      setResultadoLote(res)
      setMatriculasLote('')
      setAviso(`Lote procesado: ${res.inscritos} inscritos, ${res.ya_inscritos} ya estaban.`)
      await cargar()
    } catch (err) {
      setError(
        err instanceof ApiError
          ? (Object.values(err.campos())[0] ?? err.message)
          : 'No se pudo procesar la inscripción masiva.',
      )
    }
  }

  const liberarVencidas = async () => {
    setError('')
    setAviso('')
    try {
      const cuerpo = filtroCurso ? { curso: Number(filtroCurso) } : {}
      const res = await api.post<{ liberadas: number }>(
        '/cursos/inscripciones/liberar-vencidas/',
        cuerpo,
      )
      setAviso(
        res.liberadas > 0
          ? `Se liberaron ${res.liberadas} inscripción(es) con ficha vencida.`
          : 'No había inscripciones con ficha vencida para liberar.',
      )
      await cargar()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudieron liberar fichas vencidas.')
    }
  }

  const generarCodigoExterno = async (ins: InscripcionCursoAdmin) => {
    setError('')
    setAviso('')
    try {
      const res = await api.post<{ codigo: string; correo: string; vence: string }>(
        `/cursos/inscripciones/${ins.id}/codigo-externo/`,
        {},
      )
      setCodigoGenerado(res)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo generar el código de acceso.')
    }
  }

  const guardarAsistencia = async (ins: InscripcionCursoAdmin) => {
    const raw = asistenciasEdit[ins.id] ?? String(ins.asistencia_pct)
    const num = Math.max(0, Math.min(100, Number(raw)))
    if (Number.isNaN(num)) {
      setError('Escribe un porcentaje válido entre 0 y 100.')
      return
    }
    setError('')
    try {
      await api.post(`/cursos/inscripciones/${ins.id}/asistencia/`, {
        asistencia_pct: Math.round(num),
      })
      setAviso(`Asistencia actualizada para ${ins.folio}.`)
      await cargar()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo guardar la asistencia.')
    }
  }

  const guardarRevision = async (e: FormEvent) => {
    e.preventDefault()
    if (!revision) return
    setError('')
    try {
      await api.post(`/cursos/inscripciones/${revision.ins.id}/revisar-entrega/`, {
        estado: revision.estado,
        retroalimentacion: revision.retroalimentacion.trim(),
      })
      setAviso(`Revisión guardada para ${revision.ins.folio}.`)
      setRevision(null)
      await cargar()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo guardar la revisión.')
    }
  }

  const concluir = async (ins: InscripcionCursoAdmin) => {
    setError('')
    try {
      await api.post(`/cursos/inscripciones/${ins.id}/completar/`, {})
      setAviso(`Inscripción ${ins.folio} concluida.`)
      await cargar()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo concluir la inscripción.')
    }
  }

  const emitirBadge = async (ins: InscripcionCursoAdmin) => {
    setError('')
    try {
      await api.post(`/cursos/inscripciones/${ins.id}/emitir-badge/`, {})
      setAviso(`Insignia emitida para ${ins.folio}.`)
      await cargar()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo emitir la insignia.')
    }
  }

  const confirmarCancelar = async (e: FormEvent) => {
    e.preventDefault()
    if (!cancelacion) return
    setError('')
    try {
      await api.post(`/cursos/inscripciones/${cancelacion.ins.id}/cancelar/`, {
        motivo: cancelacion.motivo.trim() || 'Cancelada por coordinación.',
      })
      setAviso(`Inscripción ${cancelacion.ins.folio} cancelada.`)
      setCancelacion(null)
      await cargar()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo cancelar.')
    }
  }

  const bajarConstancia = async (ins: InscripcionCursoAdmin) => {
    try {
      descargarBlob(
        await api.blob(`/cursos/inscripciones/${ins.id}/constancia.pdf`),
        `${ins.folio}.pdf`,
      )
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo descargar la constancia.')
    }
  }

  const bajarEntrega = async (ins: InscripcionCursoAdmin) => {
    try {
      descargarBlob(
        await api.blob(`/cursos/inscripciones/${ins.id}/entrega-pdf/`),
        ins.entrega?.archivo_nombre || `entrega-${ins.folio}.pdf`,
      )
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo descargar la entrega.')
    }
  }

  const bajarExcel = async () => {
    try {
      const qStr = construirFiltros(false)
      descargarBlob(
        await api.blob(`/cursos/inscripciones/excel/${qStr ? `?${qStr}` : ''}`),
        'inscripciones-cursos.xlsx',
      )
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo descargar el Excel.')
    }
  }

  return (
    <>
      <div className="encabezado-seccion">
        <div>
          <h1>Inscritos y revisiones</h1>
          <p className="ayuda">
            Seguimiento de avance, pagos, proyectos finales, constancias QR e insignias.
          </p>
        </div>
        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
          <Link className="btn secundario" to="/gestion-cursos">
            Catálogo de cursos
          </Link>
          {puedeManejar && (
            <button className="btn secundario" type="button" onClick={() => void liberarVencidas()}>
              Liberar fichas vencidas
            </button>
          )}
          <button className="btn secundario" type="button" onClick={() => void bajarExcel()}>
            Descargar Excel
          </button>
        </div>
      </div>

      {resumen && (
        <div className="cifras" style={{ marginBottom: '1rem' }}>
          <div className="cifra">
            <strong>{resumen.inscripciones_activas}</strong>
            <span>en curso</span>
          </div>
          <div className="cifra">
            <strong>{resumen.pendientes_pago}</strong>
            <span>pendientes de pago</span>
          </div>
          <div className={resumen.entregas_por_revisar > 0 ? 'cifra alerta' : 'cifra'}>
            <strong>{resumen.entregas_por_revisar}</strong>
            <span>entregas por revisar</span>
          </div>
          <div className="cifra">
            <strong>{resumen.completadas}</strong>
            <span>completadas</span>
          </div>
        </div>
      )}

      {codigoGenerado && (
        <div className="aviso" role="status" style={{ marginBottom: '1rem' }}>
          <div className="encabezado-seccion">
            <div>
              <strong>Código temporal para {codigoGenerado.correo}:</strong>{' '}
              <code>{codigoGenerado.codigo}</code> (vigente 24 h)
            </div>
            <div style={{ display: 'flex', gap: '0.4rem' }}>
              <button
                className="btn secundario"
                type="button"
                onClick={() => void navigator.clipboard?.writeText(codigoGenerado.codigo)}
              >
                Copiar
              </button>
              <button
                className="btn secundario"
                type="button"
                onClick={() => setCodigoGenerado(null)}
              >
                Cerrar
              </button>
            </div>
          </div>
        </div>
      )}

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

      {puedeManejar && cursos.length > 0 && (
        <section className="bloque" style={{ marginBottom: '1rem' }}>
          <div className="encabezado-seccion">
            <h2>
              {modoAlta === 'individual' ? 'Inscripción manual de alumno' : 'Inscripción masiva'}
            </h2>
            <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
              <button
                className={modoAlta === 'individual' ? 'btn' : 'btn secundario'}
                type="button"
                onClick={() => {
                  setModoAlta('individual')
                  setResultadoLote(null)
                }}
              >
                Individual
              </button>
              <button
                className={modoAlta === 'masivo' ? 'btn' : 'btn secundario'}
                type="button"
                onClick={() => setModoAlta('masivo')}
              >
                Inscripción masiva
              </button>
            </div>
          </div>

          {modoAlta === 'individual' ? (
            <form onSubmit={inscribirManual}>
              <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap', alignItems: 'end' }}>
                <Campo etiqueta="Curso">
                  <select value={cursoAlta} onChange={(e) => setCursoAlta(e.target.value)} required>
                    <option value="">Selecciona curso</option>
                    {cursos.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.titulo}
                      </option>
                    ))}
                  </select>
                </Campo>
                <Campo etiqueta="Matrícula">
                  <input
                    value={matriculaAlta}
                    onChange={(e) => setMatriculaAlta(e.target.value)}
                    required
                  />
                </Campo>
                <button className="btn" type="submit">
                  Inscribir
                </button>
              </div>
            </form>
          ) : (
            <form onSubmit={inscribirLote}>
              <Campo etiqueta="Curso">
                <select value={cursoAlta} onChange={(e) => setCursoAlta(e.target.value)} required>
                  <option value="">Selecciona curso</option>
                  {cursos.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.titulo}
                    </option>
                  ))}
                </select>
              </Campo>
              <Campo
                etiqueta="Matrículas (una por línea o separadas por coma)"
                ayuda="Si alguna matrícula ya está inscrita o no existe, el resto continúa."
              >
                <textarea
                  rows={3}
                  value={matriculasLote}
                  onChange={(e) => setMatriculasLote(e.target.value)}
                  required
                />
              </Campo>
              <button className="btn" type="submit">
                Inscribir lote
              </button>
              {resultadoLote && (
                <div className="aviso" style={{ marginTop: '0.75rem' }}>
                  <strong>
                    Inscritos: {resultadoLote.inscritos} · Ya inscritos:{' '}
                    {resultadoLote.ya_inscritos}
                  </strong>
                  {resultadoLote.errores.length > 0 && (
                    <ul style={{ margin: '0.4rem 0 0', paddingLeft: '1.2rem' }}>
                      {resultadoLote.errores.map((er) => (
                        <li key={`${er.matricula}-${er.motivo}`}>
                          {er.matricula}: {er.motivo}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </form>
          )}
        </section>
      )}

      <div className="bloque" style={{ marginBottom: '1rem' }}>
        <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
          <Campo etiqueta="Buscar">
            <input
              value={busqueda}
              onChange={(e) => cambiarFiltro(setBusqueda, e.target.value)}
              placeholder="Nombre, matrícula o código"
            />
          </Campo>
          <Campo etiqueta="Curso">
            <select
              value={filtroCurso}
              onChange={(e) => cambiarFiltro(setFiltroCurso, e.target.value)}
            >
              <option value="">Todos</option>
              {cursos.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.titulo}
                </option>
              ))}
            </select>
          </Campo>
          <Campo etiqueta="Origen">
            <select
              value={filtroTipo}
              onChange={(e) => cambiarFiltro(setFiltroTipo, e.target.value)}
            >
              <option value="">Todos</option>
              <option value="alumno">Alumnos</option>
              <option value="externo">Externos</option>
            </select>
          </Campo>
          <Campo etiqueta="Estado">
            <select
              value={filtroEstado}
              onChange={(e) => cambiarFiltro(setFiltroEstado, e.target.value)}
            >
              <option value="">Todos</option>
              <option value="pendiente_pago">Pendiente de pago</option>
              <option value="activa">Activa</option>
              <option value="completada">Completada</option>
              <option value="cancelada">Cancelada</option>
            </select>
          </Campo>
          <Campo etiqueta="Entregas">
            <select
              value={filtroEntrega}
              onChange={(e) => cambiarFiltro(setFiltroEntrega, e.target.value)}
            >
              <option value="">Todas</option>
              <option value="por_revisar">Por revisar</option>
              <option value="con_entrega">Con entrega</option>
            </select>
          </Campo>
        </div>
      </div>

      {cancelacion && (
        <form onSubmit={confirmarCancelar} className="bloque" style={{ marginBottom: '1rem' }}>
          <h2>Cancelar inscripción: {cancelacion.ins.folio}</h2>
          <p className="ayuda">
            {cancelacion.ins.participante_nombre} · {cancelacion.ins.curso_titulo}
          </p>
          <Campo etiqueta="Motivo de cancelación">
            <input
              value={cancelacion.motivo}
              onChange={(e) => setCancelacion({ ...cancelacion, motivo: e.target.value })}
              maxLength={300}
              required
            />
          </Campo>
          <div style={{ display: 'flex', gap: '0.5rem' }}>
            <button className="btn" type="submit">
              Confirmar cancelación
            </button>
            <button className="btn secundario" type="button" onClick={() => setCancelacion(null)}>
              Volver
            </button>
          </div>
        </form>
      )}

      {revision && (
        <form onSubmit={guardarRevision} className="bloque" style={{ marginBottom: '1rem' }}>
          <h2>Revisar entrega: {revision.ins.folio}</h2>
          <p className="ayuda">
            {revision.ins.participante_nombre} · {revision.ins.curso_titulo}
          </p>
          {revision.ins.entrega?.nota && (
            <div className="aviso" style={{ marginBottom: '0.75rem' }}>
              <strong>Nota del participante:</strong> {revision.ins.entrega.nota}
            </div>
          )}
          {revision.ins.entrega?.url_entrega && esUrlSegura(revision.ins.entrega.url_entrega) && (
            <p>
              <a href={revision.ins.entrega.url_entrega} target="_blank" rel="noopener noreferrer">
                Abrir enlace entregado
              </a>
            </p>
          )}
          {revision.ins.entrega?.con_pdf && (
            <button
              className="btn secundario"
              type="button"
              onClick={() => void bajarEntrega(revision.ins)}
            >
              Descargar PDF ({revision.ins.entrega.archivo_nombre})
            </button>
          )}
          <Campo etiqueta="Dictamen">
            <select
              value={revision.estado}
              onChange={(e) =>
                setRevision({
                  ...revision,
                  estado: e.target.value as 'aprobada' | 'observaciones',
                })
              }
            >
              <option value="aprobada">Aprobada</option>
              <option value="observaciones">Con observaciones</option>
            </select>
          </Campo>
          <Campo etiqueta="Retroalimentación">
            <textarea
              rows={3}
              value={revision.retroalimentacion}
              onChange={(e) => setRevision({ ...revision, retroalimentacion: e.target.value })}
            />
          </Campo>
          <div style={{ display: 'flex', gap: '0.5rem' }}>
            <button className="btn" type="submit">
              Guardar dictamen
            </button>
            <button className="btn secundario" type="button" onClick={() => setRevision(null)}>
              Cancelar
            </button>
          </div>
        </form>
      )}

      {cargando ? (
        <p>Cargando inscripciones…</p>
      ) : items.length === 0 ? (
        <div className="bloque">
          <p className="vacio">No hay inscripciones registradas con esos filtros.</p>
        </div>
      ) : (
        <>
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Folio / Participante</th>
                <th>Curso</th>
                <th>Avance</th>
                <th>Estado</th>
                <th>Acciones</th>
              </tr>
            </thead>
            <tbody>
              {items.map((ins) => {
                const puedeEditarIns = Boolean(puedeManejar || ins.puede_editar)
                const asistValor = asistenciasEdit[ins.id] ?? String(ins.asistencia_pct)
                return (
                  <tr key={ins.id}>
                    <td data-label="Folio / Participante">
                      <strong>{ins.folio}</strong> · {ins.participante_nombre}
                      <div className="ayuda">
                        {ins.tipo_participante === 'alumno'
                          ? `Alumno (${ins.matricula})`
                          : `Externo (${ins.participante_correo})`}
                      </div>
                    </td>
                    <td data-label="Curso">{ins.curso_titulo}</td>
                    <td data-label="Avance">
                      {ins.progreso.porcentaje_lecciones}% lecciones
                      {ins.progreso.evaluaciones_totales > 0
                        ? ` · ${ins.progreso.evaluaciones_aprobadas}/${ins.progreso.evaluaciones_totales} exámenes`
                        : ''}
                      {ins.entrega ? ` · Proyecto: ${ins.entrega.estado_texto}` : ''}
                    </td>
                    <td data-label="Estado">
                      <span className={CLASE_ESTADO[ins.estado] ?? 'etiqueta'}>
                        {ins.estado_texto}
                      </span>{' '}
                      {ins.ficha_vencida && (
                        <span className="etiqueta cancelado">Ficha vencida</span>
                      )}
                      {ins.ficha_referencia && ins.estado === 'pendiente_pago' && (
                        <div className="ayuda">Ficha {ins.ficha_referencia}</div>
                      )}
                    </td>
                    <td data-label="Acciones">
                      <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
                        {puedeEditarIns && ins.entrega && (
                          <button
                            className="btn secundario"
                            type="button"
                            onClick={() =>
                              setRevision({
                                ins,
                                estado: 'aprobada',
                                retroalimentacion: ins.entrega?.retroalimentacion ?? '',
                              })
                            }
                          >
                            Revisar proyecto
                          </button>
                        )}
                        {puedeEditarIns && ins.estado === 'activa' && (
                          <>
                            <input
                              type="number"
                              min={0}
                              max={100}
                              aria-label={`Asistencia de ${ins.folio}`}
                              value={asistValor}
                              onChange={(e) =>
                                setAsistenciasEdit((prev) => ({
                                  ...prev,
                                  [ins.id]: e.target.value,
                                }))
                              }
                              style={{ width: '4.5rem' }}
                            />
                            <button
                              className="btn secundario"
                              type="button"
                              onClick={() => void guardarAsistencia(ins)}
                            >
                              Guardar %
                            </button>
                            <button
                              className="btn"
                              type="button"
                              onClick={() => void concluir(ins)}
                            >
                              Concluir
                            </button>
                          </>
                        )}
                        {puedeManejar && ins.tipo_participante === 'externo' && (
                          <button
                            className="btn secundario"
                            type="button"
                            onClick={() => void generarCodigoExterno(ins)}
                          >
                            Código de acceso
                          </button>
                        )}
                        {ins.estado === 'completada' && (
                          <>
                            <button
                              className="btn secundario"
                              type="button"
                              onClick={() => void bajarConstancia(ins)}
                            >
                              Constancia PDF
                            </button>
                            <Link className="btn secundario" to={`/constancia-curso/${ins.codigo}`}>
                              QR
                            </Link>
                          </>
                        )}
                        {puedeManejar &&
                          ins.estado === 'completada' &&
                          ins.curso_tiene_insignia &&
                          !ins.badge_codigo && (
                            <button
                              className="btn"
                              type="button"
                              onClick={() => void emitirBadge(ins)}
                            >
                              Emitir insignia
                            </button>
                          )}
                        {ins.badge_codigo && (
                          <Link className="btn secundario" to={`/insignia/${ins.badge_codigo}`}>
                            Insignia
                          </Link>
                        )}
                        {puedeManejar &&
                          ins.estado !== 'cancelada' &&
                          ins.estado !== 'completada' && (
                            <button
                              className="btn secundario"
                              type="button"
                              onClick={() =>
                                setCancelacion({ ins, motivo: 'Cancelada por coordinación.' })
                              }
                            >
                              Cancelar
                            </button>
                          )}
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>

          <div
            className="encabezado-seccion"
            style={{ marginTop: '0.75rem', alignItems: 'center' }}
          >
            <span className="ayuda">
              Página {pagina} · {total} registro(s) en total
            </span>
            <div style={{ display: 'flex', gap: '0.5rem' }}>
              <button
                className="btn secundario"
                type="button"
                disabled={!hayAnterior}
                onClick={() => setPagina((p) => Math.max(1, p - 1))}
              >
                ← Anterior
              </button>
              <button
                className="btn secundario"
                type="button"
                disabled={!haySiguiente}
                onClick={() => setPagina((p) => p + 1)}
              >
                Siguiente →
              </button>
            </div>
          </div>
        </>
      )}
    </>
  )
}

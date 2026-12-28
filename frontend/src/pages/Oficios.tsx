import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import { guardarArchivo } from '../api/reportes'
import type {
  EstadoOficio,
  Oficio,
  OpcionesOficios,
  Pagina,
  ResumenOficios,
  SerieOficio,
  TipoOficio,
} from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Campo } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import Paginacion from '../components/Paginacion'
import { manejaOficios } from '../modulos'
import { comoCampo, soloDia } from '../utils/fecha'

const ETIQUETA_ESTADO: Record<EstadoOficio, string> = {
  borrador: 'Borrador',
  emitido: 'Emitido',
  enviado: 'Enviado',
  respondido: 'Respondido',
  cancelado: 'Cancelado',
}

const CLASE_ESTADO: Record<EstadoOficio, string> = {
  borrador: 'etiqueta beca',
  emitido: 'etiqueta pendiente',
  enviado: 'etiqueta pendiente',
  respondido: 'etiqueta pagado',
  cancelado: 'etiqueta cancelado',
}

const FILTROS_ESTADO: [string, string][] = [
  ['', 'Todos'],
  ['emitido', 'Emitidos'],
  ['enviado', 'Enviados'],
  ['respondido', 'Respondidos'],
  ['cancelado', 'Cancelados'],
]

const hoy = comoCampo()

export default function Oficios() {
  const { perfil } = useAuth()
  const gestiona = Boolean(perfil && manejaOficios(perfil))
  const [params, setParams] = useSearchParams()
  const [pagina, setPagina] = useState(1)
  const [lista, setLista] = useState<Pagina<Oficio> | null>(null)
  const [resumen, setResumen] = useState<ResumenOficios | null>(null)
  const [opciones, setOpciones] = useState<OpcionesOficios | null>(null)
  const [todasSeries, setTodasSeries] = useState<SerieOficio[]>([])
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')

  const [filtroQ, setFiltroQ] = useState('')
  const [filtroTipo, setFiltroTipo] = useState('')
  const [filtroEstado, setFiltroEstado] = useState('')
  const [filtroSerie, setFiltroSerie] = useState('')

  const [abiertoId, setAbiertoId] = useState<number | null>(() => {
    const id = params.get('oficio')
    return id && /^\d+$/.test(id) ? Number(id) : null
  })
  const [detalle, setDetalle] = useState<Oficio | null>(null)
  const [creando, setCreando] = useState(false)
  const [verSeries, setVerSeries] = useState(false)
  const [motivoCancel, setMotivoCancel] = useState('')

  const [nuevo, setNuevo] = useState({
    serie: '',
    tipo: 'emitido' as TipoOficio,
    fecha: hoy,
    folio_externo: '',
    destinatario: '',
    cargo_destinatario: '',
    dependencia: '',
    asunto: '',
    cuerpo: '',
    con_copia: '',
    firmante: '',
    turnado_a: '',
    fecha_limite: '',
    estado: 'emitido' as EstadoOficio,
  })
  const [nuevaSerie, setNuevaSerie] = useState({ prefijo: '', nombre: '' })

  const cargarBase = useCallback(async () => {
    try {
      const [res, opc, ser] = await Promise.all([
        api.get<ResumenOficios>('/oficios/resumen/'),
        api.get<OpcionesOficios>('/oficios/opciones/'),
        api.get<SerieOficio[]>('/oficios/series/'),
      ])
      setResumen(res)
      setOpciones(opc)
      setTodasSeries(ser)
      setNuevo((prev) => ({
        ...prev,
        serie: prev.serie || (opc.series[0] ? String(opc.series[0].id) : ''),
      }))
    } catch (e) {
      setError(primerMensaje(e))
    }
  }, [])

  const cargarLista = useCallback(async () => {
    const qs = new URLSearchParams({ page: String(pagina) })
    if (filtroQ.trim()) qs.set('q', filtroQ.trim())
    if (filtroTipo) qs.set('tipo', filtroTipo)
    if (filtroEstado) qs.set('estado', filtroEstado)
    if (filtroSerie) qs.set('serie', filtroSerie)
    try {
      setLista(await api.get<Pagina<Oficio>>(`/oficios/oficios/?${qs}`))
    } catch (e) {
      setError(primerMensaje(e))
    }
  }, [pagina, filtroQ, filtroTipo, filtroEstado, filtroSerie])

  const cargarDetalle = useCallback(async (id: number) => {
    try {
      setDetalle(await api.get<Oficio>(`/oficios/oficios/${id}/`))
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
    if (abiertoId !== null) void cargarDetalle(abiertoId)
    else setDetalle(null)
  }, [abiertoId, cargarDetalle])

  function abrir(id: number) {
    setAbiertoId(id)
    setMotivoCancel('')
    const next = new URLSearchParams(params)
    next.set('oficio', String(id))
    setParams(next, { replace: true })
  }

  function cerrar() {
    setAbiertoId(null)
    setDetalle(null)
    const next = new URLSearchParams(params)
    next.delete('oficio')
    setParams(next, { replace: true })
  }

  async function guardarNuevo(e: FormEvent) {
    e.preventDefault()
    setError('')
    setAviso('')
    try {
      const creado = await api.post<Oficio>('/oficios/oficios/', {
        serie: Number(nuevo.serie),
        tipo: nuevo.tipo,
        fecha: nuevo.fecha,
        folio_externo: nuevo.folio_externo.trim(),
        destinatario: nuevo.destinatario.trim(),
        cargo_destinatario: nuevo.cargo_destinatario.trim(),
        dependencia: nuevo.dependencia.trim(),
        asunto: nuevo.asunto.trim(),
        cuerpo: nuevo.cuerpo.trim(),
        con_copia: nuevo.con_copia.trim(),
        firmante: nuevo.firmante ? Number(nuevo.firmante) : null,
        turnado_a: nuevo.turnado_a ? Number(nuevo.turnado_a) : null,
        fecha_limite: nuevo.fecha_limite || null,
        estado: nuevo.estado,
      })
      setCreando(false)
      setAviso(`Oficio ${creado.folio} registrado.`)
      setNuevo((prev) => ({
        ...prev,
        folio_externo: '',
        destinatario: '',
        cargo_destinatario: '',
        dependencia: '',
        asunto: '',
        cuerpo: '',
        con_copia: '',
        fecha_limite: '',
      }))
      await Promise.all([cargarLista(), cargarBase()])
      abrir(creado.id)
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function accion(ruta: 'marcar-enviado' | 'marcar-respondido' | 'cancelar') {
    if (!detalle) return
    setError('')
    setAviso('')
    try {
      const body = ruta === 'cancelar' ? { motivo: motivoCancel.trim() } : {}
      const actualizado = await api.post<Oficio>(`/oficios/oficios/${detalle.id}/${ruta}/`, body)
      setDetalle(actualizado)
      setMotivoCancel('')
      setAviso(`Oficio ${actualizado.folio} actualizado.`)
      await Promise.all([cargarLista(), cargarBase()])
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function verPdf(ruta: string) {
    try {
      await abrirArchivo(ruta)
    } catch (err) {
      setError(mensajeDePdf(err))
    }
  }

  async function subirAcuse(archivo: File) {
    if (!detalle) return
    setError('')
    const forma = new FormData()
    forma.append('archivo', archivo)
    try {
      setDetalle(await api.postForm<Oficio>(`/oficios/oficios/${detalle.id}/acuse/`, forma))
      setAviso('Acuse PDF guardado.')
      await cargarLista()
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function quitarAcuse() {
    if (!detalle) return
    setError('')
    try {
      await api.delete(`/oficios/oficios/${detalle.id}/acuse/`)
      setAviso('Acuse PDF eliminado.')
      await Promise.all([cargarDetalle(detalle.id), cargarLista()])
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function descargarExcel() {
    const qs = new URLSearchParams()
    if (filtroQ.trim()) qs.set('q', filtroQ.trim())
    if (filtroTipo) qs.set('tipo', filtroTipo)
    if (filtroEstado) qs.set('estado', filtroEstado)
    if (filtroSerie) qs.set('serie', filtroSerie)
    try {
      guardarArchivo(await api.blob(`/oficios/oficios/excel/?${qs}`), 'oficios.xlsx')
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function agregarSerie(e: FormEvent) {
    e.preventDefault()
    setError('')
    try {
      await api.post('/oficios/series/', {
        prefijo: nuevaSerie.prefijo.trim().toUpperCase(),
        nombre: nuevaSerie.nombre.trim(),
        orden: todasSeries.length + 1,
        activa: true,
      })
      setNuevaSerie({ prefijo: '', nombre: '' })
      setAviso('Serie agregada.')
      await cargarBase()
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function alternarSerie(s: SerieOficio) {
    setError('')
    try {
      await api.patch(`/oficios/series/${s.id}/`, { activa: !s.activa })
      await cargarBase()
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Oficios</h1>
        <div className="acciones">
          {gestiona && (
            <>
              <button type="button" className="btn secundario" onClick={() => setVerSeries(true)}>
                Series
              </button>
              <button
                type="button"
                className="btn secundario"
                onClick={() => void descargarExcel()}
              >
                Descargar Excel
              </button>
              <button type="button" className="btn" onClick={() => setCreando(true)}>
                Nuevo oficio
              </button>
            </>
          )}
        </div>
      </div>

      <p className="ayuda">
        Consecutivo anual automático por serie, PDF membretado y archivo de acuses firmados.
      </p>

      {resumen && (
        <div className="cifras">
          <div className="cifra">
            <strong>{resumen.oficios_anio}</strong>
            <span>oficios en {resumen.anio}</span>
          </div>
          <div className={resumen.oficios_pendientes_respuesta > 0 ? 'cifra alerta' : 'cifra'}>
            <strong>{resumen.oficios_pendientes_respuesta}</strong>
            <span>con fecha límite</span>
          </div>
          <div className="cifra">
            <strong>{resumen.minutas_anio}</strong>
            <span>minutas en {resumen.anio}</span>
          </div>
          <div className={resumen.acuerdos_vencidos > 0 ? 'cifra alerta' : 'cifra'}>
            <strong>{resumen.acuerdos_pendientes}</strong>
            <span>
              acuerdos abiertos
              {resumen.acuerdos_vencidos > 0 ? ` (${resumen.acuerdos_vencidos} vencidos)` : ''}
            </span>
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
          placeholder="Buscar por folio, asunto o destinatario"
          aria-label="Buscar oficios"
          value={filtroQ}
          onChange={(e) => {
            setFiltroQ(e.target.value)
            setPagina(1)
          }}
        />
        <select
          aria-label="Filtrar por tipo"
          value={filtroTipo}
          onChange={(e) => {
            setFiltroTipo(e.target.value)
            setPagina(1)
          }}
        >
          <option value="">Emitidos y recibidos</option>
          <option value="emitido">Emitidos</option>
          <option value="recibido">Recibidos</option>
        </select>
        <select
          aria-label="Filtrar por serie"
          value={filtroSerie}
          onChange={(e) => {
            setFiltroSerie(e.target.value)
            setPagina(1)
          }}
        >
          <option value="">Todas las series</option>
          {todasSeries.map((s) => (
            <option key={s.id} value={s.id}>
              {s.prefijo} — {s.nombre}
            </option>
          ))}
        </select>
        <div className="chips" role="group" aria-label="Filtrar por estado">
          {FILTROS_ESTADO.map(([clave, texto]) => (
            <button
              key={clave || 'todos'}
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
        <p role="status">Cargando oficios…</p>
      ) : lista.results.length === 0 ? (
        <p className="vacio">No hay oficios con esos filtros.</p>
      ) : (
        <>
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Folio</th>
                <th>Asunto</th>
                <th>Destinatario / Remitente</th>
                <th>Fecha</th>
                <th>Estado</th>
              </tr>
            </thead>
            <tbody>
              {lista.results.map((of) => (
                <tr key={of.id}>
                  <td data-label="Folio">
                    <button type="button" className="como-enlace" onClick={() => abrir(of.id)}>
                      {of.folio}
                    </button>
                  </td>
                  <td data-label="Asunto">
                    {of.asunto}
                    <span className="ayuda">
                      {' '}
                      · {of.tipo === 'emitido' ? 'Emitido' : 'Recibido'}
                    </span>
                  </td>
                  <td data-label="Destinatario">{of.destinatario}</td>
                  <td data-label="Fecha">{soloDia(of.fecha)}</td>
                  <td data-label="Estado">
                    <span className={CLASE_ESTADO[of.estado]}>{ETIQUETA_ESTADO[of.estado]}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Paginacion pagina={pagina} total={lista.count} onCambio={setPagina} />
        </>
      )}

      {gestiona && verSeries && (
        <Panel titulo="Series de oficios" onCerrar={() => setVerSeries(false)}>
          <ul className="derivaciones">
            {todasSeries.map((s) => (
              <li key={s.id}>
                <strong>{s.prefijo}</strong>
                <span>{s.nombre}</span>
                <span className="entero">
                  <button
                    type="button"
                    className="btn secundario pequeno"
                    onClick={() => void alternarSerie(s)}
                  >
                    {s.activa ? 'Desactivar' : 'Activar'}
                  </button>
                </span>
              </li>
            ))}
          </ul>
          <section className="bloque">
            <h3>Nueva serie</h3>
            <form onSubmit={agregarSerie} className="edicion-campos">
              <Campo etiqueta="Prefijo (ej. FIME/VIN)">
                <input
                  value={nuevaSerie.prefijo}
                  onChange={(e) => setNuevaSerie({ ...nuevaSerie, prefijo: e.target.value })}
                  required
                />
              </Campo>
              <Campo etiqueta="Nombre">
                <input
                  value={nuevaSerie.nombre}
                  onChange={(e) => setNuevaSerie({ ...nuevaSerie, nombre: e.target.value })}
                  required
                />
              </Campo>
              <div className="acciones">
                <button type="submit" className="btn">
                  Agregar serie
                </button>
              </div>
            </form>
          </section>
        </Panel>
      )}

      {gestiona && creando && (
        <Panel titulo="Nuevo oficio" ancho onCerrar={() => setCreando(false)}>
          <form onSubmit={guardarNuevo} className="edicion-campos">
            <Campo etiqueta="Serie">
              <select
                value={nuevo.serie}
                onChange={(e) => setNuevo({ ...nuevo, serie: e.target.value })}
                required
              >
                {opciones?.series.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.prefijo} — {s.nombre}
                  </option>
                ))}
              </select>
            </Campo>
            <Campo etiqueta="Tipo">
              <select
                value={nuevo.tipo}
                onChange={(e) => setNuevo({ ...nuevo, tipo: e.target.value as TipoOficio })}
              >
                <option value="emitido">Emitido</option>
                <option value="recibido">Recibido</option>
              </select>
            </Campo>
            <Campo etiqueta="Fecha">
              <input
                type="date"
                value={nuevo.fecha}
                onChange={(e) => setNuevo({ ...nuevo, fecha: e.target.value })}
                required
              />
            </Campo>
            {nuevo.tipo === 'recibido' && (
              <Campo etiqueta="Folio externo (opcional)">
                <input
                  value={nuevo.folio_externo}
                  onChange={(e) => setNuevo({ ...nuevo, folio_externo: e.target.value })}
                />
              </Campo>
            )}
            <Campo etiqueta={nuevo.tipo === 'emitido' ? 'Destinatario' : 'Remitente'}>
              <input
                value={nuevo.destinatario}
                onChange={(e) => setNuevo({ ...nuevo, destinatario: e.target.value })}
                required
              />
            </Campo>
            <Campo etiqueta="Cargo (opcional)">
              <input
                value={nuevo.cargo_destinatario}
                onChange={(e) => setNuevo({ ...nuevo, cargo_destinatario: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Dependencia o área (opcional)">
              <input
                value={nuevo.dependencia}
                onChange={(e) => setNuevo({ ...nuevo, dependencia: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Asunto">
              <input
                value={nuevo.asunto}
                onChange={(e) => setNuevo({ ...nuevo, asunto: e.target.value })}
                required
              />
            </Campo>
            <Campo etiqueta="Texto del oficio">
              <textarea
                rows={6}
                value={nuevo.cuerpo}
                onChange={(e) => setNuevo({ ...nuevo, cuerpo: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Firmante (opcional)">
              <select
                value={nuevo.firmante}
                onChange={(e) => setNuevo({ ...nuevo, firmante: e.target.value })}
              >
                <option value="">Sin firmante</option>
                {opciones?.puestos.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.cargo}
                    {p.nombre ? ` — ${p.nombre}` : ''}
                  </option>
                ))}
              </select>
            </Campo>
            <Campo etiqueta="Turnado a (opcional)">
              <select
                value={nuevo.turnado_a}
                onChange={(e) => setNuevo({ ...nuevo, turnado_a: e.target.value })}
              >
                <option value="">Sin turnar</option>
                {opciones?.personas.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.nombre}
                  </option>
                ))}
              </select>
            </Campo>
            <Campo etiqueta="Fecha límite de respuesta (opcional)">
              <input
                type="date"
                value={nuevo.fecha_limite}
                onChange={(e) => setNuevo({ ...nuevo, fecha_limite: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="c.c.p. (opcional)">
              <input
                value={nuevo.con_copia}
                onChange={(e) => setNuevo({ ...nuevo, con_copia: e.target.value })}
              />
            </Campo>
            <div className="acciones">
              <button type="submit" className="btn">
                Guardar oficio
              </button>
              <button type="button" className="btn secundario" onClick={() => setCreando(false)}>
                Cancelar
              </button>
            </div>
          </form>
        </Panel>
      )}

      {detalle && (
        <Panel titulo={detalle.folio} ancho onCerrar={cerrar}>
          <p>
            <span className={CLASE_ESTADO[detalle.estado]}>{ETIQUETA_ESTADO[detalle.estado]}</span>{' '}
            <strong>{detalle.asunto}</strong>
          </p>
          <p className="ayuda">
            {detalle.tipo === 'emitido' ? 'Para' : 'De'}: {detalle.destinatario}
            {detalle.cargo_destinatario ? ` · ${detalle.cargo_destinatario}` : ''}
            {detalle.dependencia ? ` · ${detalle.dependencia}` : ''}
          </p>
          <p className="ayuda">
            Fecha: {soloDia(detalle.fecha)}
            {detalle.fecha_limite ? ` · Límite: ${soloDia(detalle.fecha_limite)}` : ''}
            {detalle.folio_externo ? ` · Folio externo: ${detalle.folio_externo}` : ''}
          </p>
          {detalle.motivo_cancelacion && (
            <p className="aviso alerta">Motivo de cancelación: {detalle.motivo_cancelacion}</p>
          )}
          {detalle.cuerpo && <p className="texto-libre">{detalle.cuerpo}</p>}

          <section className="bloque">
            <h3>Documentos</h3>
            <div className="acciones">
              <button
                type="button"
                className="btn"
                onClick={() => void verPdf(`/oficios/oficios/${detalle.id}/pdf/`)}
              >
                Abrir oficio PDF
              </button>
              {detalle.con_acuse && (
                <button
                  type="button"
                  className="btn secundario"
                  onClick={() => void verPdf(`/oficios/oficios/${detalle.id}/acuse/`)}
                >
                  Ver acuse ({detalle.acuse_nombre || 'PDF'})
                </button>
              )}
              {gestiona && (
                <label className="btn secundario">
                  Subir acuse PDF
                  <input
                    type="file"
                    accept="application/pdf"
                    hidden
                    onChange={(e) => {
                      const f = e.target.files?.[0]
                      if (f) void subirAcuse(f)
                    }}
                  />
                </label>
              )}
              {gestiona && detalle.con_acuse && (
                <button type="button" className="btn secundario" onClick={() => void quitarAcuse()}>
                  Quitar acuse
                </button>
              )}
            </div>
          </section>

          {gestiona && detalle.estado !== 'cancelado' && (
            <section className="bloque">
              <h3>Seguimiento</h3>
              <div className="acciones">
                {(detalle.estado === 'borrador' || detalle.estado === 'emitido') && (
                  <button
                    type="button"
                    className="btn secundario"
                    onClick={() => void accion('marcar-enviado')}
                  >
                    Marcar enviado
                  </button>
                )}
                {detalle.estado !== 'respondido' && (
                  <button
                    type="button"
                    className="btn secundario"
                    onClick={() => void accion('marcar-respondido')}
                  >
                    Marcar respondido
                  </button>
                )}
              </div>
              <div className="edicion-campos">
                <Campo etiqueta="Motivo para cancelar oficio">
                  <input
                    value={motivoCancel}
                    onChange={(e) => setMotivoCancel(e.target.value)}
                    placeholder="Error en destinatario, duplicado…"
                  />
                </Campo>
                <div className="acciones">
                  <button
                    type="button"
                    className="btn peligro"
                    onClick={() => void accion('cancelar')}
                  >
                    Cancelar oficio
                  </button>
                </div>
              </div>
            </section>
          )}
        </Panel>
      )}
    </>
  )
}

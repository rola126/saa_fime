import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import { guardarArchivo } from '../api/reportes'
import type {
  DisponibilidadRecurso,
  EstadoReserva,
  Pagina,
  RecursoReserva,
  Reserva,
  ResumenReservas,
} from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Campo } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import Paginacion from '../components/Paginacion'
import { manejaReservas } from '../modulos'
import { comoCampo, soloDia } from '../utils/fecha'

const CLASE_ESTADO: Record<EstadoReserva, string> = {
  pendiente: 'etiqueta pendiente',
  aprobada: 'etiqueta pagado',
  en_uso: 'etiqueta pendiente',
  devuelta: 'etiqueta beca',
  rechazada: 'etiqueta cancelado',
  cancelada: 'etiqueta cancelado',
}

const FILTROS: [string, string][] = [
  ['', 'Todas'],
  ['abiertas', 'Activas'],
  ['pendiente', 'Pendientes'],
  ['en_uso', 'En uso'],
  ['retrasadas', 'Retrasadas'],
  ['mias', 'Mías'],
]

const horaCorta = (hora: string) => hora.slice(0, 5)
const hoy = comoCampo()

export default function Reservas() {
  const { perfil } = useAuth()
  const gestiona = Boolean(perfil && manejaReservas(perfil))
  const [params, setParams] = useSearchParams()

  const [pagina, setPagina] = useState(1)
  const [lista, setLista] = useState<Pagina<Reserva> | null>(null)
  const [resumen, setResumen] = useState<ResumenReservas | null>(null)
  const [recursos, setRecursos] = useState<RecursoReserva[]>([])
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')

  const [filtroEstado, setFiltroEstado] = useState('')
  const [filtroRecurso, setFiltroRecurso] = useState('')
  const [filtroDesde, setFiltroDesde] = useState('')
  const [filtroHasta, setFiltroHasta] = useState('')
  const [filtroQ, setFiltroQ] = useState('')

  const [abiertaId, setAbiertaId] = useState<number | null>(() => {
    const id = params.get('reserva')
    return id && /^\d+$/.test(id) ? Number(id) : null
  })
  const [detalle, setDetalle] = useState<Reserva | null>(null)
  const [creando, setCreando] = useState(false)
  const [motivoAccion, setMotivoAccion] = useState('')
  const [notaDevolucion, setNotaDevolucion] = useState('')
  const [bajando, setBajando] = useState(false)

  const [nueva, setNueva] = useState({
    recurso: '',
    fecha: hoy,
    hora_inicio: '10:00',
    hora_fin: '11:00',
    motivo: '',
    area: '',
    asistentes: '',
    solicitante_nombre: '',
    notas: '',
  })
  const [disp, setDisp] = useState<DisponibilidadRecurso | null>(null)
  const [cargandoDisp, setCargandoDisp] = useState(false)

  const construirConsulta = useCallback(
    (incluirPagina = true) => {
      const q = new URLSearchParams()
      if (incluirPagina) q.set('page', String(pagina))
      if (filtroEstado === 'mias') q.set('mias', '1')
      else if (filtroEstado) q.set('estado', filtroEstado)
      if (filtroRecurso) q.set('recurso', filtroRecurso)
      if (filtroDesde) q.set('desde', filtroDesde)
      if (filtroHasta) q.set('hasta', filtroHasta)
      if (filtroQ.trim()) q.set('q', filtroQ.trim())
      return q
    },
    [pagina, filtroEstado, filtroRecurso, filtroDesde, filtroHasta, filtroQ],
  )

  const cargar = useCallback(async () => {
    try {
      const q = construirConsulta(true)
      const [resLista, resSum, resRec] = await Promise.all([
        api.get<Pagina<Reserva>>(`/reservas/reservas/?${q}`),
        api.get<ResumenReservas>('/reservas/resumen/'),
        api.get<RecursoReserva[]>('/reservas/recursos/?activo=1'),
      ])
      setLista(resLista)
      setResumen(resSum)
      setRecursos(resRec)
      setError('')
    } catch (e) {
      setError(primerMensaje(e))
    }
  }, [construirConsulta])

  useEffect(() => {
    void cargar()
  }, [cargar])

  useEffect(() => {
    if (!abiertaId) {
      setDetalle(null)
      return
    }
    api
      .get<Reserva>(`/reservas/reservas/${abiertaId}/`)
      .then((r) => {
        setDetalle(r)
        setMotivoAccion('')
        setNotaDevolucion('')
      })
      .catch((e) => setError(primerMensaje(e)))
  }, [abiertaId])

  useEffect(() => {
    if (!creando || !nueva.recurso || !nueva.fecha) {
      setDisp(null)
      return
    }
    let cancelado = false
    setCargandoDisp(true)
    api
      .get<DisponibilidadRecurso>(
        `/reservas/disponibilidad/?recurso=${nueva.recurso}&fecha=${nueva.fecha}`,
      )
      .then((d) => {
        if (!cancelado) setDisp(d)
      })
      .catch(() => {
        if (!cancelado) setDisp(null)
      })
      .finally(() => {
        if (!cancelado) setCargandoDisp(false)
      })
    return () => {
      cancelado = true
    }
  }, [creando, nueva.recurso, nueva.fecha])

  function cerrarDetalle() {
    setAbiertaId(null)
    if (params.has('reserva')) {
      params.delete('reserva')
      setParams(params, { replace: true })
    }
  }

  async function crearReserva(ev: FormEvent) {
    ev.preventDefault()
    setError('')
    setAviso('')
    try {
      const creada = await api.post<Reserva>('/reservas/reservas/', {
        recurso: Number(nueva.recurso),
        fecha: nueva.fecha,
        hora_inicio: nueva.hora_inicio,
        hora_fin: nueva.hora_fin,
        motivo: nueva.motivo.trim(),
        area: nueva.area.trim(),
        asistentes: nueva.asistentes ? Number(nueva.asistentes) : null,
        solicitante_nombre: nueva.solicitante_nombre.trim(),
        notas: nueva.notas.trim(),
      })
      setCreando(false)
      setNueva({
        recurso: '',
        fecha: hoy,
        hora_inicio: '10:00',
        hora_fin: '11:00',
        motivo: '',
        area: '',
        asistentes: '',
        solicitante_nombre: '',
        notas: '',
      })
      setAviso(
        creada.estado === 'aprobada'
          ? `Reserva ${creada.folio} aprobada.`
          : `Reserva ${creada.folio} registrada y pendiente de autorización.`,
      )
      await cargar()
      setAbiertaId(creada.id)
    } catch (e) {
      setError(primerMensaje(e))
    }
  }

  async function ejecutarAccion(ruta: string, body?: object, msg?: string) {
    if (!detalle) return
    setError('')
    setAviso('')
    try {
      const act = await api.post<Reserva>(`/reservas/reservas/${detalle.id}/${ruta}/`, body ?? {})
      setDetalle(act)
      setMotivoAccion('')
      setNotaDevolucion('')
      setAviso(msg ?? `Reserva ${act.folio} actualizada.`)
      await cargar()
    } catch (e) {
      setError(primerMensaje(e))
    }
  }

  async function verPdf(id: number) {
    try {
      await abrirArchivo(`/api/reservas/reservas/${id}/pdf/`)
    } catch (e) {
      setError(mensajeDePdf(e))
    }
  }

  async function descargarExcel() {
    setBajando(true)
    setError('')
    try {
      const q = construirConsulta(false)
      const blob = await api.blob(`/reservas/reservas/excel/?${q}`)
      guardarArchivo(blob, `reservas-${hoy}.xlsx`)
    } catch (e) {
      setError(primerMensaje(e))
    } finally {
      setBajando(false)
    }
  }

  const esMia = detalle && perfil && detalle.solicitante_username === perfil.username
  const puedeCancelar =
    detalle &&
    (gestiona
      ? ['pendiente', 'aprobada', 'en_uso'].includes(detalle.estado)
      : esMia && ['pendiente', 'aprobada'].includes(detalle.estado))

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Reservas de espacios y recursos</h1>
        <div className="acciones">
          {gestiona && (
            <button
              type="button"
              className="btn secundario"
              disabled={bajando}
              onClick={() => void descargarExcel()}
            >
              {bajando ? 'Exportando…' : 'Descargar Excel'}
            </button>
          )}
          <button
            type="button"
            className="btn"
            onClick={() => {
              setCreando(true)
              if (!nueva.recurso && recursos[0]) {
                setNueva((p) => ({ ...p, recurso: String(recursos[0].id) }))
              }
            }}
          >
            Nueva reserva
          </button>
        </div>
      </div>

      {resumen && (
        <div className="cifras">
          <div className={gestiona && resumen.pendientes > 0 ? 'cifra alerta' : 'cifra'}>
            <strong>{resumen.pendientes}</strong>
            <span>pendientes de autorizar</span>
          </div>
          <div className="cifra">
            <strong>{resumen.hoy_aprobadas}</strong>
            <span>aprobadas hoy</span>
          </div>
          <div className="cifra">
            <strong>{resumen.en_uso}</strong>
            <span>en uso ahora</span>
          </div>
          <div className={resumen.retrasadas > 0 ? 'cifra alerta' : 'cifra'}>
            <strong>{resumen.retrasadas}</strong>
            <span>devoluciones retrasadas</span>
          </div>
        </div>
      )}

      {error && <p className="error">{error}</p>}
      {aviso && <p className="exito">{aviso}</p>}

      <div className="herramientas">
        <div className="chips" role="group" aria-label="Filtrar por estado">
          {FILTROS.map(([clave, etiqueta]) => (
            <button
              key={clave}
              type="button"
              className={filtroEstado === clave ? 'chip activo' : 'chip'}
              onClick={() => {
                setFiltroEstado(clave)
                setPagina(1)
              }}
            >
              {etiqueta}
            </button>
          ))}
        </div>
        <select
          aria-label="Filtrar por espacio o recurso"
          value={filtroRecurso}
          onChange={(e) => {
            setFiltroRecurso(e.target.value)
            setPagina(1)
          }}
        >
          <option value="">Todos los espacios y recursos</option>
          {recursos.map((r) => (
            <option key={r.id} value={r.id}>
              {r.nombre}
            </option>
          ))}
        </select>
        <input
          type="date"
          aria-label="Desde"
          value={filtroDesde}
          onChange={(e) => {
            setFiltroDesde(e.target.value)
            setPagina(1)
          }}
        />
        <input
          type="date"
          aria-label="Hasta"
          value={filtroHasta}
          onChange={(e) => {
            setFiltroHasta(e.target.value)
            setPagina(1)
          }}
        />
        <input
          type="search"
          aria-label="Buscar reserva"
          placeholder="Buscar folio, motivo, solicitante…"
          value={filtroQ}
          onChange={(e) => {
            setFiltroQ(e.target.value)
            setPagina(1)
          }}
        />
      </div>

      {lista && lista.results.length === 0 && (
        <p className="vacio">No hay reservas con estos filtros.</p>
      )}

      {lista && lista.results.length > 0 && (
        <>
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Folio</th>
                <th>Espacio / recurso</th>
                <th>Fecha y horario</th>
                <th>Solicitante</th>
                <th>Motivo</th>
                <th>Estado</th>
              </tr>
            </thead>
            <tbody>
              {lista.results.map((r) => (
                <tr key={r.id}>
                  <td data-label="Folio">
                    <button
                      type="button"
                      className="como-enlace"
                      onClick={() => setAbiertaId(r.id)}
                    >
                      {r.folio}
                    </button>
                  </td>
                  <td data-label="Espacio / recurso">{r.recurso_nombre}</td>
                  <td data-label="Fecha y horario">
                    {soloDia(r.fecha)} · {horaCorta(r.hora_inicio)} a {horaCorta(r.hora_fin)}
                  </td>
                  <td data-label="Solicitante">{r.quien}</td>
                  <td data-label="Motivo">{r.motivo}</td>
                  <td data-label="Estado">
                    <span className={CLASE_ESTADO[r.estado]}>{r.estado_texto}</span>{' '}
                    {r.retrasada && <span className="etiqueta cancelado">Retrasada</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Paginacion pagina={pagina} total={lista.count} onCambio={setPagina} />
        </>
      )}

      {creando && (
        <Panel titulo="Nueva reserva" ancho onCerrar={() => setCreando(false)}>
          <form className="edicion-campos" onSubmit={(e) => void crearReserva(e)}>
            <Campo etiqueta="Espacio o recurso">
              <select
                required
                value={nueva.recurso}
                onChange={(e) => setNueva({ ...nueva, recurso: e.target.value })}
              >
                <option value="">Elige uno…</option>
                {recursos.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.nombre}
                    {r.capacidad ? ` (${r.capacidad} personas)` : ''}
                  </option>
                ))}
              </select>
            </Campo>
            <Campo etiqueta="Fecha">
              <input
                type="date"
                required
                value={nueva.fecha}
                onChange={(e) => setNueva({ ...nueva, fecha: e.target.value })}
              />
            </Campo>

            <div className="bloque">
              <h3>Disponibilidad del día</h3>
              {cargandoDisp && <p className="ayuda">Consultando horarios…</p>}
              {!cargandoDisp && disp && (
                <>
                  {disp.es_inhabil && (
                    <p className="ayuda">
                      Día inhábil o vacaciones en el calendario: no hay clases programadas.
                    </p>
                  )}
                  {disp.ocupados.length === 0 ? (
                    <p className="ayuda">Libre todo el día.</p>
                  ) : (
                    <ul>
                      {disp.ocupados.map((b, idx) => (
                        <li key={`${b.tipo}-${b.id ?? idx}`}>
                          <span
                            className={b.tipo === 'clase' ? 'etiqueta beca' : 'etiqueta pendiente'}
                          >
                            {b.tipo === 'clase' ? 'Clase' : b.estado_texto || 'Reserva'}
                          </span>{' '}
                          <strong>
                            {b.inicio} a {b.fin}
                          </strong>{' '}
                          — {b.detalle}
                        </li>
                      ))}
                    </ul>
                  )}
                </>
              )}
              {!cargandoDisp && !disp && (
                <p className="ayuda">Elige un espacio o recurso y una fecha para ver horarios.</p>
              )}
            </div>

            <Campo etiqueta="Hora de inicio">
              <input
                type="time"
                required
                value={nueva.hora_inicio}
                onChange={(e) => setNueva({ ...nueva, hora_inicio: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Hora de fin">
              <input
                type="time"
                required
                value={nueva.hora_fin}
                onChange={(e) => setNueva({ ...nueva, hora_fin: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Motivo o evento">
              <input
                type="text"
                required
                maxLength={200}
                value={nueva.motivo}
                onChange={(e) => setNueva({ ...nueva, motivo: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Área o carrera (opcional)">
              <input
                type="text"
                maxLength={120}
                value={nueva.area}
                onChange={(e) => setNueva({ ...nueva, area: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Asistentes (opcional)">
              <input
                type="number"
                min={1}
                value={nueva.asistentes}
                onChange={(e) => setNueva({ ...nueva, asistentes: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Solicitante a nombre de (opcional)">
              <input
                type="text"
                maxLength={160}
                value={nueva.solicitante_nombre}
                onChange={(e) => setNueva({ ...nueva, solicitante_nombre: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Notas (opcional)">
              <textarea
                rows={3}
                value={nueva.notas}
                onChange={(e) => setNueva({ ...nueva, notas: e.target.value })}
              />
            </Campo>
            <div className="acciones">
              <button type="submit" className="btn">
                Guardar reserva
              </button>
              <button type="button" className="btn secundario" onClick={() => setCreando(false)}>
                Cerrar
              </button>
            </div>
          </form>
        </Panel>
      )}

      {detalle && (
        <Panel
          titulo={`${detalle.folio} · ${detalle.recurso_nombre}`}
          ancho
          onCerrar={cerrarDetalle}
        >
          <div className="bloque">
            <p>
              <span className={CLASE_ESTADO[detalle.estado]}>{detalle.estado_texto}</span>{' '}
              {detalle.retrasada && <span className="etiqueta cancelado">Retrasada</span>}
            </p>
            <p>
              <strong>Fecha y horario:</strong> {soloDia(detalle.fecha)} ·{' '}
              {horaCorta(detalle.hora_inicio)} a {horaCorta(detalle.hora_fin)}
            </p>
            {detalle.recurso_ubicacion && (
              <p>
                <strong>Ubicación:</strong> {detalle.recurso_ubicacion}
              </p>
            )}
            <p>
              <strong>Solicitante:</strong> {detalle.quien}
              {detalle.area ? ` (${detalle.area})` : ''}
            </p>
            <p>
              <strong>Motivo:</strong> {detalle.motivo}
            </p>
            {detalle.asistentes !== null && (
              <p>
                <strong>Asistentes:</strong> {detalle.asistentes}
              </p>
            )}
            {detalle.notas && (
              <p>
                <strong>Notas:</strong> {detalle.notas}
              </p>
            )}
            {detalle.autorizada_por_nombre && (
              <p className="ayuda">Autorizó/revisó: {detalle.autorizada_por_nombre}</p>
            )}
            {detalle.entregada_por_nombre && (
              <p className="ayuda">Entregó: {detalle.entregada_por_nombre}</p>
            )}
            {detalle.devuelta_a_nombre && (
              <p className="ayuda">
                Recibió devolución: {detalle.devuelta_a_nombre}
                {detalle.nota_devolucion ? ` — ${detalle.nota_devolucion}` : ''}
              </p>
            )}
            {detalle.motivo_rechazo && <p className="error">Motivo: {detalle.motivo_rechazo}</p>}
            <div className="acciones">
              <button
                type="button"
                className="btn secundario"
                onClick={() => void verPdf(detalle.id)}
              >
                Ver comprobante PDF
              </button>
            </div>
          </div>

          {gestiona && detalle.estado === 'pendiente' && (
            <div className="bloque">
              <h3>Autorización</h3>
              <div className="acciones">
                <button
                  type="button"
                  className="btn"
                  onClick={() => void ejecutarAccion('aprobar', undefined, 'Reserva aprobada.')}
                >
                  Aprobar
                </button>
              </div>
              <div className="edicion-campos">
                <Campo etiqueta="Motivo de rechazo">
                  <input
                    type="text"
                    value={motivoAccion}
                    onChange={(e) => setMotivoAccion(e.target.value)}
                    placeholder="Indica por qué se rechaza"
                  />
                </Campo>
                <button
                  type="button"
                  className="btn secundario"
                  onClick={() =>
                    void ejecutarAccion('rechazar', { motivo: motivoAccion }, 'Reserva rechazada.')
                  }
                >
                  Rechazar
                </button>
              </div>
            </div>
          )}

          {gestiona && detalle.estado === 'aprobada' && (
            <div className="bloque">
              <h3>Entrega / inicio de uso</h3>
              <button
                type="button"
                className="btn"
                onClick={() =>
                  void ejecutarAccion('entregar', undefined, 'Entrega o inicio de uso registrado.')
                }
              >
                Marcar entregado / en uso
              </button>
            </div>
          )}

          {gestiona && ['aprobada', 'en_uso'].includes(detalle.estado) && (
            <div className="bloque">
              <h3>Devolución / cierre</h3>
              <div className="edicion-campos">
                <Campo etiqueta="Nota de devolución (opcional)">
                  <input
                    type="text"
                    value={notaDevolucion}
                    onChange={(e) => setNotaDevolucion(e.target.value)}
                    placeholder="Ej. Entregado completo y en buen estado"
                  />
                </Campo>
                <button
                  type="button"
                  className="btn"
                  onClick={() =>
                    void ejecutarAccion(
                      'devolver',
                      { nota_devolucion: notaDevolucion },
                      'Devolución registrada.',
                    )
                  }
                >
                  Registrar devolución
                </button>
              </div>
            </div>
          )}

          {puedeCancelar && (
            <div className="bloque">
              <h3>Cancelar reserva</h3>
              <div className="edicion-campos">
                <Campo etiqueta="Motivo de cancelación">
                  <input
                    type="text"
                    value={motivoAccion}
                    onChange={(e) => setMotivoAccion(e.target.value)}
                    placeholder="Indica por qué se cancela"
                  />
                </Campo>
                <button
                  type="button"
                  className="btn secundario"
                  onClick={() =>
                    void ejecutarAccion('cancelar', { motivo: motivoAccion }, 'Reserva cancelada.')
                  }
                >
                  Cancelar reserva
                </button>
              </div>
            </div>
          )}
        </Panel>
      )}
    </>
  )
}

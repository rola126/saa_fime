import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import type {
  EstadoAcuerdo,
  EstadoMinuta,
  Minuta,
  MinutaDetalle,
  OpcionesOficios,
  Pagina,
  TipoMinuta,
} from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Campo } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import Paginacion from '../components/Paginacion'
import { manejaOficios } from '../modulos'
import { comoCampo, soloDia } from '../utils/fecha'

const ETIQUETA_TIPO: Record<TipoMinuta, string> = {
  direccion: 'Dirección',
  academia: 'Academia',
  consejo: 'Consejo',
  administrativa: 'Administrativa',
  otra: 'Otra',
}

const ETIQUETA_ESTADO: Record<EstadoMinuta, string> = {
  borrador: 'Borrador',
  aprobada: 'Aprobada',
  cancelada: 'Cancelada',
}

const CLASE_ESTADO: Record<EstadoMinuta, string> = {
  borrador: 'etiqueta pendiente',
  aprobada: 'etiqueta pagado',
  cancelada: 'etiqueta cancelado',
}

const ETIQUETA_ACUERDO: Record<EstadoAcuerdo, string> = {
  pendiente: 'Pendiente',
  en_proceso: 'En proceso',
  cumplido: 'Cumplido',
  cancelado: 'Cancelado',
}

const CLASE_ACUERDO: Record<EstadoAcuerdo, string> = {
  pendiente: 'etiqueta pendiente',
  en_proceso: 'etiqueta pendiente',
  cumplido: 'etiqueta pagado',
  cancelado: 'etiqueta cancelado',
}

const hoy = comoCampo()

export default function Minutas() {
  const { perfil } = useAuth()
  const gestiona = Boolean(perfil && manejaOficios(perfil))
  const [params, setParams] = useSearchParams()
  const [pagina, setPagina] = useState(1)
  const [lista, setLista] = useState<Pagina<Minuta> | null>(null)
  const [opciones, setOpciones] = useState<OpcionesOficios | null>(null)
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')

  const [filtroQ, setFiltroQ] = useState('')
  const [filtroTipo, setFiltroTipo] = useState('')
  const [filtroEstado, setFiltroEstado] = useState('')

  const [abiertaId, setAbiertaId] = useState<number | null>(() => {
    const id = params.get('minuta')
    return id && /^\d+$/.test(id) ? Number(id) : null
  })
  const [detalle, setDetalle] = useState<MinutaDetalle | null>(null)
  const [creando, setCreando] = useState(false)

  const [nueva, setNueva] = useState({
    titulo: '',
    tipo: 'direccion' as TipoMinuta,
    fecha: hoy,
    hora_inicio: '',
    hora_fin: '',
    lugar: '',
    convoco: '',
    asistentes: '',
    orden_del_dia: '',
    resumen: '',
  })

  const [nuevoAcuerdo, setNuevoAcuerdo] = useState({
    descripcion: '',
    responsable: '',
    responsable_nombre: '',
    fecha_limite: '',
  })

  const cargarLista = useCallback(async () => {
    const qs = new URLSearchParams({ page: String(pagina) })
    if (filtroQ.trim()) qs.set('q', filtroQ.trim())
    if (filtroTipo) qs.set('tipo', filtroTipo)
    if (filtroEstado) qs.set('estado', filtroEstado)
    try {
      setLista(await api.get<Pagina<Minuta>>(`/oficios/minutas/?${qs}`))
    } catch (e) {
      setError(primerMensaje(e))
    }
  }, [pagina, filtroQ, filtroTipo, filtroEstado])

  const cargarDetalle = useCallback(async (id: number) => {
    try {
      setDetalle(await api.get<MinutaDetalle>(`/oficios/minutas/${id}/`))
    } catch (e) {
      setError(primerMensaje(e))
    }
  }, [])

  useEffect(() => {
    api
      .get<OpcionesOficios>('/oficios/opciones/')
      .then(setOpciones)
      .catch((e) => setError(primerMensaje(e)))
  }, [])

  useEffect(() => {
    void cargarLista()
  }, [cargarLista])

  useEffect(() => {
    if (abiertaId !== null) void cargarDetalle(abiertaId)
    else setDetalle(null)
  }, [abiertaId, cargarDetalle])

  function abrir(id: number) {
    setAbiertaId(id)
    const next = new URLSearchParams(params)
    next.set('minuta', String(id))
    setParams(next, { replace: true })
  }

  function cerrar() {
    setAbiertaId(null)
    setDetalle(null)
    const next = new URLSearchParams(params)
    next.delete('minuta')
    setParams(next, { replace: true })
  }

  async function guardarNueva(e: FormEvent) {
    e.preventDefault()
    setError('')
    setAviso('')
    try {
      const creada = await api.post<Minuta>('/oficios/minutas/', {
        ...nueva,
        titulo: nueva.titulo.trim(),
        hora_inicio: nueva.hora_inicio || null,
        hora_fin: nueva.hora_fin || null,
        lugar: nueva.lugar.trim(),
        convoco: nueva.convoco.trim(),
      })
      setCreando(false)
      setAviso(`Minuta ${creada.folio} creada.`)
      setNueva({
        titulo: '',
        tipo: 'direccion',
        fecha: hoy,
        hora_inicio: '',
        hora_fin: '',
        lugar: '',
        convoco: '',
        asistentes: '',
        orden_del_dia: '',
        resumen: '',
      })
      await cargarLista()
      abrir(creada.id)
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function cambiarEstado(accion: 'aprobar' | 'cancelar') {
    if (!detalle) return
    setError('')
    try {
      setDetalle(await api.post<MinutaDetalle>(`/oficios/minutas/${detalle.id}/${accion}/`, {}))
      setAviso(`Minuta ${accion === 'aprobar' ? 'aprobada' : 'cancelada'}.`)
      await cargarLista()
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function agregarAcuerdo(e: FormEvent) {
    e.preventDefault()
    if (!detalle) return
    setError('')
    try {
      await api.post('/oficios/acuerdos/', {
        minuta: detalle.id,
        descripcion: nuevoAcuerdo.descripcion.trim(),
        responsable: nuevoAcuerdo.responsable ? Number(nuevoAcuerdo.responsable) : null,
        responsable_nombre: nuevoAcuerdo.responsable_nombre.trim(),
        fecha_limite: nuevoAcuerdo.fecha_limite || null,
      })
      setNuevoAcuerdo({
        descripcion: '',
        responsable: '',
        responsable_nombre: '',
        fecha_limite: '',
      })
      await Promise.all([cargarDetalle(detalle.id), cargarLista()])
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function borrarAcuerdo(id: number) {
    if (!detalle) return
    setError('')
    try {
      await api.delete(`/oficios/acuerdos/${id}/`)
      await Promise.all([cargarDetalle(detalle.id), cargarLista()])
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function verPdf(id: number) {
    try {
      await abrirArchivo(`/oficios/minutas/${id}/pdf/`)
    } catch (err) {
      setError(mensajeDePdf(err))
    }
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Minutas de juntas</h1>
        {gestiona && (
          <button type="button" className="btn" onClick={() => setCreando(true)}>
            Nueva minuta
          </button>
        )}
      </div>

      <p className="ayuda">
        Registra asistentes, orden del día y acuerdos con responsable y fecha límite.
      </p>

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
          placeholder="Buscar por folio, título o lugar"
          aria-label="Buscar minutas"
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
          <option value="">Todos los tipos</option>
          {Object.entries(ETIQUETA_TIPO).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
        <select
          aria-label="Filtrar por estado"
          value={filtroEstado}
          onChange={(e) => {
            setFiltroEstado(e.target.value)
            setPagina(1)
          }}
        >
          <option value="">Todos los estados</option>
          <option value="borrador">Borradores</option>
          <option value="aprobada">Aprobadas</option>
          <option value="cancelada">Canceladas</option>
        </select>
      </div>

      {!lista ? (
        <p role="status">Cargando minutas…</p>
      ) : lista.results.length === 0 ? (
        <p className="vacio">No hay minutas con esos filtros.</p>
      ) : (
        <>
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Folio</th>
                <th>Título</th>
                <th>Tipo</th>
                <th>Fecha</th>
                <th>Acuerdos</th>
                <th>Estado</th>
              </tr>
            </thead>
            <tbody>
              {lista.results.map((m) => (
                <tr key={m.id}>
                  <td data-label="Folio">
                    <button type="button" className="como-enlace" onClick={() => abrir(m.id)}>
                      {m.folio}
                    </button>
                  </td>
                  <td data-label="Título">{m.titulo}</td>
                  <td data-label="Tipo">{ETIQUETA_TIPO[m.tipo]}</td>
                  <td data-label="Fecha">{soloDia(m.fecha)}</td>
                  <td data-label="Acuerdos">
                    {m.acuerdos_pendientes} pend. / {m.acuerdos_total}
                  </td>
                  <td data-label="Estado">
                    <span className={CLASE_ESTADO[m.estado]}>{ETIQUETA_ESTADO[m.estado]}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Paginacion pagina={pagina} total={lista.count} onCambio={setPagina} />
        </>
      )}

      {gestiona && creando && (
        <Panel titulo="Nueva minuta" ancho onCerrar={() => setCreando(false)}>
          <form onSubmit={guardarNueva} className="edicion-campos">
            <Campo etiqueta="Título de la junta">
              <input
                value={nueva.titulo}
                onChange={(e) => setNueva({ ...nueva, titulo: e.target.value })}
                required
              />
            </Campo>
            <Campo etiqueta="Tipo">
              <select
                value={nueva.tipo}
                onChange={(e) => setNueva({ ...nueva, tipo: e.target.value as TipoMinuta })}
              >
                {Object.entries(ETIQUETA_TIPO).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </Campo>
            <Campo etiqueta="Fecha">
              <input
                type="date"
                value={nueva.fecha}
                onChange={(e) => setNueva({ ...nueva, fecha: e.target.value })}
                required
              />
            </Campo>
            <Campo etiqueta="Hora de inicio (opcional)">
              <input
                type="time"
                value={nueva.hora_inicio}
                onChange={(e) => setNueva({ ...nueva, hora_inicio: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Hora de fin (opcional)">
              <input
                type="time"
                value={nueva.hora_fin}
                onChange={(e) => setNueva({ ...nueva, hora_fin: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Lugar (opcional)">
              <input
                value={nueva.lugar}
                onChange={(e) => setNueva({ ...nueva, lugar: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Convocó (opcional)">
              <input
                value={nueva.convoco}
                onChange={(e) => setNueva({ ...nueva, convoco: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Asistentes (uno por línea)">
              <textarea
                rows={4}
                value={nueva.asistentes}
                onChange={(e) => setNueva({ ...nueva, asistentes: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Orden del día">
              <textarea
                rows={3}
                value={nueva.orden_del_dia}
                onChange={(e) => setNueva({ ...nueva, orden_del_dia: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Resumen y puntos tratados">
              <textarea
                rows={5}
                value={nueva.resumen}
                onChange={(e) => setNueva({ ...nueva, resumen: e.target.value })}
              />
            </Campo>
            <div className="acciones">
              <button type="submit" className="btn">
                Guardar minuta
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
            <strong>{detalle.titulo}</strong>
          </p>
          <p className="ayuda">
            {ETIQUETA_TIPO[detalle.tipo]} · {soloDia(detalle.fecha)}
            {detalle.lugar ? ` · ${detalle.lugar}` : ''}
          </p>
          <div className="acciones">
            <button type="button" className="btn" onClick={() => void verPdf(detalle.id)}>
              Abrir minuta PDF
            </button>
            {gestiona && detalle.estado === 'borrador' && (
              <button
                type="button"
                className="btn secundario"
                onClick={() => void cambiarEstado('aprobar')}
              >
                Aprobar minuta
              </button>
            )}
            {gestiona && detalle.estado !== 'cancelada' && (
              <button
                type="button"
                className="btn peligro"
                onClick={() => void cambiarEstado('cancelar')}
              >
                Cancelar minuta
              </button>
            )}
          </div>

          {detalle.asistentes && (
            <section className="bloque">
              <h3>Asistentes</h3>
              <p className="texto-libre">{detalle.asistentes}</p>
            </section>
          )}
          {detalle.orden_del_dia && (
            <section className="bloque">
              <h3>Orden del día</h3>
              <p className="texto-libre">{detalle.orden_del_dia}</p>
            </section>
          )}
          {detalle.resumen && (
            <section className="bloque">
              <h3>Puntos tratados</h3>
              <p className="texto-libre">{detalle.resumen}</p>
            </section>
          )}

          <section className="bloque">
            <h3>Acuerdos ({detalle.acuerdos.length})</h3>
            {detalle.acuerdos.length === 0 ? (
              <p className="vacio">Sin acuerdos registrados.</p>
            ) : (
              <ul className="derivaciones">
                {detalle.acuerdos.map((ac) => (
                  <li key={ac.id}>
                    <strong>{ac.descripcion}</strong>
                    <span className={ac.vencido ? 'etiqueta cancelado' : CLASE_ACUERDO[ac.estado]}>
                      {ac.vencido ? 'Vencido' : ETIQUETA_ACUERDO[ac.estado]}
                    </span>
                    <span className="entero ayuda">
                      {ac.responsable_etiqueta || 'Sin responsable'}
                      {ac.fecha_limite ? ` · Límite: ${soloDia(ac.fecha_limite)}` : ''}
                    </span>
                    {gestiona && (
                      <span className="entero">
                        <button
                          type="button"
                          className="btn secundario pequeno"
                          onClick={() => void borrarAcuerdo(ac.id)}
                        >
                          Quitar
                        </button>
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            )}

            {gestiona && (
              <form onSubmit={agregarAcuerdo} className="edicion-campos">
                <Campo etiqueta="Nuevo acuerdo">
                  <textarea
                    rows={2}
                    value={nuevoAcuerdo.descripcion}
                    onChange={(e) =>
                      setNuevoAcuerdo({ ...nuevoAcuerdo, descripcion: e.target.value })
                    }
                    required
                  />
                </Campo>
                <Campo etiqueta="Responsable (usuario)">
                  <select
                    value={nuevoAcuerdo.responsable}
                    onChange={(e) =>
                      setNuevoAcuerdo({ ...nuevoAcuerdo, responsable: e.target.value })
                    }
                  >
                    <option value="">Otro o sin usuario</option>
                    {opciones?.personas.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.nombre}
                      </option>
                    ))}
                  </select>
                </Campo>
                <Campo etiqueta="Nombre del responsable (si no tiene usuario)">
                  <input
                    value={nuevoAcuerdo.responsable_nombre}
                    onChange={(e) =>
                      setNuevoAcuerdo({ ...nuevoAcuerdo, responsable_nombre: e.target.value })
                    }
                  />
                </Campo>
                <Campo etiqueta="Fecha límite (opcional)">
                  <input
                    type="date"
                    value={nuevoAcuerdo.fecha_limite}
                    onChange={(e) =>
                      setNuevoAcuerdo({ ...nuevoAcuerdo, fecha_limite: e.target.value })
                    }
                  />
                </Campo>
                <div className="acciones">
                  <button type="submit" className="btn secundario">
                    Agregar acuerdo
                  </button>
                </div>
              </form>
            )}
          </section>
        </Panel>
      )}
    </>
  )
}

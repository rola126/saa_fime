import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import { guardarArchivo } from '../api/reportes'
import type {
  EstadoOficio,
  Oficio,
  OpcionesOficios,
  Pagina,
  PlantillaOficio,
  ResumenOficios,
  SerieOficio,
} from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Campo } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import EditorOficio from '../components/oficios/EditorOficio'
import HojaOficio from '../components/oficios/HojaOficio'
import Paginacion from '../components/Paginacion'
import { manejaOficios } from '../modulos'
import { soloDia } from '../utils/fecha'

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
  ['borrador', 'Borradores'],
  ['emitido', 'Emitidos'],
  ['enviado', 'Enviados'],
  ['respondido', 'Respondidos'],
  ['cancelado', 'Cancelados'],
]

function MiniaturaFirma({ puestoId }: { puestoId: number }) {
  const [url, setUrl] = useState('')
  useEffect(() => {
    let activo = true
    let creada = ''
    api
      .blob(`/oficios/firmas/${puestoId}/`)
      .then((blob) => {
        if (!activo) return
        creada = URL.createObjectURL(blob)
        setUrl(creada)
      })
      .catch(() => {
        if (activo) setUrl('')
      })
    return () => {
      activo = false
      if (creada) URL.revokeObjectURL(creada)
    }
  }, [puestoId])
  if (!url) return <span className="ayuda">Cargando firma…</span>
  return <img src={url} alt="Firma registrada" className="firma-miniatura" />
}

export default function Oficios() {
  const { perfil } = useAuth()
  const gestiona = Boolean(perfil && manejaOficios(perfil))
  const [params, setParams] = useSearchParams()
  const [pagina, setPagina] = useState(1)
  const [lista, setLista] = useState<Pagina<Oficio> | null>(null)
  const [resumen, setResumen] = useState<ResumenOficios | null>(null)
  const [opciones, setOpciones] = useState<OpcionesOficios | null>(null)
  const [todasSeries, setTodasSeries] = useState<SerieOficio[]>([])
  const [plantillas, setPlantillas] = useState<PlantillaOficio[]>([])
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
  const [redactor, setRedactor] = useState<{ abierto: boolean; oficio: Oficio | null }>({
    abierto: false,
    oficio: null,
  })
  const [verSeries, setVerSeries] = useState(false)
  const [verMachotes, setVerMachotes] = useState(false)
  const [verFirmas, setVerFirmas] = useState(false)
  const [quitarFondo, setQuitarFondo] = useState(true)
  const [firmaVersion, setFirmaVersion] = useState(0)
  const [motivoCancel, setMotivoCancel] = useState('')
  const [nuevaSerie, setNuevaSerie] = useState({ prefijo: '', nombre: '' })
  const [machoteEdit, setMachoteEdit] = useState<PlantillaOficio | null>(null)
  const [machoteForm, setMachoteForm] = useState({
    nombre: '',
    descripcion: '',
    asunto: '',
    cuerpo: '',
  })

  const cargarBase = useCallback(async () => {
    try {
      const [res, opc, ser, tpl] = await Promise.all([
        api.get<ResumenOficios>('/oficios/resumen/'),
        api.get<OpcionesOficios>('/oficios/opciones/'),
        api.get<SerieOficio[]>('/oficios/series/'),
        api.get<PlantillaOficio[]>('/oficios/plantillas/'),
      ])
      setResumen(res)
      setOpciones(opc)
      setTodasSeries(ser)
      setPlantillas(tpl)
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

  async function alGuardarRedactor(oficio: Oficio, mensaje: string) {
    setRedactor({ abierto: false, oficio: null })
    setAviso(mensaje)
    setError('')
    await Promise.all([cargarLista(), cargarBase()])
    abrir(oficio.id)
    setDetalle(oficio)
  }

  async function emitirBorrador() {
    if (!detalle) return
    if (
      detalle.con_validacion &&
      !window.confirm(
        'Al emitir con código QR, el texto y las firmas quedarán sellados y no se podrán editar después. ¿Emitir ahora?',
      )
    ) {
      return
    }
    setError('')
    setAviso('')
    try {
      const emitido = await api.post<Oficio>(`/oficios/oficios/${detalle.id}/emitir/`, {})
      setDetalle(emitido)
      setAviso(`Oficio ${emitido.folio} emitido.`)
      await Promise.all([cargarLista(), cargarBase()])
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function duplicar() {
    if (!detalle) return
    setError('')
    setAviso('')
    try {
      const copia = await api.post<Oficio>(`/oficios/oficios/${detalle.id}/duplicar/`, {})
      setAviso('Oficio duplicado como borrador.')
      await Promise.all([cargarLista(), cargarBase()])
      cerrar()
      setRedactor({ abierto: true, oficio: copia })
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function eliminarBorrador() {
    if (!detalle) return
    if (!window.confirm('¿Eliminar este borrador de forma definitiva?')) return
    setError('')
    setAviso('')
    try {
      await api.delete(`/oficios/oficios/${detalle.id}/`)
      cerrar()
      setAviso('Borrador eliminado.')
      await Promise.all([cargarLista(), cargarBase()])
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
      setAviso(`Oficio ${actualizado.folio || 'Borrador'} actualizado.`)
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

  async function descargarDocx(oficio: Oficio) {
    setError('')
    try {
      const nombre = (oficio.folio || `borrador-${oficio.id}`).replaceAll('/', '-')
      guardarArchivo(await api.blob(`/oficios/oficios/${oficio.id}/docx/`), `oficio-${nombre}.docx`)
    } catch (err) {
      setError(primerMensaje(err))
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

  async function alternarMachote(p: PlantillaOficio) {
    setError('')
    try {
      await api.patch(`/oficios/plantillas/${p.id}/`, { activa: !p.activa })
      await cargarBase()
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function guardarEdicionMachote(e: FormEvent) {
    e.preventDefault()
    if (!machoteEdit) return
    setError('')
    try {
      await api.patch(`/oficios/plantillas/${machoteEdit.id}/`, {
        nombre: machoteForm.nombre.trim(),
        descripcion: machoteForm.descripcion.trim(),
        asunto: machoteForm.asunto.trim(),
        cuerpo: machoteForm.cuerpo,
      })
      setMachoteEdit(null)
      setAviso('Machote actualizado.')
      await cargarBase()
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function eliminarMachote(p: PlantillaOficio) {
    if (!window.confirm(`¿Eliminar el machote «${p.nombre}»?`)) return
    setError('')
    try {
      await api.delete(`/oficios/plantillas/${p.id}/`)
      if (machoteEdit?.id === p.id) setMachoteEdit(null)
      setAviso('Machote eliminado.')
      await cargarBase()
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function subirFirma(puestoId: number, archivo: File) {
    setError('')
    const forma = new FormData()
    forma.append('archivo', archivo)
    forma.append('quitar_fondo', quitarFondo ? 'true' : 'false')
    try {
      await api.postForm(`/oficios/firmas/${puestoId}/`, forma)
      setFirmaVersion((v) => v + 1)
      setAviso('Firma digital guardada.')
      await cargarBase()
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function quitarFirma(puestoId: number) {
    if (!window.confirm('¿Quitar la firma digital de este puesto?')) return
    setError('')
    try {
      await api.delete(`/oficios/firmas/${puestoId}/`)
      setFirmaVersion((v) => v + 1)
      setAviso('Firma digital eliminada.')
      await cargarBase()
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  const puestosConFirma = new Set(
    (opciones?.puestos ?? []).filter((p) => p.con_firma).map((p) => p.id),
  )

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Oficios</h1>
        <div className="acciones">
          {gestiona && (
            <>
              <button type="button" className="btn secundario" onClick={() => setVerMachotes(true)}>
                Machotes
              </button>
              <button type="button" className="btn secundario" onClick={() => setVerFirmas(true)}>
                Firmas digitales
              </button>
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
              <button
                type="button"
                className="btn"
                onClick={() => setRedactor({ abierto: true, oficio: null })}
              >
                Nuevo oficio
              </button>
            </>
          )}
        </div>
      </div>

      <p className="ayuda">
        Redactor tipo Word con vista previa oficial, borradores sin folio, múltiples firmantes o
        comisiones, código QR opcional, PDF y Word (.docx).
      </p>

      {resumen && (
        <div className="cifras">
          <div className="cifra">
            <strong>{resumen.oficios_anio}</strong>
            <span>oficios en {resumen.anio}</span>
          </div>
          <div className="cifra">
            <strong>{resumen.borradores}</strong>
            <span>borradores</span>
          </div>
          <div className={resumen.oficios_pendientes_respuesta > 0 ? 'cifra alerta' : 'cifra'}>
            <strong>{resumen.oficios_pendientes_respuesta}</strong>
            <span>con fecha límite</span>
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
                      {of.folio || `Borrador #${of.id}`}
                    </button>
                  </td>
                  <td data-label="Asunto">
                    {of.asunto}{' '}
                    <span className="ayuda">
                      · {of.tipo === 'emitido' ? 'Emitido' : 'Recibido'}
                      {of.firmantes.length > 1 ? ` · ${of.firmantes.length} firmantes` : ''}
                    </span>
                    {of.con_validacion && <span className="etiqueta beca">QR</span>}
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

      {gestiona && redactor.abierto && opciones && (
        <EditorOficio
          oficioInicial={redactor.oficio}
          opciones={opciones}
          plantillas={plantillas}
          onGuardado={(of, msg) => void alGuardarRedactor(of, msg)}
          onPlantillaCreada={() => void cargarBase()}
          onCerrar={() => setRedactor({ abierto: false, oficio: null })}
        />
      )}

      {gestiona && verMachotes && (
        <Panel titulo="Machotes de oficios" ancho onCerrar={() => setVerMachotes(false)}>
          <p className="ayuda">
            Plantillas reutilizables para no redactar desde cero. También puedes guardar cualquier
            borrador como machote desde el redactor.
          </p>
          <ul className="derivaciones">
            {plantillas.map((p) => (
              <li key={p.id}>
                <div>
                  <strong>{p.nombre}</strong>
                  {p.descripcion && <div className="ayuda">{p.descripcion}</div>}
                </div>
                <span className="acciones">
                  <button
                    type="button"
                    className="btn secundario pequeno"
                    onClick={() => {
                      setMachoteEdit(p)
                      setMachoteForm({
                        nombre: p.nombre,
                        descripcion: p.descripcion,
                        asunto: p.asunto,
                        cuerpo: p.cuerpo,
                      })
                    }}
                  >
                    Editar
                  </button>
                  <button
                    type="button"
                    className="btn secundario pequeno"
                    onClick={() => void alternarMachote(p)}
                  >
                    {p.activa ? 'Desactivar' : 'Activar'}
                  </button>
                  <button
                    type="button"
                    className="btn peligro pequeno"
                    onClick={() => void eliminarMachote(p)}
                  >
                    Eliminar
                  </button>
                </span>
              </li>
            ))}
          </ul>
          {machoteEdit && (
            <section className="bloque">
              <h3>Editar machote: {machoteEdit.nombre}</h3>
              <form onSubmit={guardarEdicionMachote} className="edicion-campos">
                <Campo etiqueta="Nombre">
                  <input
                    value={machoteForm.nombre}
                    onChange={(e) => setMachoteForm({ ...machoteForm, nombre: e.target.value })}
                    required
                  />
                </Campo>
                <Campo etiqueta="Descripción">
                  <input
                    value={machoteForm.descripcion}
                    onChange={(e) =>
                      setMachoteForm({ ...machoteForm, descripcion: e.target.value })
                    }
                  />
                </Campo>
                <Campo etiqueta="Asunto base">
                  <input
                    value={machoteForm.asunto}
                    onChange={(e) => setMachoteForm({ ...machoteForm, asunto: e.target.value })}
                  />
                </Campo>
                <Campo etiqueta="Texto base">
                  <textarea
                    rows={8}
                    value={machoteForm.cuerpo}
                    onChange={(e) => setMachoteForm({ ...machoteForm, cuerpo: e.target.value })}
                  />
                </Campo>
                <div className="acciones">
                  <button type="submit" className="btn">
                    Guardar machote
                  </button>
                  <button
                    type="button"
                    className="btn secundario"
                    onClick={() => setMachoteEdit(null)}
                  >
                    Cancelar
                  </button>
                </div>
              </form>
            </section>
          )}
        </Panel>
      )}

      {gestiona && verFirmas && opciones && (
        <Panel titulo="Firmas digitales por puesto" ancho onCerrar={() => setVerFirmas(false)}>
          <p className="ayuda">
            Sube una imagen PNG o JPG de la rúbrica. Al emitir un oficio con firma digital se guarda
            una copia exacta para que no cambie si después actualizas la firma.
          </p>
          <label className="casilla-linea">
            <input
              type="checkbox"
              checked={quitarFondo}
              onChange={(e) => setQuitarFondo(e.target.checked)}
            />
            <span>Quitar fondo blanco automáticamente al subir</span>
          </label>
          <ul className="derivaciones">
            {opciones.puestos.map((p) => (
              <li key={p.id}>
                <div>
                  <strong>{p.cargo}</strong>
                  {p.nombre && <div className="ayuda">{p.nombre}</div>}
                  {p.con_firma && (
                    <MiniaturaFirma key={`${p.id}-${firmaVersion}`} puestoId={p.id} />
                  )}
                </div>
                <span className="acciones">
                  <label className="btn secundario pequeno">
                    {p.con_firma ? 'Reemplazar firma' : 'Subir firma'}
                    <input
                      type="file"
                      accept="image/png,image/jpeg"
                      hidden
                      onChange={(e) => {
                        const f = e.target.files?.[0]
                        if (f) void subirFirma(p.id, f)
                        e.target.value = ''
                      }}
                    />
                  </label>
                  {p.con_firma && (
                    <button
                      type="button"
                      className="btn peligro pequeno"
                      onClick={() => void quitarFirma(p.id)}
                    >
                      Quitar firma
                    </button>
                  )}
                </span>
              </li>
            ))}
          </ul>
        </Panel>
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

      {detalle && (
        <Panel titulo={detalle.folio || `Borrador #${detalle.id}`} ancho onCerrar={cerrar}>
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
          {detalle.firmantes.length > 0 && (
            <p className="ayuda">
              Firmantes:{' '}
              {detalle.firmantes
                .map((f) => [f.encabezado, f.nombre || f.cargo].filter(Boolean).join(': '))
                .join(' · ')}
            </p>
          )}
          {detalle.con_validacion && detalle.codigo_visible && (
            <p className="ayuda">
              Código QR:{' '}
              <Link to={`/verificar/${detalle.codigo_visible}`}>{detalle.codigo_visible}</Link>
            </p>
          )}
          {detalle.motivo_cancelacion && (
            <p className="aviso alerta">Motivo de cancelación: {detalle.motivo_cancelacion}</p>
          )}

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
              <button
                type="button"
                className="btn secundario"
                onClick={() => void descargarDocx(detalle)}
              >
                Descargar Word (.docx)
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
              {gestiona && detalle.estado !== 'borrador' && (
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

          {gestiona && (
            <section className="bloque">
              <h3>Acciones del redactor</h3>
              <div className="acciones">
                {detalle.estado === 'borrador' && (
                  <>
                    <button
                      type="button"
                      className="btn"
                      onClick={() => {
                        const actual = detalle
                        cerrar()
                        setRedactor({ abierto: true, oficio: actual })
                      }}
                    >
                      Editar en redactor
                    </button>
                    <button
                      type="button"
                      className="btn secundario"
                      onClick={() => void emitirBorrador()}
                    >
                      Emitir y asignar folio
                    </button>
                    <button
                      type="button"
                      className="btn peligro"
                      onClick={() => void eliminarBorrador()}
                    >
                      Eliminar borrador
                    </button>
                  </>
                )}
                {detalle.editable && detalle.estado !== 'borrador' && (
                  <button
                    type="button"
                    className="btn secundario"
                    onClick={() => {
                      const actual = detalle
                      cerrar()
                      setRedactor({ abierto: true, oficio: actual })
                    }}
                  >
                    Editar oficio
                  </button>
                )}
                <button type="button" className="btn secundario" onClick={() => void duplicar()}>
                  Duplicar como borrador
                </button>
              </div>
            </section>
          )}

          {gestiona && detalle.estado !== 'borrador' && detalle.estado !== 'cancelado' && (
            <section className="bloque">
              <h3>Seguimiento</h3>
              <div className="acciones">
                {detalle.estado === 'emitido' && (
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

          <section className="bloque">
            <h3>Vista previa de la hoja</h3>
            <HojaOficio
              datos={{
                folio: detalle.folio,
                fecha: detalle.fecha,
                lugar: detalle.lugar,
                destinatario: detalle.destinatario,
                cargo_destinatario: detalle.cargo_destinatario,
                dependencia: detalle.dependencia,
                asunto: detalle.asunto,
                cuerpo: detalle.cuerpo,
                con_copia: detalle.con_copia,
                incluir_lema: detalle.incluir_lema,
                con_validacion: detalle.con_validacion,
                codigo_visible: detalle.codigo_visible,
                estado: detalle.estado,
                motivo_cancelacion: detalle.motivo_cancelacion,
                firmantes: detalle.firmantes,
              }}
              config={opciones?.config_hoja}
              puestosConFirma={puestosConFirma}
            />
          </section>
        </Panel>
      )}
    </>
  )
}

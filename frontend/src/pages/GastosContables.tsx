import { useCallback, useEffect, useState } from 'react'
import type { ChangeEvent, FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import type {
  CentroCosto,
  EstadoGasto,
  GastoDirecto,
  MedioGasto,
  Pagina,
  RubroContable,
  SalidaLibreContable,
  TipoGasto,
} from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Campo } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import Paginacion from '../components/Paginacion'
import { autorizaContabilidad, manejaContabilidad } from '../modulos'
import { comoCampo, soloDia } from '../utils/fecha'
import { pesos } from '../utils/pesos'

const CLASE_ESTADO: Record<EstadoGasto, string> = {
  pendiente: 'etiqueta pendiente',
  autorizado: 'etiqueta pagado',
  anulado: 'etiqueta cancelado',
}

const FILTROS: [string, string][] = [
  ['', 'Todos'],
  ['pendiente', 'Por autorizar'],
  ['autorizado', 'Autorizados'],
  ['sin_conciliar', 'Sin conciliar'],
  ['anulado', 'Anulados'],
]

const hoy = comoCampo()

export default function GastosContables() {
  const { perfil } = useAuth()
  const opera = Boolean(perfil && manejaContabilidad(perfil))
  const autoriza = Boolean(perfil && autorizaContabilidad(perfil))
  const [params, setParams] = useSearchParams()

  const [pagina, setPagina] = useState(1)
  const [lista, setLista] = useState<Pagina<GastoDirecto> | null>(null)
  const [rubros, setRubros] = useState<RubroContable[]>([])
  const [centros, setCentros] = useState<CentroCosto[]>([])
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')

  const [filtroEstado, setFiltroEstado] = useState('')
  const [filtroTipo, setFiltroTipo] = useState('')
  const [filtroQ, setFiltroQ] = useState('')

  const [abiertoId, setAbiertoId] = useState<number | null>(() => {
    const id = params.get('gasto')
    return id && /^\d+$/.test(id) ? Number(id) : null
  })
  const [detalle, setDetalle] = useState<GastoDirecto | null>(null)
  const [salidasLibres, setSalidasLibres] = useState<SalidaLibreContable[]>([])
  const [salidaElegida, setSalidaElegida] = useState('')
  const [motivoAnular, setMotivoAnular] = useState('')
  const [creando, setCreando] = useState(false)

  const [nuevo, setNuevo] = useState({
    tipo: 'comision' as TipoGasto,
    rubro: '',
    centro: '',
    fecha: hoy,
    monto: '',
    medio: 'cargo_banco' as MedioGasto,
    descripcion: '',
    beneficiario: '',
    rfc: '',
    folio_fiscal: '',
    folio_factura: '',
    clave: '',
    notas: '',
  })

  const cargar = useCallback(async () => {
    try {
      const q = new URLSearchParams({ page: String(pagina) })
      if (filtroEstado === 'sin_conciliar') q.set('sin_conciliar', '1')
      else if (filtroEstado) q.set('estado', filtroEstado)
      if (filtroTipo) q.set('tipo', filtroTipo)
      if (filtroQ.trim()) q.set('q', filtroQ.trim())
      const [resGastos, resRubros, resCentros] = await Promise.all([
        api.get<Pagina<GastoDirecto>>(`/contabilidad/gastos/?${q}`),
        api.get<RubroContable[]>('/contabilidad/rubros/?tipo=egreso&activo=1'),
        api.get<CentroCosto[]>('/contabilidad/centros/?activo=1'),
      ])
      setLista(resGastos)
      setRubros(resRubros)
      setCentros(resCentros)
      setError('')
    } catch (e) {
      setError(primerMensaje(e))
    }
  }, [pagina, filtroEstado, filtroTipo, filtroQ])

  useEffect(() => {
    void cargar()
  }, [cargar])

  useEffect(() => {
    if (!abiertoId) {
      setDetalle(null)
      setSalidasLibres([])
      return
    }
    api
      .get<GastoDirecto>(`/contabilidad/gastos/${abiertoId}/`)
      .then(async (g) => {
        setDetalle(g)
        setMotivoAnular('')
        setSalidaElegida('')
        if (opera && g.estado === 'autorizado' && !g.conciliado) {
          const libres = await api.get<SalidaLibreContable[]>(
            `/contabilidad/salidas-libres/?monto=${g.monto}`,
          )
          setSalidasLibres(libres)
        } else {
          setSalidasLibres([])
        }
      })
      .catch((e) => setError(primerMensaje(e)))
  }, [abiertoId, opera])

  function cerrarDetalle() {
    setAbiertoId(null)
    if (params.has('gasto')) {
      params.delete('gasto')
      setParams(params, { replace: true })
    }
  }

  async function crear(ev: FormEvent) {
    ev.preventDefault()
    setError('')
    setAviso('')
    try {
      const creado = await api.post<GastoDirecto>('/contabilidad/gastos/', {
        tipo: nuevo.tipo,
        rubro: Number(nuevo.rubro),
        centro: nuevo.centro ? Number(nuevo.centro) : null,
        fecha: nuevo.fecha,
        monto: nuevo.monto,
        medio: nuevo.medio,
        descripcion: nuevo.descripcion.trim(),
        beneficiario: nuevo.beneficiario.trim(),
        rfc: nuevo.rfc.trim(),
        folio_fiscal: nuevo.folio_fiscal.trim(),
        folio_factura: nuevo.folio_factura.trim(),
        clave: nuevo.clave.trim(),
        notas: nuevo.notas.trim(),
      })
      setCreando(false)
      setNuevo({
        tipo: 'comision',
        rubro: '',
        centro: '',
        fecha: hoy,
        monto: '',
        medio: 'cargo_banco',
        descripcion: '',
        beneficiario: '',
        rfc: '',
        folio_fiscal: '',
        folio_factura: '',
        clave: '',
        notas: '',
      })
      setAviso(
        creado.estado === 'autorizado'
          ? `Gasto ${creado.folio} registrado y autorizado.`
          : `Gasto ${creado.folio} registrado y pendiente de autorización.`,
      )
      await cargar()
      setAbiertoId(creado.id)
    } catch (e) {
      setError(primerMensaje(e))
    }
  }

  async function ejecutar(ruta: string, body?: object, msg?: string) {
    if (!detalle) return
    setError('')
    setAviso('')
    try {
      const act = await api.post<GastoDirecto>(
        `/contabilidad/gastos/${detalle.id}/${ruta}/`,
        body ?? {},
      )
      setDetalle(act)
      setMotivoAnular('')
      setSalidaElegida('')
      setAviso(msg ?? `${act.folio} actualizado.`)
      await cargar()
      if (opera && act.estado === 'autorizado' && !act.conciliado) {
        const libres = await api.get<SalidaLibreContable[]>(
          `/contabilidad/salidas-libres/?monto=${act.monto}`,
        )
        setSalidasLibres(libres)
      } else {
        setSalidasLibres([])
      }
    } catch (e) {
      setError(primerMensaje(e))
    }
  }

  async function subirPdf(ev: ChangeEvent<HTMLInputElement>) {
    const file = ev.target.files?.[0]
    if (!file || !detalle) return
    setError('')
    setAviso('')
    try {
      const fd = new FormData()
      fd.append('archivo', file)
      const act = await api.postForm<GastoDirecto>(
        `/contabilidad/gastos/${detalle.id}/comprobante/`,
        fd,
      )
      setDetalle(act)
      setAviso('Comprobante PDF guardado.')
      await cargar()
    } catch (e) {
      setError(primerMensaje(e))
    } finally {
      ev.target.value = ''
    }
  }

  async function verPdf(id: number) {
    try {
      await abrirArchivo(`/api/contabilidad/gastos/${id}/comprobante/`)
    } catch (e) {
      setError(mensajeDePdf(e))
    }
  }

  const esPropio = detalle && perfil && detalle.creado_por_username === perfil.username
  const puedeAnular =
    detalle &&
    detalle.estado !== 'anulado' &&
    (autoriza || (opera && detalle.estado === 'pendiente'))

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Gastos directos y comisiones</h1>
        {opera && (
          <button
            type="button"
            className="btn"
            onClick={() => {
              setCreando(true)
              if (!nuevo.rubro && rubros[0]) {
                setNuevo((p) => ({ ...p, rubro: String(rubros[0].id) }))
              }
            }}
          >
            Nuevo gasto o comisión
          </button>
        )}
      </div>

      <p className="ayuda">
        De la cuenta no sale efectivo: solo transferencia, cargo bancario, cheque o tarjeta.
      </p>

      {error && <p className="error">{error}</p>}
      {aviso && <p className="exito">{aviso}</p>}

      <div className="herramientas">
        <div className="chips" role="group" aria-label="Filtrar por estado">
          {FILTROS.map(([clave, texto]) => (
            <button
              key={clave}
              type="button"
              className={filtroEstado === clave ? 'chip activo' : 'chip'}
              onClick={() => {
                setFiltroEstado(clave)
                setPagina(1)
              }}
            >
              {texto}
            </button>
          ))}
        </div>
        <select
          aria-label="Filtrar por tipo"
          value={filtroTipo}
          onChange={(e) => {
            setFiltroTipo(e.target.value)
            setPagina(1)
          }}
        >
          <option value="">Todos los tipos</option>
          <option value="comision">Comisión bancaria</option>
          <option value="servicio">Servicio / suscripción</option>
          <option value="viaticos">Viáticos / evento</option>
          <option value="otro">Otro gasto con factura</option>
        </select>
        <input
          type="search"
          aria-label="Buscar gasto"
          placeholder="Buscar folio GD-, descripción, beneficiario…"
          value={filtroQ}
          onChange={(e) => {
            setFiltroQ(e.target.value)
            setPagina(1)
          }}
        />
      </div>

      {lista && lista.results.length === 0 && (
        <p className="vacio">No hay gastos registrados con estos filtros.</p>
      )}

      {lista && lista.results.length > 0 && (
        <>
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Folio</th>
                <th>Fecha</th>
                <th>Concepto / beneficiario</th>
                <th>Rubro</th>
                <th>Monto</th>
                <th>Estado</th>
              </tr>
            </thead>
            <tbody>
              {lista.results.map((g) => (
                <tr key={g.id}>
                  <td data-label="Folio">
                    <button
                      type="button"
                      className="como-enlace"
                      onClick={() => setAbiertoId(g.id)}
                    >
                      {g.folio}
                    </button>
                  </td>
                  <td data-label="Fecha">{soloDia(g.fecha)}</td>
                  <td data-label="Concepto / beneficiario">
                    {g.descripcion}
                    <div className="ayuda">
                      {g.beneficiario} · {g.tipo_texto}
                    </div>
                  </td>
                  <td data-label="Rubro">
                    {g.rubro_codigo} {g.rubro_nombre}
                    {g.centro_clave && <div className="ayuda">{g.centro_clave}</div>}
                  </td>
                  <td data-label="Monto">{pesos(g.monto)}</td>
                  <td data-label="Estado">
                    <span className={CLASE_ESTADO[g.estado]}>{g.estado_texto}</span>{' '}
                    {g.conciliado && <span className="etiqueta beca">Conciliado</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Paginacion pagina={pagina} total={lista.count} onCambio={setPagina} />
        </>
      )}

      {creando && (
        <Panel titulo="Nuevo gasto o comisión" ancho onCerrar={() => setCreando(false)}>
          <form className="edicion-campos" onSubmit={(e) => void crear(e)}>
            <Campo etiqueta="Tipo">
              <select
                value={nuevo.tipo}
                onChange={(e) => {
                  const tipo = e.target.value as TipoGasto
                  setNuevo({
                    ...nuevo,
                    tipo,
                    medio: tipo === 'comision' ? 'cargo_banco' : 'transferencia',
                  })
                }}
              >
                <option value="comision">Comisión bancaria (auto-autorizada)</option>
                <option value="servicio">Servicio / suscripción</option>
                <option value="viaticos">Viáticos / evento</option>
                <option value="otro">Otro gasto con factura</option>
              </select>
            </Campo>
            <Campo etiqueta="Rubro de egreso">
              <select
                required
                value={nuevo.rubro}
                onChange={(e) => setNuevo({ ...nuevo, rubro: e.target.value })}
              >
                <option value="">Elige uno…</option>
                {rubros.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.codigo} — {r.nombre}
                  </option>
                ))}
              </select>
            </Campo>
            <Campo etiqueta="Centro de costo (opcional)">
              <select
                value={nuevo.centro}
                onChange={(e) => setNuevo({ ...nuevo, centro: e.target.value })}
              >
                <option value="">Sin asignar</option>
                {centros.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.clave} — {c.nombre}
                  </option>
                ))}
              </select>
            </Campo>
            <Campo etiqueta="Fecha">
              <input
                type="date"
                required
                value={nuevo.fecha}
                onChange={(e) => setNuevo({ ...nuevo, fecha: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Monto">
              <input
                type="number"
                step="0.01"
                min="0.01"
                required
                value={nuevo.monto}
                onChange={(e) => setNuevo({ ...nuevo, monto: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Medio de pago">
              <select
                value={nuevo.medio}
                onChange={(e) => setNuevo({ ...nuevo, medio: e.target.value as MedioGasto })}
              >
                <option value="transferencia">Transferencia</option>
                <option value="cargo_banco">Cargo automático del banco</option>
                <option value="cheque">Cheque</option>
                <option value="tarjeta">Tarjeta</option>
              </select>
            </Campo>
            <Campo etiqueta="Descripción">
              <input
                type="text"
                required
                maxLength={250}
                value={nuevo.descripcion}
                onChange={(e) => setNuevo({ ...nuevo, descripcion: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Beneficiario / banco">
              <input
                type="text"
                required
                maxLength={200}
                value={nuevo.beneficiario}
                onChange={(e) => setNuevo({ ...nuevo, beneficiario: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="RFC (opcional)">
              <input
                type="text"
                maxLength={13}
                value={nuevo.rfc}
                onChange={(e) => setNuevo({ ...nuevo, rfc: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Folio fiscal / UUID (opcional)">
              <input
                type="text"
                maxLength={36}
                value={nuevo.folio_fiscal}
                onChange={(e) => setNuevo({ ...nuevo, folio_fiscal: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Folio de factura (opcional)">
              <input
                type="text"
                maxLength={40}
                value={nuevo.folio_factura}
                onChange={(e) => setNuevo({ ...nuevo, folio_factura: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Clave de rastreo / cheque (opcional)">
              <input
                type="text"
                maxLength={40}
                value={nuevo.clave}
                onChange={(e) => setNuevo({ ...nuevo, clave: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Notas (opcional)">
              <textarea
                rows={2}
                maxLength={400}
                value={nuevo.notas}
                onChange={(e) => setNuevo({ ...nuevo, notas: e.target.value })}
              />
            </Campo>
            <div className="acciones">
              <button type="submit" className="btn">
                Guardar gasto
              </button>
              <button type="button" className="btn secundario" onClick={() => setCreando(false)}>
                Cancelar
              </button>
            </div>
          </form>
        </Panel>
      )}

      {detalle && (
        <Panel titulo={`${detalle.folio} · ${detalle.descripcion}`} ancho onCerrar={cerrarDetalle}>
          <div className="bloque">
            <p>
              <span className={CLASE_ESTADO[detalle.estado]}>{detalle.estado_texto}</span>{' '}
              {detalle.conciliado && <span className="etiqueta beca">Conciliado</span>}
            </p>
            <p>
              <strong>Monto:</strong> {pesos(detalle.monto)} · <strong>Fecha:</strong>{' '}
              {soloDia(detalle.fecha)}
            </p>
            <p>
              <strong>Rubro:</strong> {detalle.rubro_codigo} {detalle.rubro_nombre}
              {detalle.centro_nombre ? ` · ${detalle.centro_nombre}` : ''}
            </p>
            <p>
              <strong>Beneficiario:</strong> {detalle.beneficiario}
              {detalle.rfc ? ` (${detalle.rfc})` : ''}
            </p>
            <p>
              <strong>Medio:</strong> {detalle.medio_texto} · <strong>Tipo:</strong>{' '}
              {detalle.tipo_texto}
            </p>
            {(detalle.folio_fiscal || detalle.folio_factura) && (
              <p>
                <strong>Factura / UUID:</strong> {detalle.folio_factura || '—'}{' '}
                {detalle.folio_fiscal}
              </p>
            )}
            <p className="ayuda">
              Registró: {detalle.creado_por_nombre}
              {detalle.autorizado_por_nombre ? ` · Autorizó: ${detalle.autorizado_por_nombre}` : ''}
            </p>
            {detalle.motivo_anulacion && (
              <p className="error">Anulado: {detalle.motivo_anulacion}</p>
            )}
          </div>

          <div className="bloque">
            <h3>Comprobante PDF</h3>
            <div className="acciones">
              {detalle.con_comprobante ? (
                <button
                  type="button"
                  className="btn secundario"
                  onClick={() => void verPdf(detalle.id)}
                >
                  Ver PDF ({detalle.comprobante_nombre || 'comprobante.pdf'})
                </button>
              ) : (
                <span className="ayuda">Sin comprobante PDF todavía.</span>
              )}
              {opera && (
                <label className="btn secundario">
                  Subir PDF
                  <input
                    type="file"
                    accept="application/pdf"
                    hidden
                    onChange={(e) => void subirPdf(e)}
                  />
                </label>
              )}
            </div>
          </div>

          {autoriza && detalle.estado === 'pendiente' && (
            <div className="bloque">
              <h3>Autorización</h3>
              {esPropio && !perfil?.es_admin ? (
                <p className="ayuda">
                  Registraste este gasto: otra persona con permiso de autorizar debe aprobarlo.
                </p>
              ) : (
                <button
                  type="button"
                  className="btn"
                  onClick={() => void ejecutar('aprobar', undefined, 'Gasto directo autorizado.')}
                >
                  Autorizar gasto
                </button>
              )}
            </div>
          )}

          {opera && detalle.estado === 'autorizado' && (
            <div className="bloque">
              <h3>Conciliación con banco</h3>
              {detalle.conciliado && detalle.salida_info ? (
                <>
                  <p>
                    Ligado a salida del <strong>{soloDia(detalle.salida_info.fecha)}</strong> (
                    {pesos(detalle.salida_info.monto)}): {detalle.salida_info.descripcion}
                  </p>
                  <button
                    type="button"
                    className="btn secundario"
                    onClick={() =>
                      void ejecutar('desconciliar-salida', undefined, 'Salida bancaria liberada.')
                    }
                  >
                    Desconciliar salida
                  </button>
                </>
              ) : (
                <>
                  {salidasLibres.length === 0 ? (
                    <p className="ayuda">
                      No hay salidas bancarias sin conciliar por {pesos(detalle.monto)}.
                    </p>
                  ) : (
                    <div className="edicion-campos">
                      <Campo etiqueta="Salida bancaria del mismo monto">
                        <select
                          value={salidaElegida}
                          onChange={(e) => setSalidaElegida(e.target.value)}
                        >
                          <option value="">Elige una…</option>
                          {salidasLibres.map((s) => (
                            <option key={s.id} value={s.id}>
                              {soloDia(s.fecha)} · {pesos(s.monto)} · {s.descripcion}
                            </option>
                          ))}
                        </select>
                      </Campo>
                      <button
                        type="button"
                        className="btn"
                        disabled={!salidaElegida}
                        onClick={() =>
                          void ejecutar(
                            'conciliar-salida',
                            { salida: Number(salidaElegida) },
                            'Gasto conciliado con el banco.',
                          )
                        }
                      >
                        Conciliar con salida
                      </button>
                    </div>
                  )}
                  <ConciliarGastoManual
                    key={detalle.id}
                    fechaMin={detalle.fecha}
                    claveInicial={detalle.clave || ''}
                    onConfirmar={(datos) =>
                      ejecutar('conciliar-manual', datos, 'Gasto conciliado manualmente.')
                    }
                  />
                </>
              )}
            </div>
          )}

          {puedeAnular && (
            <div className="bloque">
              <h3>Anular gasto</h3>
              <div className="edicion-campos">
                <Campo etiqueta="Motivo de anulación">
                  <input
                    type="text"
                    value={motivoAnular}
                    onChange={(e) => setMotivoAnular(e.target.value)}
                    placeholder="Indica por qué se anula"
                  />
                </Campo>
                <button
                  type="button"
                  className="btn secundario"
                  onClick={() =>
                    void ejecutar('anular', { motivo: motivoAnular }, 'Gasto anulado.')
                  }
                >
                  Anular gasto
                </button>
              </div>
            </div>
          )}
        </Panel>
      )}
    </>
  )
}

function ConciliarGastoManual({
  fechaMin,
  claveInicial,
  onConfirmar,
}: {
  fechaMin: string
  claveInicial: string
  onConfirmar: (datos: { fecha: string; descripcion: string }) => Promise<void>
}) {
  const [abierto, setAbierto] = useState(false)
  const [fecha, setFecha] = useState(fechaMin)
  const [descripcion, setDescripcion] = useState(claveInicial)
  const [guardando, setGuardando] = useState(false)

  if (!abierto) {
    return (
      <div className="acciones" style={{ marginTop: '0.75rem' }}>
        <button type="button" className="btn secundario" onClick={() => setAbierto(true)}>
          Conciliar manual
        </button>
      </div>
    )
  }

  return (
    <form
      className="edicion-campos"
      style={{ marginTop: '0.75rem' }}
      onSubmit={async (e) => {
        e.preventDefault()
        setGuardando(true)
        await onConfirmar({ fecha, descripcion: descripcion.trim() })
        setGuardando(false)
        setAbierto(false)
      }}
    >
      <Campo etiqueta="Fecha en el banco">
        <input
          type="date"
          required
          min={fechaMin}
          max={hoy}
          value={fecha}
          onChange={(e) => setFecha(e.target.value)}
        />
      </Campo>
      <Campo etiqueta="Referencia o nota del banco (opcional)">
        <input
          type="text"
          maxLength={500}
          value={descripcion}
          onChange={(e) => setDescripcion(e.target.value)}
          placeholder="Ej. cargo visto en banca en línea"
        />
      </Campo>
      <div className="acciones">
        <button type="submit" className="btn" disabled={guardando}>
          Confirmar conciliación manual
        </button>
        <button type="button" className="btn secundario" onClick={() => setAbierto(false)}>
          Cancelar
        </button>
      </div>
    </form>
  )
}

import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import type { CentroCosto, ClasificacionData, RubroContable, TipoRubro } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Campo } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import { manejaContabilidad } from '../modulos'
import { soloDia } from '../utils/fecha'
import { pesos } from '../utils/pesos'

type Pestana = 'ordenes' | 'conceptos' | 'rubros' | 'centros'

export default function ClasificacionContable() {
  const { perfil } = useAuth()
  const opera = Boolean(perfil && manejaContabilidad(perfil))

  const [tab, setTab] = useState<Pestana>('ordenes')
  const [clasif, setClasif] = useState<ClasificacionData | null>(null)
  const [rubros, setRubros] = useState<RubroContable[]>([])
  const [centros, setCentros] = useState<CentroCosto[]>([])
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')

  const [ordenSel, setOrdenSel] = useState<Record<number, { rubro: string; centro: string }>>({})
  const [conceptoSel, setConceptoSel] = useState<Record<number, string>>({})

  const [panelRubro, setPanelRubro] = useState(false)
  const [rubroEdit, setRubroEdit] = useState<number | null>(null)
  const [rubroForm, setRubroForm] = useState({
    codigo: '',
    nombre: '',
    tipo: 'egreso' as TipoRubro,
    descripcion: '',
    orden: '1',
    activo: true,
  })

  const [panelCentro, setPanelCentro] = useState(false)
  const [centroEdit, setCentroEdit] = useState<number | null>(null)
  const [centroForm, setCentroForm] = useState({
    clave: '',
    nombre: '',
    orden: '1',
    activo: true,
  })

  const cargar = useCallback(async () => {
    try {
      const [cl, rb, ct] = await Promise.all([
        api.get<ClasificacionData>('/contabilidad/clasificacion/'),
        api.get<RubroContable[]>('/contabilidad/rubros/'),
        api.get<CentroCosto[]>('/contabilidad/centros/'),
      ])
      setClasif(cl)
      setRubros(rb)
      setCentros(ct)
      setOrdenSel(
        Object.fromEntries(
          cl.ordenes.map((o) => [
            o.id,
            { rubro: o.rubro ? String(o.rubro) : '', centro: o.centro ? String(o.centro) : '' },
          ]),
        ),
      )
      setConceptoSel(
        Object.fromEntries(cl.conceptos.map((c) => [c.id, c.rubro ? String(c.rubro) : ''])),
      )
      setError('')
    } catch (e) {
      setError(primerMensaje(e))
    }
  }, [])

  useEffect(() => {
    void cargar()
  }, [cargar])

  const rubrosIngreso = rubros.filter((r) => r.tipo === 'ingreso' && r.activo)
  const rubrosEgreso = rubros.filter((r) => r.tipo === 'egreso' && r.activo)
  const centrosActivos = centros.filter((c) => c.activo)

  async function guardarOrden(ordenId: number) {
    const sel = ordenSel[ordenId]
    if (!sel?.rubro) return
    setError('')
    setAviso('')
    try {
      await api.post('/contabilidad/clasificacion/orden/', {
        orden: ordenId,
        rubro: Number(sel.rubro),
        centro: sel.centro ? Number(sel.centro) : null,
      })
      setAviso('Clasificación de la orden guardada.')
      await cargar()
    } catch (e) {
      setError(primerMensaje(e))
    }
  }

  async function guardarConcepto(conceptoId: number) {
    const rubroId = conceptoSel[conceptoId]
    if (!rubroId) return
    setError('')
    setAviso('')
    try {
      await api.post('/contabilidad/clasificacion/concepto/', {
        concepto: conceptoId,
        rubro: Number(rubroId),
      })
      setAviso('Clasificación del concepto guardada.')
      await cargar()
    } catch (e) {
      setError(primerMensaje(e))
    }
  }

  async function guardarRubro(ev: FormEvent) {
    ev.preventDefault()
    setError('')
    setAviso('')
    const cuerpo = {
      codigo: rubroForm.codigo.trim(),
      nombre: rubroForm.nombre.trim(),
      tipo: rubroForm.tipo,
      descripcion: rubroForm.descripcion.trim(),
      orden: Number(rubroForm.orden) || 1,
      activo: rubroForm.activo,
    }
    try {
      if (rubroEdit) {
        await api.patch(`/contabilidad/rubros/${rubroEdit}/`, cuerpo)
        setAviso('Rubro actualizado.')
      } else {
        await api.post('/contabilidad/rubros/', cuerpo)
        setAviso('Rubro agregado.')
      }
      setPanelRubro(false)
      await cargar()
    } catch (e) {
      setError(primerMensaje(e))
    }
  }

  async function guardarCentro(ev: FormEvent) {
    ev.preventDefault()
    setError('')
    setAviso('')
    const cuerpo = {
      clave: centroForm.clave.trim(),
      nombre: centroForm.nombre.trim(),
      orden: Number(centroForm.orden) || 1,
      activo: centroForm.activo,
    }
    try {
      if (centroEdit) {
        await api.patch(`/contabilidad/centros/${centroEdit}/`, cuerpo)
        setAviso('Centro de costo actualizado.')
      } else {
        await api.post('/contabilidad/centros/', cuerpo)
        setAviso('Centro de costo agregado.')
      }
      setPanelCentro(false)
      await cargar()
    } catch (e) {
      setError(primerMensaje(e))
    }
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Rubros y clasificación contable</h1>
        {opera && tab === 'rubros' && (
          <button
            type="button"
            className="btn"
            onClick={() => {
              setRubroEdit(null)
              setRubroForm({
                codigo: '',
                nombre: '',
                tipo: 'egreso',
                descripcion: '',
                orden: '1',
                activo: true,
              })
              setPanelRubro(true)
            }}
          >
            Agregar rubro
          </button>
        )}
        {opera && tab === 'centros' && (
          <button
            type="button"
            className="btn"
            onClick={() => {
              setCentroEdit(null)
              setCentroForm({ clave: '', nombre: '', orden: '1', activo: true })
              setPanelCentro(true)
            }}
          >
            Agregar centro
          </button>
        )}
      </div>

      {error && <p className="error">{error}</p>}
      {aviso && <p className="exito">{aviso}</p>}

      <div className="herramientas">
        <div className="chips" role="tablist" aria-label="Secciones de clasificación">
          {(
            [
              ['ordenes', 'Órdenes de compra'],
              ['conceptos', 'Conceptos de ingresos'],
              ['rubros', 'Rubros contables'],
              ['centros', 'Centros de costo'],
            ] as [Pestana, string][]
          ).map(([clave, texto]) => (
            <button
              key={clave}
              type="button"
              role="tab"
              aria-selected={tab === clave}
              className={tab === clave ? 'chip activo' : 'chip'}
              onClick={() => setTab(clave)}
            >
              {texto}
            </button>
          ))}
        </div>
      </div>

      {tab === 'ordenes' &&
        clasif &&
        (clasif.ordenes.length === 0 ? (
          <p className="vacio">No hay órdenes de compra autorizadas.</p>
        ) : (
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Orden</th>
                <th>Proveedor</th>
                <th>Total</th>
                <th>Rubro de egreso</th>
                <th>Centro de costo</th>
                {opera && <th>Acción</th>}
              </tr>
            </thead>
            <tbody>
              {clasif.ordenes.map((o) => {
                const sel = ordenSel[o.id] ?? { rubro: '', centro: '' }
                return (
                  <tr key={o.id}>
                    <td data-label="Orden">
                      {o.folio}
                      <div className="ayuda">{soloDia(o.creada)}</div>
                    </td>
                    <td data-label="Proveedor">{o.proveedor}</td>
                    <td data-label="Total">{pesos(o.total)}</td>
                    <td data-label="Rubro de egreso">
                      {opera ? (
                        <select
                          aria-label={`Rubro de ${o.folio}`}
                          value={sel.rubro}
                          onChange={(e) =>
                            setOrdenSel((prev) => ({
                              ...prev,
                              [o.id]: { ...sel, rubro: e.target.value },
                            }))
                          }
                        >
                          <option value="">Sin clasificar</option>
                          {rubrosEgreso.map((r) => (
                            <option key={r.id} value={r.id}>
                              {r.codigo} — {r.nombre}
                            </option>
                          ))}
                        </select>
                      ) : (
                        o.rubro_codigo || 'Sin clasificar'
                      )}
                    </td>
                    <td data-label="Centro de costo">
                      {opera ? (
                        <select
                          aria-label={`Centro de ${o.folio}`}
                          value={sel.centro}
                          onChange={(e) =>
                            setOrdenSel((prev) => ({
                              ...prev,
                              [o.id]: { ...sel, centro: e.target.value },
                            }))
                          }
                        >
                          <option value="">Sin centro</option>
                          {centrosActivos.map((c) => (
                            <option key={c.id} value={c.id}>
                              {c.clave} — {c.nombre}
                            </option>
                          ))}
                        </select>
                      ) : (
                        o.centro_clave || '—'
                      )}
                    </td>
                    {opera && (
                      <td data-label="Acción">
                        <button
                          type="button"
                          className="btn secundario"
                          disabled={!sel.rubro}
                          onClick={() => void guardarOrden(o.id)}
                        >
                          Guardar
                        </button>
                      </td>
                    )}
                  </tr>
                )
              })}
            </tbody>
          </table>
        ))}

      {tab === 'conceptos' &&
        clasif &&
        (clasif.conceptos.length === 0 ? (
          <p className="vacio">No hay conceptos activos de ingreso.</p>
        ) : (
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Concepto</th>
                <th>Clave</th>
                <th>Rubro de ingreso</th>
                {opera && <th>Acción</th>}
              </tr>
            </thead>
            <tbody>
              {clasif.conceptos.map((c) => (
                <tr key={c.id}>
                  <td data-label="Concepto">{c.nombre}</td>
                  <td data-label="Clave">{c.clave ?? '—'}</td>
                  <td data-label="Rubro de ingreso">
                    {opera ? (
                      <select
                        aria-label={`Rubro de ${c.nombre}`}
                        value={conceptoSel[c.id] ?? ''}
                        onChange={(e) =>
                          setConceptoSel((prev) => ({ ...prev, [c.id]: e.target.value }))
                        }
                      >
                        <option value="">Sin clasificar</option>
                        {rubrosIngreso.map((r) => (
                          <option key={r.id} value={r.id}>
                            {r.codigo} — {r.nombre}
                          </option>
                        ))}
                      </select>
                    ) : c.rubro_codigo ? (
                      `${c.rubro_codigo} ${c.rubro_nombre}`
                    ) : (
                      'Sin clasificar'
                    )}
                  </td>
                  {opera && (
                    <td data-label="Acción">
                      <button
                        type="button"
                        className="btn secundario"
                        disabled={!conceptoSel[c.id]}
                        onClick={() => void guardarConcepto(c.id)}
                      >
                        Guardar
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        ))}

      {tab === 'rubros' && (
        <table className="tabla-responsiva">
          <thead>
            <tr>
              <th>Código</th>
              <th>Nombre</th>
              <th>Tipo</th>
              <th>Estado</th>
            </tr>
          </thead>
          <tbody>
            {rubros.map((r) => (
              <tr key={r.id}>
                <td data-label="Código">
                  {opera ? (
                    <button
                      type="button"
                      className="como-enlace"
                      onClick={() => {
                        setRubroEdit(r.id)
                        setRubroForm({
                          codigo: r.codigo,
                          nombre: r.nombre,
                          tipo: r.tipo,
                          descripcion: r.descripcion,
                          orden: String(r.orden),
                          activo: r.activo,
                        })
                        setPanelRubro(true)
                      }}
                    >
                      {r.codigo}
                    </button>
                  ) : (
                    r.codigo
                  )}
                </td>
                <td data-label="Nombre">{r.nombre}</td>
                <td data-label="Tipo">
                  <span className={r.tipo === 'ingreso' ? 'etiqueta pagado' : 'etiqueta pendiente'}>
                    {r.tipo_texto}
                  </span>
                </td>
                <td data-label="Estado">
                  <span className={r.activo ? 'etiqueta pagado' : 'etiqueta cancelado'}>
                    {r.activo ? 'Activo' : 'Inactivo'}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {tab === 'centros' && (
        <table className="tabla-responsiva">
          <thead>
            <tr>
              <th>Clave</th>
              <th>Nombre</th>
              <th>Estado</th>
            </tr>
          </thead>
          <tbody>
            {centros.map((c) => (
              <tr key={c.id}>
                <td data-label="Clave">
                  {opera ? (
                    <button
                      type="button"
                      className="como-enlace"
                      onClick={() => {
                        setCentroEdit(c.id)
                        setCentroForm({
                          clave: c.clave,
                          nombre: c.nombre,
                          orden: String(c.orden),
                          activo: c.activo,
                        })
                        setPanelCentro(true)
                      }}
                    >
                      {c.clave}
                    </button>
                  ) : (
                    c.clave
                  )}
                </td>
                <td data-label="Nombre">{c.nombre}</td>
                <td data-label="Estado">
                  <span className={c.activo ? 'etiqueta pagado' : 'etiqueta cancelado'}>
                    {c.activo ? 'Activo' : 'Inactivo'}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {panelRubro && (
        <Panel
          titulo={rubroEdit ? 'Editar rubro contable' : 'Agregar rubro contable'}
          ancho
          onCerrar={() => setPanelRubro(false)}
        >
          <form className="edicion-campos" onSubmit={(e) => void guardarRubro(e)}>
            <Campo etiqueta="Código">
              <input
                type="text"
                required
                maxLength={20}
                value={rubroForm.codigo}
                onChange={(e) => setRubroForm({ ...rubroForm, codigo: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Nombre">
              <input
                type="text"
                required
                maxLength={140}
                value={rubroForm.nombre}
                onChange={(e) => setRubroForm({ ...rubroForm, nombre: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Tipo">
              <select
                value={rubroForm.tipo}
                onChange={(e) => setRubroForm({ ...rubroForm, tipo: e.target.value as TipoRubro })}
              >
                <option value="ingreso">Ingreso</option>
                <option value="egreso">Egreso</option>
              </select>
            </Campo>
            <Campo etiqueta="Orden">
              <input
                type="number"
                min={1}
                value={rubroForm.orden}
                onChange={(e) => setRubroForm({ ...rubroForm, orden: e.target.value })}
              />
            </Campo>
            <label className="casilla">
              <input
                type="checkbox"
                checked={rubroForm.activo}
                onChange={(e) => setRubroForm({ ...rubroForm, activo: e.target.checked })}
              />{' '}
              Activo
            </label>
            <div className="acciones">
              <button type="submit" className="btn">
                Guardar
              </button>
              <button type="button" className="btn secundario" onClick={() => setPanelRubro(false)}>
                Cancelar
              </button>
            </div>
          </form>
        </Panel>
      )}

      {panelCentro && (
        <Panel
          titulo={centroEdit ? 'Editar centro de costo' : 'Agregar centro de costo'}
          ancho
          onCerrar={() => setPanelCentro(false)}
        >
          <form className="edicion-campos" onSubmit={(e) => void guardarCentro(e)}>
            <Campo etiqueta="Clave">
              <input
                type="text"
                required
                maxLength={20}
                value={centroForm.clave}
                onChange={(e) => setCentroForm({ ...centroForm, clave: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Nombre">
              <input
                type="text"
                required
                maxLength={120}
                value={centroForm.nombre}
                onChange={(e) => setCentroForm({ ...centroForm, nombre: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Orden">
              <input
                type="number"
                min={1}
                value={centroForm.orden}
                onChange={(e) => setCentroForm({ ...centroForm, orden: e.target.value })}
              />
            </Campo>
            <label className="casilla">
              <input
                type="checkbox"
                checked={centroForm.activo}
                onChange={(e) => setCentroForm({ ...centroForm, activo: e.target.checked })}
              />{' '}
              Activo
            </label>
            <div className="acciones">
              <button type="submit" className="btn">
                Guardar
              </button>
              <button
                type="button"
                className="btn secundario"
                onClick={() => setPanelCentro(false)}
              >
                Cancelar
              </button>
            </div>
          </form>
        </Panel>
      )}
    </>
  )
}

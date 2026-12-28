import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import { fechaISO, guardarArchivo } from '../api/reportes'
import type { CierreMensual, EstadoFinanciero } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Campo } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import { autorizaContabilidad, manejaContabilidad } from '../modulos'
import { soloDia } from '../utils/fecha'
import { pesos } from '../utils/pesos'

function rangoInicial(): [string, string] {
  const hoy = new Date()
  return [fechaISO(new Date(hoy.getFullYear(), hoy.getMonth(), 1)), fechaISO(hoy)]
}

function Barras({
  filas,
  claveCampo,
}: {
  filas: { codigo?: string; clave?: string; nombre: string; total: string }[]
  claveCampo: 'codigo' | 'clave'
}) {
  if (filas.length === 0) return <p className="vacio">Sin movimientos en este periodo.</p>
  const max = Math.max(...filas.map((f) => Math.abs(Number(f.total))), 1)
  return (
    <ul className="barras">
      {filas.map((f) => {
        const valor = Number(f.total)
        const pct = Math.max(2, Math.round((Math.abs(valor) / max) * 100))
        return (
          <li key={`${f[claveCampo]}-${f.nombre}`}>
            <span>
              <strong>{f[claveCampo]}</strong> {f.nombre}
            </span>
            <div className="barra">
              <div style={{ width: `${pct}%` }} />
            </div>
            <strong>{pesos(f.total)}</strong>
          </li>
        )
      })}
    </ul>
  )
}

export default function Contabilidad() {
  const { perfil } = useAuth()
  const opera = Boolean(perfil && manejaContabilidad(perfil))
  const autoriza = Boolean(perfil && autorizaContabilidad(perfil))

  const [inicial] = useState(rangoInicial)
  const [desde, setDesde] = useState(inicial[0])
  const [hasta, setHasta] = useState(inicial[1])
  const [datos, setDatos] = useState<EstadoFinanciero | null>(null)
  const [cierres, setCierres] = useState<CierreMensual[]>([])
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')
  const [bajando, setBajando] = useState(false)

  const [cerrando, setCerrando] = useState(false)
  const hoyDate = new Date()
  const [cierreForm, setCierreForm] = useState({
    anio: String(hoyDate.getFullYear()),
    mes: String(hoyDate.getMonth() + 1),
    notas: '',
  })
  const [reabriendo, setReabriendo] = useState<CierreMensual | null>(null)
  const [motivoReabrir, setMotivoReabrir] = useState('')

  const cargar = useCallback(async () => {
    if (!desde || !hasta) return
    try {
      const q = new URLSearchParams({ desde, hasta })
      const [est, cis] = await Promise.all([
        api.get<EstadoFinanciero>(`/contabilidad/estado/?${q}`),
        api.get<CierreMensual[]>('/contabilidad/cierres/'),
      ])
      setDatos(est)
      setCierres(cis)
      setError('')
    } catch (e) {
      setError(primerMensaje(e))
    }
  }, [desde, hasta])

  useEffect(() => {
    void cargar()
  }, [cargar])

  function ponerAtajo(tipo: 'mes' | 'anterior' | 'semestre' | 'anio') {
    const hoy = new Date()
    if (tipo === 'mes') {
      setDesde(fechaISO(new Date(hoy.getFullYear(), hoy.getMonth(), 1)))
      setHasta(fechaISO(hoy))
    } else if (tipo === 'anterior') {
      setDesde(fechaISO(new Date(hoy.getFullYear(), hoy.getMonth() - 1, 1)))
      setHasta(fechaISO(new Date(hoy.getFullYear(), hoy.getMonth(), 0)))
    } else if (tipo === 'semestre') {
      const mes = hoy.getMonth() <= 6 ? 0 : 7
      setDesde(fechaISO(new Date(hoy.getFullYear(), mes, 1)))
      setHasta(fechaISO(hoy))
    } else {
      setDesde(fechaISO(new Date(hoy.getFullYear(), 0, 1)))
      setHasta(fechaISO(hoy))
    }
  }

  async function descargarPdf() {
    setError('')
    try {
      const q = new URLSearchParams({ desde, hasta })
      await abrirArchivo(`/api/contabilidad/estado.pdf?${q}`)
    } catch (e) {
      setError(mensajeDePdf(e))
    }
  }

  async function descargarExcel() {
    setBajando(true)
    setError('')
    try {
      const q = new URLSearchParams({ desde, hasta })
      const blob = await api.blob(`/contabilidad/estado.xlsx?${q}`)
      guardarArchivo(blob, `contabilidad-${desde}-${hasta}.xlsx`)
    } catch (e) {
      setError(primerMensaje(e))
    } finally {
      setBajando(false)
    }
  }

  async function cerrarMes(ev: FormEvent) {
    ev.preventDefault()
    setError('')
    setAviso('')
    try {
      await api.post('/contabilidad/cierres/cerrar/', {
        anio: Number(cierreForm.anio),
        mes: Number(cierreForm.mes),
        notas: cierreForm.notas.trim(),
      })
      setCerrando(false)
      setCierreForm((p) => ({ ...p, notas: '' }))
      setAviso('Mes cerrado contablemente.')
      await cargar()
    } catch (e) {
      setError(primerMensaje(e))
    }
  }

  async function confirmarReabrir(ev: FormEvent) {
    ev.preventDefault()
    if (!reabriendo) return
    setError('')
    setAviso('')
    try {
      await api.post(`/contabilidad/cierres/${reabriendo.id}/reabrir/`, {
        motivo: motivoReabrir.trim(),
      })
      setReabriendo(null)
      setMotivoReabrir('')
      setAviso('Mes reabierto.')
      await cargar()
    } catch (e) {
      setError(primerMensaje(e))
    }
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Contabilidad de la FIME</h1>
        <div className="acciones">
          <button type="button" className="btn secundario" onClick={() => void descargarPdf()}>
            Descargar PDF
          </button>
          {(opera || autoriza) && (
            <button
              type="button"
              className="btn secundario"
              disabled={bajando}
              onClick={() => void descargarExcel()}
            >
              {bajando ? 'Exportando…' : 'Descargar Excel'}
            </button>
          )}
          {opera && (
            <button type="button" className="btn" onClick={() => setCerrando(true)}>
              Cerrar mes
            </button>
          )}
        </div>
      </div>

      <div className="herramientas">
        <label>
          Desde
          <input type="date" value={desde} onChange={(e) => setDesde(e.target.value)} />
        </label>
        <label>
          Hasta
          <input type="date" value={hasta} onChange={(e) => setHasta(e.target.value)} />
        </label>
        <div className="chips" role="group" aria-label="Periodos rápidos">
          <button type="button" className="chip" onClick={() => ponerAtajo('mes')}>
            Este mes
          </button>
          <button type="button" className="chip" onClick={() => ponerAtajo('anterior')}>
            Mes anterior
          </button>
          <button type="button" className="chip" onClick={() => ponerAtajo('semestre')}>
            Este semestre
          </button>
          <button type="button" className="chip" onClick={() => ponerAtajo('anio')}>
            Este año
          </button>
        </div>
      </div>

      {error && <p className="error">{error}</p>}
      {aviso && <p className="exito">{aviso}</p>}

      {datos && (
        <>
          <div className="cifras">
            <div className="cifra">
              <strong>{pesos(datos.ingresos_total)}</strong>
              <span>ingresos registrados</span>
            </div>
            <div className="cifra">
              <strong>{pesos(datos.egresos_total)}</strong>
              <span>
                egresos (compras {pesos(datos.egresos_compras)} + directos{' '}
                {pesos(datos.egresos_directos)})
              </span>
            </div>
            <div className={Number(datos.resultado_neto) < 0 ? 'cifra alerta' : 'cifra'}>
              <strong>{pesos(datos.resultado_neto)}</strong>
              <span>resultado neto</span>
            </div>
            <div
              className={
                datos.gastos_por_autorizar > 0 ||
                datos.conceptos_sin_rubro + datos.ordenes_sin_rubro > 0
                  ? 'cifra alerta'
                  : 'cifra'
              }
            >
              <strong>{datos.gastos_por_autorizar}</strong>
              <span>
                gastos por autorizar ({datos.conceptos_sin_rubro + datos.ordenes_sin_rubro} sin
                clasificar)
              </span>
            </div>
          </div>

          <section className="bloque">
            <h2>Conciliación bancaria en el periodo</h2>
            <p className="ayuda">
              Depósitos en banco: <strong>{pesos(datos.ingresos_banco)}</strong> (
              {datos.depositos_por_conciliar} por conciliar). Salidas en banco:{' '}
              <strong>{pesos(datos.egresos_banco)}</strong> ({datos.salidas_por_conciliar} por
              conciliar).
            </p>
          </section>

          <section>
            <h2>Ingresos por rubro</h2>
            <Barras filas={datos.por_rubro_ingreso} claveCampo="codigo" />
          </section>

          <section>
            <h2>Egresos por rubro</h2>
            <Barras filas={datos.por_rubro_egreso} claveCampo="codigo" />
          </section>

          <section>
            <h2>Egresos por centro de costo</h2>
            <Barras filas={datos.por_centro} claveCampo="clave" />
          </section>

          {datos.por_mes.length > 0 && (
            <section>
              <h2>Flujo mensual</h2>
              <table className="tabla-responsiva">
                <thead>
                  <tr>
                    <th>Mes</th>
                    <th>Ingresos</th>
                    <th>Egresos</th>
                    <th>Resultado neto</th>
                  </tr>
                </thead>
                <tbody>
                  {datos.por_mes.map((m) => (
                    <tr key={m.mes}>
                      <td data-label="Mes">{m.mes}</td>
                      <td data-label="Ingresos">{pesos(m.ingresos)}</td>
                      <td data-label="Egresos">{pesos(m.egresos)}</td>
                      <td data-label="Resultado neto">{pesos(m.neto)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          )}
        </>
      )}

      <section>
        <h2>Cierres mensuales</h2>
        {cierres.length === 0 ? (
          <p className="vacio">Todavía no hay meses cerrados.</p>
        ) : (
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Periodo</th>
                <th>Ingresos</th>
                <th>Egresos</th>
                <th>Resultado neto</th>
                <th>Estado</th>
                <th>Acción</th>
              </tr>
            </thead>
            <tbody>
              {cierres.map((c) => (
                <tr key={c.id}>
                  <td data-label="Periodo">
                    {c.anio}-{String(c.mes).padStart(2, '0')}
                    <div className="ayuda">
                      Cerró {c.cerrado_por_nombre} · {soloDia(c.cerrado_en)}
                    </div>
                  </td>
                  <td data-label="Ingresos">{pesos(c.ingresos_registrados)}</td>
                  <td data-label="Egresos">
                    {pesos((Number(c.egresos_compras) + Number(c.egresos_directos)).toFixed(2))}
                  </td>
                  <td data-label="Resultado neto">{pesos(c.resultado_neto)}</td>
                  <td data-label="Estado">
                    <span
                      className={c.estado === 'cerrado' ? 'etiqueta pagado' : 'etiqueta pendiente'}
                    >
                      {c.estado_texto}
                    </span>
                    {c.motivo_reapertura && <div className="ayuda">{c.motivo_reapertura}</div>}
                  </td>
                  <td data-label="Acción">
                    {autoriza && c.estado === 'cerrado' ? (
                      <button
                        type="button"
                        className="btn secundario"
                        onClick={() => {
                          setReabriendo(c)
                          setMotivoReabrir('')
                        }}
                      >
                        Reabrir
                      </button>
                    ) : (
                      '—'
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {cerrando && (
        <Panel titulo="Cerrar mes contable" ancho onCerrar={() => setCerrando(false)}>
          <form className="edicion-campos" onSubmit={(e) => void cerrarMes(e)}>
            <p className="ayuda">
              Al cerrar un mes se guarda la instantánea de cifras y se bloquean nuevas capturas o
              anulaciones en ese mes.
            </p>
            <Campo etiqueta="Año">
              <input
                type="number"
                min={2020}
                max={2100}
                required
                value={cierreForm.anio}
                onChange={(e) => setCierreForm({ ...cierreForm, anio: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Mes (1-12)">
              <input
                type="number"
                min={1}
                max={12}
                required
                value={cierreForm.mes}
                onChange={(e) => setCierreForm({ ...cierreForm, mes: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Notas (opcional)">
              <textarea
                rows={3}
                maxLength={400}
                value={cierreForm.notas}
                onChange={(e) => setCierreForm({ ...cierreForm, notas: e.target.value })}
              />
            </Campo>
            <div className="acciones">
              <button type="submit" className="btn">
                Confirmar cierre
              </button>
              <button type="button" className="btn secundario" onClick={() => setCerrando(false)}>
                Cancelar
              </button>
            </div>
          </form>
        </Panel>
      )}

      {reabriendo && (
        <Panel
          titulo={`Reabrir ${reabriendo.anio}-${String(reabriendo.mes).padStart(2, '0')}`}
          ancho
          onCerrar={() => setReabriendo(null)}
        >
          <form className="edicion-campos" onSubmit={(e) => void confirmarReabrir(e)}>
            <Campo etiqueta="Motivo de reapertura">
              <input
                type="text"
                required
                maxLength={300}
                value={motivoReabrir}
                onChange={(e) => setMotivoReabrir(e.target.value)}
              />
            </Campo>
            <div className="acciones">
              <button type="submit" className="btn">
                Reabrir mes
              </button>
              <button type="button" className="btn secundario" onClick={() => setReabriendo(null)}>
                Cancelar
              </button>
            </div>
          </form>
        </Panel>
      )}
    </>
  )
}

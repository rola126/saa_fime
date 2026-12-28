import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import { consultaReporte } from '../api/reportes'
import type { Periodo } from '../api/reportes'
import type { PagoEnBanco, SalidaConciliada, SalidaLibre, SalidasDelBanco } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import { manejaCompras } from '../modulos'
import { comoCampo, soloDia } from '../utils/fecha'
import { pesos } from '../utils/pesos'
import { Cifra, Conciliados, Renglon } from './DelBanco'
import { Campo } from './administracion/Formulario'
import { useAvisar } from './administracion/contextoAvisos'

const PORQUE: Record<SalidaLibre['porque'], string> = {
  clave: 'El banco trae su clave de rastreo o su número.',
  proveedor: 'El banco trae el nombre del proveedor.',
  monto: 'Solo coincide el monto: compáralo con su comprobante.',
  varias: 'Puede haber otro igual: elígelo tú.',
  '': 'Hay un pago de ese monto: revisa si es ese.',
}
const enTexto = (p: PagoEnBanco) =>
  `${p.proveedor}, factura ${p.facturas}: ${pesos(p.monto)}, pagado el ${soloDia(p.fecha)}`

/** Lo que salió de la cuenta: cada salida es un pago, y cada pago lleva su factura, aunque llegue después. */
export default function Salidas({
  periodo,
  onFechaRegistrada,
}: {
  periodo: Periodo
  onFechaRegistrada?: (fecha: string) => void
}) {
  const consulta = consultaReporte(periodo.desde, periodo.hasta, '')
  const { datos, error, enCurso, recargar } = useDatos<SalidasDelBanco>(
    `/compras/salidas/estado/${consulta}`,
    'No se pudo cargar lo que salió de la cuenta.',
  )
  const { perfil } = useAuth()
  const compra = perfil !== null && manejaCompras(perfil) === true
  if (!datos) return error && <p className="error">{error}</p>
  return (
    <div className={enCurso ? 'resultado cargando' : 'resultado'}>
      {error && <p className="error">{error}</p>}
      <h2>Lo que salió de la cuenta</h2>
      <p>
        {datos.ultimo
          ? `Lo último registrado es del ${soloDia(datos.ultimo)}.`
          : 'Todavía no se registra nada que haya salido de la cuenta.'}
      </p>
      <RegistrarSalidaManual
        onRegistrada={(fecha) => {
          onFechaRegistrada?.(fecha)
          recargar()
        }}
      />
      {datos.ultimo && (
        <>
          <div className="cifras">
            <Cifra de="Salidas" cobrado={datos.banco} />
            <Cifra de="Conciliado" cobrado={datos.conciliado} />
            <Cifra de="Por conciliar" cobrado={datos.falta} />
          </div>
          {datos.por_conciliar.length === 0 ? (
            <p className="vacio">No falta conciliar nada en estas fechas.</p>
          ) : (
            <table className="tabla-responsiva en-bloque">
              <thead>
                <tr>
                  <th>Salida</th>
                  <th>Monto</th>
                  <th>Qué se pagó</th>
                </tr>
              </thead>
              <tbody>
                {datos.por_conciliar.map((s) => (
                  <Salida
                    key={s.id}
                    salida={s}
                    // Solo puede ser un pago del mismo monto.
                    pagos={datos.pagos.filter((p) => p.monto === s.monto)}
                    compra={compra}
                    onCambio={recargar}
                  />
                ))}
              </tbody>
            </table>
          )}
          {datos.conciliado.pagos > 0 && (
            <Conciliados<SalidaConciliada>
              key={consulta}
              ruta="/compras/salidas/"
              titulo="Salida"
              deQue="Qué se pagó"
              periodo={periodo}
              cuantos={datos.conciliado.pagos}
              nombre={(s) =>
                s.pago
                  ? `${s.pago.proveedor}, factura ${s.pago.facturas}`
                  : s.gasto
                    ? s.gasto
                    : `Devuelto: ${s.devuelve}`
              }
              enlace={(s) => (compra && s.pago ? `/compras/${s.pago.orden}` : null)}
              deshecho={(s) =>
                s.pago
                  ? 'El pago sigue registrado en su orden.'
                  : s.gasto
                    ? 'El gasto directo sigue autorizado.'
                    : 'El depósito vuelve a estar por devolver.'
              }
              onCambio={recargar}
            />
          )}
        </>
      )}
      <h2>Pagos que no han salido</h2>
      <p className="ayuda">
        Se registraron en su orden, pero todavía no se ligan con un movimiento del banco. Puedes
        subir el archivo o conciliarlos manualmente.
      </p>
      {datos.sin_banco.length === 0 ? (
        <p className="vacio">No hay ninguno en estas fechas.</p>
      ) : (
        <table className="tabla-responsiva">
          <thead>
            <tr>
              <th>Proveedor</th>
              <th>Factura</th>
              <th>Fecha</th>
              <th>Monto</th>
              <th>Rastreo o número</th>
              <th>Acción</th>
            </tr>
          </thead>
          <tbody>
            {datos.sin_banco.map((p) => (
              <FilaPagoSinBanco
                key={p.id}
                pago={p}
                compra={compra}
                onConciliado={(fecha) => {
                  onFechaRegistrada?.(fecha)
                  recargar()
                }}
              />
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

function RegistrarSalidaManual({ onRegistrada }: { onRegistrada: (fecha: string) => void }) {
  const [abierto, setAbierto] = useState(false)
  const [fecha, setFecha] = useState(() => comoCampo())
  const [monto, setMonto] = useState('')
  const [descripcion, setDescripcion] = useState('')
  const [guardando, setGuardando] = useState(false)
  const [error, setError] = useState('')
  const avisar = useAvisar()

  async function guardar(e: FormEvent) {
    e.preventDefault()
    setGuardando(true)
    setError('')
    try {
      await api.post('/compras/salidas/', { fecha, monto, descripcion: descripcion.trim() })
      avisar('Salida manual registrada.')
      setMonto('')
      setDescripcion('')
      setAbierto(false)
      onRegistrada(fecha)
    } catch (err) {
      setError(primerMensaje(err))
    } finally {
      setGuardando(false)
    }
  }

  if (!abierto) {
    return (
      <p className="acciones">
        <button className="btn secundario pequeno" type="button" onClick={() => setAbierto(true)}>
          Registrar salida manual
        </button>
      </p>
    )
  }

  return (
    <form className="edicion edicion-campos" onSubmit={(e) => void guardar(e)}>
      <Campo etiqueta="Fecha en el banco">
        <input
          type="date"
          required
          max={comoCampo()}
          value={fecha}
          onChange={(e) => setFecha(e.target.value)}
        />
      </Campo>
      <Campo etiqueta="Monto">
        <input
          type="number"
          step="0.01"
          min="0.01"
          required
          value={monto}
          onChange={(e) => setMonto(e.target.value)}
        />
      </Campo>
      <Campo etiqueta="Descripción o referencia del banco">
        <input
          type="text"
          required
          maxLength={500}
          value={descripcion}
          onChange={(e) => setDescripcion(e.target.value)}
          placeholder="Ej. SPEI rastreo o cheque"
        />
      </Campo>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="acciones">
        <button className="btn" disabled={guardando}>
          Guardar salida
        </button>
        <button
          type="button"
          className="btn secundario"
          onClick={() => {
            setAbierto(false)
            setError('')
          }}
        >
          Cancelar
        </button>
      </div>
    </form>
  )
}

function FilaPagoSinBanco({
  pago: p,
  compra,
  onConciliado,
}: {
  pago: PagoEnBanco
  compra: boolean
  onConciliado: (fecha: string) => void
}) {
  const [abierto, setAbierto] = useState(false)
  const [fecha, setFecha] = useState(p.fecha)
  const [descripcion, setDescripcion] = useState(p.clave)
  const [guardando, setGuardando] = useState(false)
  const [error, setError] = useState('')
  const avisar = useAvisar()

  async function confirmar(e: FormEvent) {
    e.preventDefault()
    setGuardando(true)
    setError('')
    try {
      await api.post('/compras/salidas/conciliar-manual/', {
        pago: p.id,
        fecha,
        descripcion: descripcion.trim(),
      })
      avisar('Pago conciliado manualmente.')
      setAbierto(false)
      onConciliado(fecha)
    } catch (err) {
      setError(primerMensaje(err))
    } finally {
      setGuardando(false)
    }
  }

  return (
    <tr>
      <td data-label="Proveedor">
        {compra ? <Link to={`/compras/${p.orden}`}>{p.proveedor}</Link> : p.proveedor}
      </td>
      <td data-label="Factura">{p.facturas}</td>
      <td data-label="Fecha">{soloDia(p.fecha)}</td>
      <td data-label="Monto">{pesos(p.monto)}</td>
      <td data-label="Rastreo o número">{p.clave}</td>
      <td data-label="Acción">
        {abierto ? (
          <form className="edicion edicion-campos" onSubmit={(e) => void confirmar(e)}>
            <Campo etiqueta="Fecha en el banco">
              <input
                type="date"
                required
                min={p.fecha}
                max={comoCampo()}
                value={fecha}
                onChange={(e) => setFecha(e.target.value)}
              />
            </Campo>
            <Campo etiqueta="Referencia del banco (opcional)">
              <input
                type="text"
                maxLength={500}
                value={descripcion}
                onChange={(e) => setDescripcion(e.target.value)}
              />
            </Campo>
            {error && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
            <div className="acciones">
              <button className="btn pequeno" disabled={guardando}>
                Confirmar
              </button>
              <button
                type="button"
                className="btn secundario pequeno"
                onClick={() => {
                  setAbierto(false)
                  setError('')
                }}
              >
                Cancelar
              </button>
            </div>
          </form>
        ) : (
          <button className="btn secundario pequeno" type="button" onClick={() => setAbierto(true)}>
            Conciliar manual
          </button>
        )}
      </td>
    </tr>
  )
}

interface SalidaProps {
  salida: SalidaLibre
  pagos: PagoEnBanco[]
  compra: boolean
  onCambio: () => void
}

/** Una salida: qué pago parece ser, con su botón; o se elige; o le falta su factura. */
function Salida({ salida: s, pagos, compra, onCambio }: SalidaProps) {
  const [eligiendo, setEligiendo] = useState(false)
  const [elegido, setElegido] = useState('')
  const [guardando, setGuardando] = useState(false)
  const [error, setError] = useState('')
  const avisar = useAvisar()
  const propuesta = pagos.find((p) => p.id === s.propuesta)

  async function conciliar(pago: number) {
    setGuardando(true)
    setError('')
    try {
      await api.post(`/compras/salidas/${s.id}/conciliar/`, { pago })
      avisar('Quedó conciliado.')
      onCambio()
    } catch (e) {
      setError(primerMensaje(e))
      setGuardando(false)
    }
  }

  async function eliminar() {
    setGuardando(true)
    setError('')
    try {
      await api.delete(`/compras/salidas/${s.id}/`)
      avisar('Salida manual eliminada.')
      onCambio()
    } catch (e) {
      setError(primerMensaje(e))
      setGuardando(false)
    }
  }

  return (
    <tr>
      <Renglon titulo="Salida" de={s} />
      <td data-label="Qué se pagó">
        {s.es_devolucion && (
          <span className="sub">
            Hay un depósito por devolver de este monto: si es ese, lígalos en «Lo que entró».
          </span>
        )}
        {pagos.length === 0 && (
          <>
            <strong>Falta su factura.</strong>
            <span className="sub">
              Ningún pago registrado es de ese monto.{' '}
              {compra && <Link to="/compras">Busca su orden y registra la factura y el pago</Link>}
            </span>
          </>
        )}
        {propuesta && !eligiendo && <strong>{enTexto(propuesta)}</strong>}
        {pagos.length > 0 && !eligiendo && <span className="sub">{PORQUE[s.porque]}</span>}
        {eligiendo ? (
          <form
            className="edicion"
            aria-label="Conciliar la salida"
            onSubmit={(e) => {
              e.preventDefault()
              void conciliar(Number(elegido))
            }}
          >
            <Campo etiqueta="Pago registrado">
              <select
                value={elegido}
                onChange={(e) => setElegido(e.target.value)}
                required
                autoFocus
              >
                <option value="">Elige el pago</option>
                {pagos.map((p) => (
                  <option key={p.id} value={p.id}>
                    {enTexto(p)}
                  </option>
                ))}
              </select>
            </Campo>
            <div className="acciones">
              <button className="btn" disabled={guardando}>
                Conciliar
              </button>
              <button
                type="button"
                className="btn secundario"
                onClick={() => {
                  setEligiendo(false)
                  setError('')
                }}
              >
                Cancelar
              </button>
            </div>
          </form>
        ) : (
          (pagos.length > 0 || s.manual === true) && (
            <p className="acciones">
              {propuesta && (
                <button
                  className="btn pequeno"
                  disabled={guardando}
                  onClick={() => void conciliar(propuesta.id)}
                >
                  Sí, es ese
                </button>
              )}
              {pagos.length > 0 && (!propuesta || pagos.length > 1) && (
                <button className="btn secundario pequeno" onClick={() => setEligiendo(true)}>
                  {propuesta ? 'Es otro' : 'Elegir cuál es'}
                </button>
              )}
              {s.manual === true && (
                <button
                  className="btn secundario pequeno"
                  type="button"
                  disabled={guardando}
                  onClick={() => void eliminar()}
                >
                  Eliminar
                </button>
              )}
            </p>
          )
        )}
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
      </td>
    </tr>
  )
}

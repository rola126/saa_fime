import { useState } from 'react'
import { api } from '../api/client'
import { erroresDeFormulario } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import type { OrdenDeCompra } from '../api/types'
import { comoCampo } from '../utils/fecha'
import { cantidad } from '../utils/pesos'
import { Campo, Casilla } from './administracion/Formulario'

interface Props {
  orden: OrdenDeCompra
  onConfirmada: (aviso: string) => void
  onVolver: () => void
}

/** Se cuenta lo que llegó, producto por producto; ya sale escrito lo que falta. */
export default function ConfirmarRecepcion({ orden, onConfirmada, onVolver }: Props) {
  const [renglones, setRenglones] = useState(() =>
    orden.renglones
      .map((r) => ({ ...r, falta: Number((Number(r.cantidad) - Number(r.recibido)).toFixed(2)) }))
      .filter((r) => r.falta > 0)
      .map((r) => ({ ...r, llego: String(r.falta) })),
  )
  const [datos, setDatos] = useState({
    fecha: comoCampo(),
    remision: '',
    notas: '',
    cerrar: false,
  })
  const [errores, setErrores] = useState<ErroresDeFormulario>({ general: '', campos: {} })
  const [guardando, setGuardando] = useState(false)
  const poner = (cambio: Partial<typeof datos>) => setDatos({ ...datos, ...cambio })
  const incompleta = renglones.some((r) => Number(r.llego) < r.falta)

  async function confirmar() {
    setGuardando(true)
    try {
      const o = await api.post<OrdenDeCompra>(`/compras/ordenes/${orden.id}/recibir/`, {
        ...datos,
        cerrar: incompleta && datos.cerrar,
        renglones: renglones.map((r) => ({ id: r.id, cantidad: r.llego })),
      })
      onConfirmada(
        o.situacion === 'recibida'
          ? `Quedó recibida ${o.folio}.`
          : `Se anotó lo que llegó de ${o.folio}. Falta lo demás.`,
      )
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <form
      className="edicion"
      aria-label="Confirmar recepción"
      onSubmit={(e) => {
        e.preventDefault()
        void confirmar()
      }}
    >
      <h4>¿Cuánto llegó?</h4>
      <div className="edicion-campos">
        {renglones.map((r, n) => (
          <Campo
            key={r.id}
            etiqueta={r.nombre}
            ayuda={`Se ${r.falta === 1 ? 'espera' : 'esperan'} ${cantidad(String(r.falta))} ${r.unidad}`}
          >
            <input
              type="number"
              min="0"
              max={r.falta}
              step="0.01"
              value={r.llego}
              onChange={(e) =>
                setRenglones(
                  renglones.map((x, i) => (i === n ? { ...x, llego: e.target.value } : x)),
                )
              }
              required
            />
          </Campo>
        ))}
        {errores.campos.renglones && (
          <p className="error" role="alert">
            {errores.campos.renglones}
          </p>
        )}
        <Campo etiqueta="Qué día llegó" error={errores.campos.fecha}>
          <input
            type="date"
            value={datos.fecha}
            max={comoCampo()}
            onChange={(e) => poner({ fecha: e.target.value })}
            required
          />
        </Campo>
        <Campo etiqueta="Número de remisión o factura (opcional)" error={errores.campos.remision}>
          <input
            value={datos.remision}
            maxLength={40}
            autoComplete="off"
            onChange={(e) => poner({ remision: e.target.value })}
          />
        </Campo>
        {incompleta && (
          <Casilla
            etiqueta="Lo que falta ya no va a llegar"
            ayuda="Cierra la orden como está. Escribe por qué en las notas."
            marcada={datos.cerrar}
            onCambio={(cerrar) => poner({ cerrar })}
          />
        )}
        <Campo
          etiqueta={
            incompleta && datos.cerrar
              ? '¿Por qué ya no va a llegar?'
              : 'Notas (opcional): si algo llegó mal o dañado'
          }
          error={errores.campos.notas}
        >
          <input
            value={datos.notas}
            maxLength={300}
            onChange={(e) => poner({ notas: e.target.value })}
            required={incompleta && datos.cerrar}
          />
        </Campo>
      </div>
      {errores.general && (
        <p className="error" role="alert">
          {errores.general}
        </p>
      )}
      <div className="acciones">
        <button className="btn" disabled={guardando}>
          {guardando ? 'Guardando…' : 'Confirmar'}
        </button>
        <button type="button" className="btn secundario" onClick={onVolver}>
          Volver
        </button>
      </div>
    </form>
  )
}

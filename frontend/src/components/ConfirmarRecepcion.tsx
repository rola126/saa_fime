import { useState } from 'react'
import { api } from '../api/client'
import { erroresDeFormulario } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import type { RenglonDeOrden } from '../api/types'
import { comoCampo } from '../utils/fecha'
import { cantidad } from '../utils/pesos'
import { Campo, Casilla } from './administracion/Formulario'

interface Props {
  /** El de la orden. */
  folio: string
  ruta: string
  /** Si se confirma desde la solicitud, de cuál orden es. */
  orden?: number
  /** Lo que le toca confirmar a esta persona. */
  renglones: Pick<RenglonDeOrden, 'id' | 'nombre' | 'unidad' | 'cantidad' | 'recibido'>[]
  /** Puede cerrar la orden aunque no llegue todo; `faltaMas`, que otros esperan algo. */
  cierra?: boolean
  faltaMas?: boolean
  onConfirmada: (aviso: string) => void
  onVolver: () => void
}

/** Se cuenta lo que llegó, producto por producto; ya sale escrito lo que falta. */
export default function ConfirmarRecepcion({
  folio,
  ruta,
  orden,
  renglones: esperados,
  cierra = false,
  faltaMas = false,
  onConfirmada,
  onVolver,
}: Props) {
  const [renglones, setRenglones] = useState(() =>
    esperados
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
  const soloCierra = renglones.length === 0
  const incompleta = faltaMas || renglones.some((r) => Number(r.llego) < r.falta)
  const cerrar = soloCierra || (cierra && incompleta && datos.cerrar)

  async function confirmar() {
    setGuardando(true)
    try {
      await api.post(ruta, {
        ...datos,
        orden,
        cerrar,
        renglones: renglones.map((r) => ({ id: r.id, cantidad: r.llego })),
      })
      onConfirmada(soloCierra ? `Se cerró ${folio}.` : `Se anotó lo que llegó de ${folio}.`)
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
      <h4>{soloCierra ? 'Cerrar la orden: no va a llegar lo demás' : '¿Cuánto llegó?'}</h4>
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
        <Campo
          etiqueta={soloCierra ? 'Qué día se supo' : 'Qué día llegó'}
          error={errores.campos.fecha}
        >
          <input
            type="date"
            value={datos.fecha}
            max={comoCampo()}
            onChange={(e) => poner({ fecha: e.target.value })}
            required
          />
        </Campo>
        {!soloCierra && (
          <Campo etiqueta="Número de remisión o factura (opcional)" error={errores.campos.remision}>
            <input
              value={datos.remision}
              maxLength={40}
              autoComplete="off"
              onChange={(e) => poner({ remision: e.target.value })}
            />
          </Campo>
        )}
        {cierra && incompleta && !soloCierra && (
          <Casilla
            etiqueta="Lo que falta ya no va a llegar"
            ayuda="Cierra la orden como está. Escribe por qué en las notas."
            marcada={datos.cerrar}
            onCambio={(marcada) => poner({ cerrar: marcada })}
          />
        )}
        <Campo
          etiqueta={
            cerrar ? '¿Por qué ya no va a llegar?' : 'Notas (opcional): si algo llegó mal o dañado'
          }
          error={errores.campos.notas}
        >
          <input
            value={datos.notas}
            maxLength={300}
            onChange={(e) => poner({ notas: e.target.value })}
            required={cerrar}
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

import type { Concepto } from '../api/types'
import { pesos } from '../utils/pesos'
import { Campo } from './administracion/Formulario'

export interface RenglonEscrito {
  /** El id del concepto, como lo da la lista; vacío si falta elegirlo. */
  concepto: string
  cantidad: string
}

interface Props {
  renglones: RenglonEscrito[]
  /** Lo que se le cobra a esa persona; sin definir mientras carga. */
  opciones?: Concepto[]
  error?: string
  onCambio: (renglones: RenglonEscrito[]) => void
}

/** Lo que cobra una ficha, como en un pedido: uno o varios servicios y cuántos de cada uno. */
export default function RenglonesDeFicha({ renglones, opciones, error, onCambio }: Props) {
  const poner = (n: number, cambio: Partial<RenglonEscrito>) =>
    onCambio(renglones.map((r, i) => (i === n ? { ...r, ...cambio } : r)))
  const total = renglones.reduce(
    (suma, r) =>
      suma +
      Number(opciones?.find((c) => String(c.id) === r.concepto)?.precio ?? 0) * Number(r.cantidad),
    0,
  )
  return (
    <>
      {renglones.map((r, n) => (
        <div key={n} className="renglon" role="group" aria-label={`Servicio ${n + 1}`}>
          <Campo
            etiqueta="Qué va a pagar"
            ayuda={
              opciones?.length === 0
                ? 'No hay nada que cobrarle: el administrador dice a quién se le cobra cada cosa en Conceptos y precios.'
                : undefined
            }
          >
            <select
              value={r.concepto}
              onChange={(e) => poner(n, { concepto: e.target.value })}
              required
            >
              <option value="">Elige una opción</option>
              {opciones?.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.nombre}, {pesos(c.precio)}
                </option>
              ))}
            </select>
          </Campo>
          <Campo etiqueta="Cantidad">
            <input
              type="number"
              min="1"
              max="999"
              value={r.cantidad}
              onChange={(e) => poner(n, { cantidad: e.target.value })}
              required
            />
          </Campo>
          {renglones.length > 1 && (
            <button
              type="button"
              className="btn pequeno secundario"
              aria-label={`Quitar el servicio ${n + 1}`}
              onClick={() => onCambio(renglones.filter((_, i) => i !== n))}
            >
              Quitar
            </button>
          )}
        </div>
      ))}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="renglones-pie">
        <button
          type="button"
          className="btn pequeno secundario"
          onClick={() => onCambio([...renglones, { concepto: '', cantidad: '1' }])}
        >
          Agregar otro servicio
        </button>
        <strong aria-live="polite">Total: {pesos(String(total))}</strong>
      </div>
    </>
  )
}

import { useState } from 'react'
import type { ReactNode } from 'react'
import type { PorPagar } from '../api/types'
import { pesos } from '../utils/pesos'
import { Campo, Casilla } from './administracion/Formulario'

interface Props {
  /** Lo que se puede pagar hoy, con su nombre y lo que haya que decir de cada cosa. */
  debe: (PorPagar & { nombre: string; ayuda?: string })[]
  boton: string
  enviando?: boolean
  onHacer: (elegidos: { adeudos: number[]; montos: Record<number, string> }) => void
  /** El error, junto al botón. */
  children?: ReactNode
}

/** Elegir qué se va a pagar y, de lo que acepta parcialidades, cuánto hoy. */
export default function QueSePaga({ debe, boton, enviando, onHacer, children }: Props) {
  const [quitados, setQuitados] = useState<number[]>([]) // lo que hoy no se va a pagar
  const [partes, setPartes] = useState<Record<number, string>>({})
  const elegidos = debe.filter((d) => !quitados.includes(d.id))
  const hoy = (d: PorPagar) => partes[d.id] ?? d.saldo
  const total = elegidos.reduce((suma, d) => suma + Number(hoy(d)), 0)

  return (
    <form
      className="formulario"
      onSubmit={(e) => {
        e.preventDefault()
        onHacer({
          adeudos: elegidos.map((d) => d.id),
          montos: Object.fromEntries(
            elegidos.filter((d) => d.parcialidades).map((d) => [d.id, hoy(d)]),
          ),
        })
      }}
    >
      {debe.map((d) => {
        const marcada = !quitados.includes(d.id)
        return (
          <div key={d.id}>
            <Casilla
              etiqueta={`${d.nombre}: ${pesos(d.saldo)}`}
              ayuda={
                Number(d.saldo) < Number(d.monto)
                  ? `Es lo que falta de ${pesos(d.monto)}.`
                  : d.ayuda
              }
              marcada={marcada}
              onCambio={(si) =>
                setQuitados(si ? quitados.filter((id) => id !== d.id) : [...quitados, d.id])
              }
            />
            {marcada && d.parcialidades && (
              <Campo etiqueta="Cuánto se paga hoy" ayuda="Se puede pagar en parcialidades.">
                <input
                  type="number"
                  min="0.01"
                  max={d.saldo}
                  step="0.01"
                  aria-label={`Cuánto se paga hoy de ${d.nombre}`}
                  value={hoy(d)}
                  onChange={(e) => setPartes({ ...partes, [d.id]: e.target.value })}
                  required
                />
              </Campo>
            )}
          </div>
        )
      })}
      {children}
      <button className="btn" disabled={enviando || elegidos.length === 0}>
        {enviando ? 'Un momento…' : `${boton} por ${pesos(total)}`}
      </button>
    </form>
  )
}

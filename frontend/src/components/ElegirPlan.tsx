import type { Carrera } from '../api/types'

interface Props {
  carreras: Carrera[]
  valor: string
  onCambio: (plan: string) => void
}

/** Los planes en curso, juntos por carrera. */
export default function ElegirPlan({ carreras, valor, onCambio }: Props) {
  return (
    <select value={valor} onChange={(e) => onCambio(e.target.value)} required>
      <option value="">Elige un plan</option>
      {carreras.map((c) => {
        const planes = c.planes.filter((p) => p.activo)
        return (
          planes.length > 0 && (
            <optgroup key={c.id} label={c.nombre}>
              {planes.map((p) => (
                <option key={p.id} value={p.id}>
                  {c.siglas || c.nombre}, plan {p.clave}
                </option>
              ))}
            </optgroup>
          )
        )
      })}
    </select>
  )
}

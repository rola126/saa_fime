import type { CampoTipo } from '../api/types'

interface Props {
  campo: CampoTipo
  valor: string
  /** Semestres del plan elegido; undefined mientras no se elige carrera y plan. */
  duracion: number | undefined
  error?: string
  onChange: (valor: string) => void
}

const ANIO_MAX = new Date().getFullYear() + 1
const HOY = () => new Date().toLocaleDateString('sv-SE') // AAAA-MM-DD en hora local

/** Dibuja el control adecuado para un campo propio del tipo de documento. */
export default function CampoDinamico({ campo, valor, duracion, error, onChange }: Props) {
  const comun = { required: campo.requerido, value: valor }
  let control
  switch (campo.tipo) {
    case 'parrafo':
      control = <textarea rows={3} {...comun} onChange={(e) => onChange(e.target.value)} />
      break
    case 'fecha':
      control = (
        <input type="date" max={HOY()} {...comun} onChange={(e) => onChange(e.target.value)} />
      )
      break
    case 'numero':
      control = (
        <input
          type="number"
          step="any"
          inputMode="decimal"
          {...comun}
          onChange={(e) => onChange(e.target.value)}
        />
      )
      break
    case 'anio':
      control = (
        <input
          type="number"
          min={1950}
          max={ANIO_MAX}
          step={1}
          inputMode="numeric"
          {...comun}
          onChange={(e) => onChange(e.target.value)}
        />
      )
      break
    case 'eleccion':
      control = (
        <select {...comun} onChange={(e) => onChange(e.target.value)}>
          <option value="">Selecciona…</option>
          {campo.opciones.map((o) => (
            <option key={o} value={o}>
              {o}
            </option>
          ))}
        </select>
      )
      break
    case 'semestre': {
      const total = duracion ?? 0
      control = (
        <select {...comun} disabled={!duracion} onChange={(e) => onChange(e.target.value)}>
          <option value="">{duracion ? 'Selecciona…' : 'Elige primero carrera y plan'}</option>
          {Array.from({ length: total }, (_, i) => i + 1).map((n) => (
            <option key={n} value={n}>
              {n} de {total}
            </option>
          ))}
        </select>
      )
      break
    }
    default:
      control = <input {...comun} onChange={(e) => onChange(e.target.value)} />
  }

  return (
    <label>
      {campo.etiqueta}
      {!campo.requerido && <span className="ayuda"> (opcional)</span>}
      {control}
      {error && <span className="error">{error}</span>}
    </label>
  )
}

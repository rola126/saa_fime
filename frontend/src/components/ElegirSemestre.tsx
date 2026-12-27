import type { useSemestre } from '../api/useSemestre'

export default function ElegirSemestre({ de }: { de: ReturnType<typeof useSemestre> }) {
  return (
    <label>
      Semestre
      <select value={de.periodo ?? ''} onChange={(e) => de.setElegido(e.target.value)}>
        {de.semestres.map((s) => (
          <option key={s.clave} value={s.clave}>
            {s.texto}
          </option>
        ))}
      </select>
    </label>
  )
}

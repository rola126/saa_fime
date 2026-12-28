import type { ReactNode } from 'react'
import type { ClaseConAsistencia } from '../api/types'
import { comoQuedo } from '../utils/asistencia'

interface Props {
  c: ClaseConAsistencia
  titulo: string
  /** Lo que se puede hacer con ella. */
  children?: ReactNode
}

/** Un renglón: la clase que tocaba, cómo quedó y a qué hora se registró. */
export default function ClaseDelDia({ c, titulo, children }: Props) {
  return (
    <li>
      <strong>{titulo}</strong>
      <span className={c.estado === 'sin_registro' ? 'falta' : undefined}>{comoQuedo(c)}</span>
      <span className="entero">
        {[`${c.inicio} a ${c.fin}`, titulo !== c.materia && c.materia, c.grupos, c.salon]
          .filter(Boolean)
          .join(' · ')}
      </span>
      {c.registro && (
        <span className="entero">
          {c.registro.origen !== 'mano' && `Llegó a las ${c.registro.hora}. `}
          {c.registro.origen_texto}.
        </span>
      )}
      {children}
    </li>
  )
}

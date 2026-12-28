import { useState } from 'react'
import type { ReactNode } from 'react'
import type { HoraDeClase, Horario } from '../api/types'
import { DIAS } from '../utils/semana'

type DeQuien = 'grupo' | 'docente' | 'salon'
/** Las clases del día que siempre se ven: hasta las 12:50. */
const MANANA = 7

interface SemanaProps {
  horario: Horario
  de: DeQuien
  /** Al armarlo, lo que se puede hacer a esa hora. */
  celda?: (dia: number, numero: number, aqui: HoraDeClase[]) => ReactNode
}

/** La semana en una tabla; en el celular se recorre hacia los lados. */
export default function Semana({ horario, de, celda }: SemanaProps) {
  const [todas, setTodas] = useState(false)
  const { horas, tramos } = horario
  const dias = celda || horas.some((h) => h.dia === 6) ? DIAS : DIAS.slice(0, 5)
  const hasta = todas ? tramos.length : Math.max(MANANA, ...horas.map((h) => h.numero))
  if (!celda && horas.length === 0) return <p className="vacio">Todavía no tiene horas puestas.</p>
  return (
    <>
      <div className="semana" role="region" aria-label="Horario de la semana" tabIndex={0}>
        <table>
          <thead>
            <tr>
              <th scope="col">Hora</th>
              {dias.map((d) => (
                <th key={d} scope="col">
                  {d}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {tramos.slice(0, hasta).map((tramo, i) => (
              <tr key={tramo}>
                <th scope="row">{tramo}</th>
                {dias.map((d, j) => {
                  const aqui = horas.filter((h) => h.dia === j + 1 && h.numero === i + 1)
                  return (
                    <td key={d} className={aqui.length > 0 ? 'con-clase' : ''}>
                      {aqui.map((h) => (
                        <UnaClase key={h.grupo} de={de} h={h} />
                      ))}
                      {celda?.(j + 1, i + 1, aqui)}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {celda && hasta < tramos.length && (
        <button type="button" className="btn pequeno secundario" onClick={() => setTodas(true)}>
          Ver las de la tarde
        </button>
      )}
    </>
  )
}

/** La materia y lo que no se sabe ya por de quién es el horario. */
function UnaClase({ de, h }: { de: DeQuien; h: HoraDeClase }) {
  const datos = [
    de !== 'grupo' && h.grupo_texto,
    de !== 'docente' && (h.docente_nombre || 'Sin docente'),
    de !== 'salon' && (h.salon_nombre || 'Sin salón'),
    de === 'grupo' && h.junto.length > 0 && `Junto con ${h.junto.join(', ')}`,
  ]
  return (
    <div>
      <strong>{h.materia_nombre}</strong>
      {datos.filter(Boolean).map((d) => (
        <small key={String(d)}>{d}</small>
      ))}
    </div>
  )
}

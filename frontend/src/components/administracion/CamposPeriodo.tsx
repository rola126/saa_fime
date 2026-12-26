import type { ReactNode } from 'react'
import { ATAJOS, alReves, periodoDe } from '../../api/reportes'
import type { Periodo } from '../../api/reportes'

interface Props {
  periodo: Periodo
  onCambio: (periodo: Periodo) => void
  /** Más filtros, junto a las fechas. */
  children?: ReactNode
}

/** Atajos y fechas de un reporte; las dos fechas cuentan. */
export default function CamposPeriodo({ periodo, onCambio, children }: Props) {
  return (
    <>
      <div className="atajos">
        {ATAJOS.map((a) => (
          <button
            key={a.clave}
            className="btn secundario pequeno"
            onClick={() => onCambio(periodoDe(a.clave))}
          >
            {a.texto}
          </button>
        ))}
      </div>
      <div className="periodo">
        <label>
          Desde
          <input
            type="date"
            value={periodo.desde}
            onChange={(e) => onCambio({ ...periodo, desde: e.target.value })}
          />
        </label>
        <label>
          Hasta
          <input
            type="date"
            value={periodo.hasta}
            onChange={(e) => onCambio({ ...periodo, hasta: e.target.value })}
          />
        </label>
        {children}
      </div>
      {alReves(periodo) && <p className="error">La fecha final es anterior a la inicial.</p>}
    </>
  )
}

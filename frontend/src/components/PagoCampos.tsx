import { ETIQUETA_PAGO } from '../api/types'
import type { DatosPago, EstadoPago } from '../api/types'

interface Props {
  valor: DatosPago
  errores: Record<string, string>
  onChange: (cambios: Partial<DatosPago>) => void
  /** Si es falso no se pide el monto (al emitir lo fija el costo del documento). */
  mostrarMonto?: boolean
}

/** Campos de control de pago, compartidos por "emitir" y "detalle". */
export default function PagoCampos({ valor, errores, onChange, mostrarMonto = true }: Props) {
  return (
    <>
      <label>
        Estado de pago
        <select
          value={valor.estado_pago}
          onChange={(e) => onChange({ estado_pago: e.target.value as EstadoPago })}
        >
          {Object.entries(ETIQUETA_PAGO).map(([v, etiqueta]) => (
            <option key={v} value={v}>
              {etiqueta}
            </option>
          ))}
        </select>
        {errores.estado_pago && <span className="error">{errores.estado_pago}</span>}
      </label>
      {mostrarMonto && (
        <label>
          Monto
          <input
            type="number"
            min="0"
            step="0.01"
            inputMode="decimal"
            value={valor.estado_pago === 'beca' ? '0' : valor.monto}
            disabled={valor.estado_pago === 'beca'}
            onChange={(e) => onChange({ monto: e.target.value })}
          />
          {errores.monto && <span className="error">{errores.monto}</span>}
        </label>
      )}
      <label>
        Folio de recibo
        <input value={valor.recibo} onChange={(e) => onChange({ recibo: e.target.value })} />
        {errores.recibo && <span className="error">{errores.recibo}</span>}
      </label>
      <label>
        Observaciones
        <textarea
          rows={2}
          value={valor.observaciones}
          onChange={(e) => onChange({ observaciones: e.target.value })}
        />
      </label>
    </>
  )
}

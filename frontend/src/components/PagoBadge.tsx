import { ETIQUETA_PAGO } from '../api/types'
import type { EstadoPago } from '../api/types'

export default function PagoBadge({ estado }: { estado: EstadoPago }) {
  return <span className={`etiqueta ${estado}`}>{ETIQUETA_PAGO[estado]}</span>
}

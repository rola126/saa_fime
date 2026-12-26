import { ESTADO_FALLA } from '../api/types'
import type { EstadoFalla } from '../api/types'

// Los colores de los pagos: azul = por ver, ámbar = pendiente, verde = listo, gris = no aplica.
const COLOR: Record<EstadoFalla, string> = {
  nueva: 'beca',
  en_proceso: 'pendiente',
  terminada: 'pagado',
  descartada: '',
}

export default function EstadoFallaBadge({ estado }: { estado: EstadoFalla }) {
  return <span className={`etiqueta ${COLOR[estado]}`}>{ESTADO_FALLA[estado]}</span>
}

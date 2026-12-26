import type { Servicio } from '../api/types'
import { pesos } from '../utils/pesos'

/** Lo que se le ofrece a un perfil, con su precio. */
export default function ListaDeServicios({ servicios }: { servicios: Servicio[] }) {
  return (
    <ul className="derivaciones">
      {servicios.map((s) => (
        <li key={s.id}>
          <strong>{s.nombre}</strong>
          <span>{pesos(s.precio)}</span>
        </li>
      ))}
    </ul>
  )
}

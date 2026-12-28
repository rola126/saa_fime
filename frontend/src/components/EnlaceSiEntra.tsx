import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { usa } from '../modulos'

/** Un enlace a la pantalla de otro módulo; a quien no entra ahí le sale solo el texto. */
export default function EnlaceSiEntra(props: { modulo: string; to: string; children: ReactNode }) {
  const { perfil } = useAuth()
  return usa(perfil, props.modulo) ? <Link to={props.to}>{props.children}</Link> : props.children
}

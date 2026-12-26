import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import logoSiglas from '../assets/logo-fime-siglas.png'
import logoUadec from '../assets/logo-uadec.png'

/** La barra que alimenta todo. Sin sesión no enlaza a nada y lleva el logotipo de la UAdeC. */
export default function Encabezado({ titulo, children }: { titulo: string; children?: ReactNode }) {
  return (
    <header className="barra">
      {children ? (
        <Link to="/" className="marca" aria-label="Sistema FIME, ir al inicio">
          <img src={logoSiglas} alt="" width={240} height={96} />
        </Link>
      ) : (
        <span className="marca">
          <img src={logoSiglas} alt="FIME" width={240} height={96} />
        </span>
      )}
      <p>{titulo}</p>
      {children ?? (
        <img
          className="logo-uadec"
          src={logoUadec}
          alt="Universidad Autónoma de Coahuila"
          width={440}
          height={183}
        />
      )}
    </header>
  )
}

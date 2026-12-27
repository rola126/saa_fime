import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import type { AvisoDePrivacidad } from '../api/types'

/** El texto del aviso, con el enlace al integral de la Universidad. */
export function TextoDelAviso({ aviso }: { aviso: AvisoDePrivacidad }) {
  return (
    <>
      <p className="texto-libre">{aviso.texto}</p>
      {aviso.enlace && (
        <p>
          <a href={aviso.enlace} target="_blank" rel="noreferrer">
            Aviso de privacidad de la Universidad
          </a>
        </p>
      )}
    </>
  )
}

/** Donde alguien deja sus datos sin cuenta: solo sale si ya hay un aviso publicado. */
export default function AvisoPrivacidad({ antes }: { antes?: string }) {
  const [hay, setHay] = useState(false)
  useEffect(() => {
    api
      .publico<{ aviso: AvisoDePrivacidad | null }>('/privacidad/aviso/')
      .then((r) => setHay(!!r.aviso))
      .catch(() => null)
  }, [])
  if (!hay) return null
  return (
    <p className="ayuda">
      {antes ? `${antes} ` : ''}
      <Link to="/privacidad" target="_blank">
        {antes ? 'aviso de privacidad' : 'Aviso de privacidad'}
      </Link>
      {antes && '.'}
    </p>
  )
}

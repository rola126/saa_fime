import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { AvisoDePrivacidad } from '../api/types'
import { TextoDelAviso } from '../components/AvisoPrivacidad'
import Encabezado from '../components/Encabezado'
import { soloDia } from '../utils/fecha'

/** Pública: el aviso de privacidad vigente. */
export default function Privacidad() {
  const [aviso, setAviso] = useState<AvisoDePrivacidad | null>(null)
  const [estado, setEstado] = useState('Cargando…')

  useEffect(() => {
    api
      .publico<{ aviso: AvisoDePrivacidad | null }>('/privacidad/aviso/')
      .then((r) => {
        setAviso(r.aviso)
        setEstado('Todavía no se publica. Pregunta en la Facultad.')
      })
      .catch(() => setEstado('No se pudo cargar. Revisa tu conexión y vuelve a intentarlo.'))
  }, [])

  return (
    <>
      <Encabezado titulo="FIME Unidad Norte" />
      <main className="contenido medio">
        <h1>Aviso de privacidad</h1>
        {aviso ? (
          <>
            <TextoDelAviso aviso={aviso} />
            <p className="ayuda">Publicado el {soloDia(aviso.publicado)}.</p>
          </>
        ) : (
          <p role="status">{estado}</p>
        )}
      </main>
    </>
  )
}

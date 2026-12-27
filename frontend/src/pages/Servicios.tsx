import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, api } from '../api/client'
import { TIPO_PERSONA } from '../api/types'
import type { ServiciosPublicos } from '../api/types'
import AvisoPrivacidad from '../components/AvisoPrivacidad'
import Encabezado from '../components/Encabezado'
import ListaDeServicios from '../components/ListaDeServicios'

type Perfil = keyof ServiciosPublicos['servicios']
const PERFILES: Perfil[] = ['externo', 'exalumno']

/** Pública: lo que la Facultad le ofrece a quien no es alumno, según quién es. */
export default function Servicios() {
  const [datos, setDatos] = useState<ServiciosPublicos | null>(null)
  const [error, setError] = useState('')
  const [perfil, setPerfil] = useState<Perfil>('externo')

  useEffect(() => {
    api
      .publico<ServiciosPublicos>('/portal/servicios/')
      .then(setDatos)
      .catch((e: unknown) =>
        setError(
          e instanceof ApiError && e.status === 404
            ? 'Esta página está cerrada por ahora.'
            : 'No se pudieron cargar los servicios. Revisa tu conexión y vuelve a intentarlo.',
        ),
      )
  }, [])

  return (
    <>
      <Encabezado titulo="FIME Unidad Norte" />
      <main className="contenido medio">
        <h1>Servicios</h1>
        <div className="acciones" role="group" aria-label="Quién eres">
          {PERFILES.map((p) => (
            <button
              key={p}
              className={p === perfil ? 'btn' : 'btn secundario'}
              aria-pressed={p === perfil}
              onClick={() => setPerfil(p)}
            >
              Soy {TIPO_PERSONA[p].toLowerCase()}
            </button>
          ))}
          <Link className="btn secundario" to="/alumnos">
            Soy alumno
          </Link>
        </div>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {!datos && !error && <p role="status">Cargando…</p>}
        {datos && (
          <>
            <h2>Para {TIPO_PERSONA[perfil].toLowerCase()}s</h2>
            {datos.servicios[perfil].length > 0 ? (
              <ListaDeServicios servicios={datos.servicios[perfil]} />
            ) : (
              <p className="vacio">Por ahora no hay servicios publicados aquí.</p>
            )}
            <h2>Cómo pedir uno</h2>
            <p>
              Acude o llama a la Facultad. Te hacen tu ficha y te mandan su enlace por WhatsApp o
              correo: con él revisas que esté bien, pagas y nos avisas.
            </p>
            <address>
              {datos.direccion.map((linea) => (
                <div key={linea}>{linea}</div>
              ))}
            </address>
            <p>
              <Link to="/avisar">Ya tengo el código de mi ficha</Link>
            </p>
            <AvisoPrivacidad />
          </>
        )}
      </main>
    </>
  )
}

import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { ApiError, api } from '../api/client'
import { primerMensaje } from '../api/errores'
import type { ClaseConAsistencia } from '../api/types'
import ClaseDelDia from '../components/ClaseDelDia'
import Encabezado from '../components/Encabezado'

interface Llegada {
  nombre: string
  hora: string
  clases: ClaseConAsistencia[]
}

/** Lo que abre el celular de un docente al escanear el checador: registra su llegada. */
export default function Checar() {
  const { hash } = useLocation()
  const navegar = useNavigate()
  const [llegada, setLlegada] = useState<Llegada | null>(null)
  const [sinEnlazar, setSinEnlazar] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const codigo = hash.slice(1)
    if (!codigo) return
    // Que al recargar no se mande otra vez.
    void navegar('/checar', { replace: true })
    api
      .publico<Llegada>('/docentes/checar/', { codigo })
      .then((r) => {
        setLlegada(r)
        setError('')
        setSinEnlazar(false)
      })
      .catch((e: unknown) => {
        setLlegada(null)
        const falta = e instanceof ApiError && e.status === 404
        setSinEnlazar(falta)
        setError(
          falta
            ? ''
            : e instanceof ApiError
              ? primerMensaje(e)
              : 'No hay conexión y no te registraste. Vuelve a escanear el código.',
        )
      })
  }, [hash, navegar])

  return (
    <>
      <Encabezado titulo="FIME Unidad Norte" />
      <main className="contenido medio">
        {llegada ? (
          <>
            <div role="status">
              <h1>Llegaste a las {llegada.hora}</h1>
              <p>{llegada.nombre}, ya quedó tu registro.</p>
            </div>
            <h2>Tus clases de hoy</h2>
            {llegada.clases.length ? (
              <ul className="derivaciones">
                {llegada.clases.map((c) => (
                  <ClaseDelDia key={c.inicio} c={{ ...c, registro: null }} titulo={c.materia} />
                ))}
              </ul>
            ) : (
              <p className="vacio">Hoy no tienes clases.</p>
            )}
          </>
        ) : sinEnlazar ? (
          <>
            <h1>Falta enlazar este celular</h1>
            <p role="alert">
              No te registraste todavía. Entra con tu cuenta, abre «Mi asistencia», pulsa «Usar este
              celular» y vuelve a escanear el código. Es una sola vez.
            </p>
            <Link className="btn" to="/mi-asistencia">
              Enlazarlo
            </Link>
          </>
        ) : (
          <>
            <h1>Registrar tu llegada</h1>
            <p role={error ? 'alert' : undefined} className={error ? 'error' : undefined}>
              {error || 'Escanea con la cámara el código del checador.'}
            </p>
          </>
        )}
      </main>
    </>
  )
}

import { useEffect, useRef, useState } from 'react'
import { ApiError, api } from '../api/client'
import CodigoQR from '../components/CodigoQR'
import Encabezado from '../components/Encabezado'

interface Pantalla {
  nombre: string
  qr: string[]
  /** Cada cuántos segundos hay que pedir otro. */
  cambia: number
  /** La del servidor, que es con la que se registra: la de la tableta puede estar mal. */
  hora: string
}

const OTRA_VEZ = 5 // segundos para volver a intentar si no hubo respuesta

/**
 * La pantalla que se deja a la vista, sin cuenta: un código que cambia cada pocos segundos.
 * Se abre una vez con su enlace; la clave queda en el navegador y se quita de la dirección.
 */
export default function Checador() {
  const clave = useRef(window.location.hash.slice(1))
  const [pantalla, setPantalla] = useState<Pantalla | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let vigente = true
    let reloj: ReturnType<typeof setTimeout> | undefined
    async function pedir() {
      let espera = OTRA_VEZ
      try {
        const p = await api.publico<Pantalla>(
          '/horarios/checar/codigo/',
          clave.current ? { clave: clave.current } : {},
        )
        if (!vigente) return
        clave.current = ''
        window.history.replaceState(null, '', window.location.pathname)
        setPantalla(p)
        setError('')
        espera = p.cambia
      } catch (e) {
        if (!vigente) return
        setPantalla(null) // un código que ya no cambia no sirve
        setError(
          e instanceof ApiError && e.status === 404
            ? 'Esta pantalla no está enlazada. Quien lleva la asistencia le da su enlace en «Checadores».'
            : 'Sin conexión con el sistema. Se vuelve a intentar solo.',
        )
      }
      reloj = setTimeout(() => void pedir(), espera * 1000)
    }
    void pedir()
    return () => {
      vigente = false
      clearTimeout(reloj)
    }
  }, [])

  // Que la tableta no se apague sola; el navegador lo suelta cuando la página se oculta.
  useEffect(() => {
    const despertar = () => {
      if (!document.hidden && 'wakeLock' in navigator)
        navigator.wakeLock.request('screen').catch(() => undefined)
    }
    despertar()
    document.addEventListener('visibilitychange', despertar)
    return () => document.removeEventListener('visibilitychange', despertar)
  }, [])

  return (
    <>
      <Encabezado titulo="FIME Unidad Norte" />
      <main className="contenido medio checador">
        {pantalla ? (
          <>
            <h1>{pantalla.hora}</h1>
            <CodigoQR cuadros={pantalla.qr} etiqueta="Código para registrar tu llegada" />
            <p>Docentes: escanéalo con la cámara de tu celular al llegar.</p>
            <p className="ayuda">{pantalla.nombre}</p>
          </>
        ) : (
          <p role="status">{error || 'Cargando…'}</p>
        )}
      </main>
    </>
  )
}

import { useCallback, useEffect, useState } from 'react'
import { api } from './client'

interface Resultado<T> {
  ruta: string
  datos: T
  hora: Date
}

/**
 * Trae `ruta` y la mantiene al día: se vuelve a pedir sola cada `cadaMs` (si la pestaña está a
 * la vista) y al volver a ella. `ruta = null` no consulta. Mientras llega una consulta nueva
 * se conservan los datos anteriores (`enCurso` avisa), para que la pantalla no parpadee.
 */
export function useDatos<T>(ruta: string | null, mensajeError: string, cadaMs = 0) {
  const [resultado, setResultado] = useState<Resultado<T> | null>(null)
  const [error, setError] = useState('')
  const [version, setVersion] = useState(0)

  useEffect(() => {
    if (ruta === null) return
    let vigente = true // una respuesta tardía no debe pisar a la más reciente
    api
      .get<T>(ruta)
      .then((datos) => {
        if (!vigente) return
        setResultado({ ruta, datos, hora: new Date() })
        setError('')
      })
      .catch(() => {
        if (vigente) setError(mensajeError)
      })
    return () => {
      vigente = false
    }
  }, [ruta, version, mensajeError])

  useEffect(() => {
    const refrescar = () => {
      if (!document.hidden) setVersion((v) => v + 1)
    }
    document.addEventListener('visibilitychange', refrescar)
    const reloj = cadaMs > 0 ? setInterval(refrescar, cadaMs) : undefined
    return () => {
      document.removeEventListener('visibilitychange', refrescar)
      if (reloj) clearInterval(reloj)
    }
  }, [cadaMs])

  /** Cambia los datos en pantalla sin esperar al servidor (cambios optimistas). */
  const modificar = useCallback((cambio: (datos: T) => T) => {
    setResultado((r) => (r ? { ...r, datos: cambio(r.datos) } : r))
  }, [])

  return {
    datos: resultado?.datos ?? null,
    error,
    enCurso: ruta !== null && resultado?.ruta !== ruta,
    actualizado: resultado?.hora ?? null,
    recargar: useCallback(() => setVersion((v) => v + 1), []),
    modificar,
  }
}

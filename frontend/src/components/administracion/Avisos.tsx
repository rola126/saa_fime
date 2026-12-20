import { useCallback, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { ContextoAvisos } from './contextoAvisos'
import type { Avisar } from './contextoAvisos'

interface Aviso {
  id: number
  texto: string
  tipo: 'ok' | 'error'
}

/** Muestra avisos flotantes que se van solos (los de error tardan más). */
export default function Avisos({ children }: { children: ReactNode }) {
  const [avisos, setAvisos] = useState<Aviso[]>([])
  const contador = useRef(0)

  const quitar = useCallback((id: number) => setAvisos((a) => a.filter((x) => x.id !== id)), [])

  const avisar = useCallback<Avisar>(
    (texto, tipo = 'ok') => {
      const id = ++contador.current
      setAvisos((a) => [...a, { id, texto, tipo }])
      setTimeout(() => quitar(id), tipo === 'error' ? 8000 : 3500)
    },
    [quitar],
  )

  return (
    <ContextoAvisos.Provider value={avisar}>
      {children}
      <div className="avisos" role="status" aria-live="polite">
        {avisos.map((a) => (
          <div key={a.id} className={`aviso-flotante ${a.tipo}`}>
            <span>{a.texto}</span>
            <button aria-label="Cerrar aviso" onClick={() => quitar(a.id)}>
              ✕
            </button>
          </div>
        ))}
      </div>
    </ContextoAvisos.Provider>
  )
}

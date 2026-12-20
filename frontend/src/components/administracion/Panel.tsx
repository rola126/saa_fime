import { useEffect, useRef } from 'react'
import type { ReactNode } from 'react'

interface Props {
  titulo: string
  onCerrar: () => void
  children: ReactNode
}

/** Panel lateral para editar sin salir de la lista; se cierra con Esc o tocando el fondo. */
export default function Panel({ titulo, onCerrar, children }: Props) {
  const panel = useRef<HTMLElement>(null)

  useEffect(() => {
    panel.current?.focus()
    const alTeclear = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onCerrar()
    }
    document.addEventListener('keydown', alTeclear)
    return () => document.removeEventListener('keydown', alTeclear)
  }, [onCerrar])

  return (
    <div
      className="panel-fondo"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onCerrar()
      }}
    >
      <aside
        className="panel"
        role="dialog"
        aria-modal="true"
        aria-label={titulo}
        ref={panel}
        tabIndex={-1}
      >
        <header className="panel-cabecera">
          <h3>{titulo}</h3>
          <button className="panel-cerrar" aria-label="Cerrar panel" onClick={onCerrar}>
            ✕
          </button>
        </header>
        {children}
      </aside>
    </div>
  )
}

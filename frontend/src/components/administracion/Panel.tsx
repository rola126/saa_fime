import { useEffect, useRef } from 'react'
import type { ReactNode } from 'react'

interface Props {
  titulo: string
  onCerrar: () => void
  /** Más ancho, para editores con vista previa al lado. */
  ancho?: boolean
  children: ReactNode
}

/** Panel lateral para editar sin salir de la lista; se cierra con Esc o tocando el fondo. */
export default function Panel({ titulo, onCerrar, ancho, children }: Props) {
  const panel = useRef<HTMLElement>(null)
  // `onCerrar` suele cambiar en cada render: se guarda en una referencia para que el
  // foco inicial y el listener de Esc no se repitan (robarían el foco al que escribe).
  const alCerrar = useRef(onCerrar)
  useEffect(() => {
    alCerrar.current = onCerrar
  })

  useEffect(() => {
    panel.current?.focus()
    const alTeclear = (e: KeyboardEvent) => {
      if (e.key === 'Escape') alCerrar.current()
    }
    document.addEventListener('keydown', alTeclear)
    return () => document.removeEventListener('keydown', alTeclear)
  }, [])

  return (
    <div
      className="panel-fondo"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onCerrar()
      }}
    >
      <aside
        className={ancho ? 'panel ancho' : 'panel'}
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

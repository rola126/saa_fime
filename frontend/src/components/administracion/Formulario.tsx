import type { ReactNode } from 'react'
import Panel from './Panel'

interface CampoProps {
  etiqueta: string
  error?: string
  ayuda?: string
  children: ReactNode
}

/** Etiqueta + control, con su ayuda y su error al lado (no dentro de la etiqueta). */
export function Campo({ etiqueta, error, ayuda, children }: CampoProps) {
  return (
    <div className="campo">
      <label>
        {etiqueta}
        {children}
      </label>
      {ayuda && <span className="ayuda">{ayuda}</span>}
      {error && (
        <span className="error" role="alert">
          {error}
        </span>
      )}
    </div>
  )
}

interface CasillaProps {
  etiqueta: string
  marcada: boolean
  onCambio: (marcada: boolean) => void
  ayuda?: string
  error?: string
  deshabilitada?: boolean
}

/** Casilla de verificación con su explicación. */
export function Casilla({
  etiqueta,
  marcada,
  onCambio,
  ayuda,
  error,
  deshabilitada,
}: CasillaProps) {
  return (
    <div className="campo casilla">
      <label className="casilla-linea">
        <input
          type="checkbox"
          checked={marcada}
          disabled={deshabilitada}
          onChange={(e) => onCambio(e.target.checked)}
        />
        {etiqueta}
      </label>
      {ayuda && <span className="ayuda">{ayuda}</span>}
      {error && (
        <span className="error" role="alert">
          {error}
        </span>
      )}
    </div>
  )
}

interface MarcoProps {
  titulo: string
  onSubmit: () => void
  onCancelar: () => void
  guardando: boolean
  general: string
  /** Lo que dice el botón, si no es «Guardar». */
  boton?: string
  deshabilitado?: boolean
  children: ReactNode
}

/** Formulario dentro de un panel lateral, con Guardar y Cancelar. */
export function MarcoDeFormulario({
  titulo,
  onSubmit,
  onCancelar,
  guardando,
  general,
  boton = 'Guardar',
  deshabilitado = false,
  children,
}: MarcoProps) {
  return (
    <Panel titulo={titulo} onCerrar={onCancelar}>
      <form
        className="edicion"
        aria-label={titulo}
        onSubmit={(e) => {
          e.preventDefault()
          onSubmit()
        }}
      >
        <div className="edicion-campos">{children}</div>
        {general && (
          <p className="error" role="alert">
            {general}
          </p>
        )}
        <div className="acciones">
          <button className="btn" type="submit" disabled={guardando || deshabilitado}>
            {guardando ? 'Guardando…' : boton}
          </button>
          <button className="btn secundario" type="button" onClick={onCancelar}>
            Cancelar
          </button>
        </div>
      </form>
    </Panel>
  )
}

import type { ReactNode } from 'react'

/**
 * El lenguaje del portal de pagos: cada paso es un interruptor que se cierra al cumplirse
 * y el último es una lámpara que se enciende. El estado siempre se escribe al lado.
 */
export type Contacto = 'cerrado' | 'abierto' | 'fundido' | 'apagado'

export function Interruptor() {
  return (
    <svg viewBox="0 0 48 56" aria-hidden="true">
      <path className="entrada" d="M24 0V12" />
      <path className="salida" d="M24 44V56" />
      <path className="brazo" d="M24 44V12" />
      <circle className="borne" cx="24" cy="12" r="4" />
      <circle className="borne" cx="24" cy="44" r="4" />
    </svg>
  )
}

function Lampara() {
  return (
    <svg viewBox="0 0 48 56" aria-hidden="true">
      <path className="entrada" d="M24 0V12" />
      <circle className="lampara" cx="24" cy="28" r="16" />
      <path className="filamento" d="M13 17 35 39M35 17 13 39" />
    </svg>
  )
}

export interface Paso {
  contacto: Contacto
  titulo: string
  contenido?: ReactNode
}

export function Circuito({ pasos }: { pasos: Paso[] }) {
  return (
    <ol className="circuito">
      {pasos.map(({ contacto, titulo, contenido }, i) => (
        <li key={i} className={contacto} aria-current={contacto === 'abierto' ? 'step' : undefined}>
          {i === pasos.length - 1 ? <Lampara /> : <Interruptor />}
          <div>
            <strong>{titulo}</strong>
            {contenido}
          </div>
        </li>
      ))}
    </ol>
  )
}

/** El mismo circuito acostado y sin texto, para las listas. */
export function CircuitoCorto({ contactos }: { contactos: Contacto[] }) {
  const ultimo = contactos.length - 1
  return (
    <svg
      className="circuito-corto"
      viewBox={`0 0 ${ultimo * 58 + 32} 28`}
      style={{ maxWidth: ultimo * 82 + 45 }}
      aria-hidden="true"
    >
      {contactos.map((contacto, i) => (
        <g key={i} className={contacto} transform={`translate(${i * 58} 0)`}>
          {i < ultimo ? (
            <>
              <path className="entrada" d="M0 18H14" />
              <path className="salida" d="M44 18H58" />
              <path className="brazo" d="M44 18H14" />
            </>
          ) : (
            <>
              <path className="entrada" d="M0 18H8" />
              <circle className="lampara" cx="18" cy="16" r="9" />
            </>
          )}
        </g>
      ))}
    </svg>
  )
}

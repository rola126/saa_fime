interface Props {
  activo: boolean
  onCambio: (activo: boolean) => void
  /** Lo que lee un lector de pantalla: «Cuenta activa de sec1». */
  etiqueta: string
  deshabilitado?: boolean
  titulo?: string
}

/** Interruptor de encendido/apagado: el cambio se guarda al instante. */
export default function Interruptor({ activo, onCambio, etiqueta, deshabilitado, titulo }: Props) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={activo}
      aria-label={etiqueta}
      title={titulo}
      disabled={deshabilitado}
      className={activo ? 'interruptor activo' : 'interruptor'}
      onClick={() => onCambio(!activo)}
    >
      <span className="perilla" />
    </button>
  )
}

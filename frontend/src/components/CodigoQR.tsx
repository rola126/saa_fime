interface Props {
  /** Un renglón por fila, con 1 en cada cuadro negro. */
  cuadros: string[]
  etiqueta: string
}

/** Un código QR nítido a cualquier tamaño. */
export default function CodigoQR({ cuadros, etiqueta }: Props) {
  const lado = cuadros.length
  const trazo = cuadros.flatMap((fila, y) =>
    [...fila].map((cuadro, x) => (cuadro === '1' ? `M${x} ${y}h1v1h-1z` : '')),
  )
  return (
    <svg
      className="qr"
      role="img"
      aria-label={etiqueta}
      viewBox={`-4 -4 ${lado + 8} ${lado + 8}`}
      shapeRendering="crispEdges"
    >
      <path d={trazo.join('')} />
    </svg>
  )
}

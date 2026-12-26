const POR_PAGINA = 25 // PAGE_SIZE del servidor

interface Props {
  pagina: number
  total: number
  onCambio: (pagina: number) => void
}

/** Anterior y siguiente; no sale si todo cabe en una página. */
export default function Paginacion({ pagina, total, onCambio }: Props) {
  const paginas = Math.ceil(total / POR_PAGINA)
  if (paginas <= 1) return null
  return (
    <div className="paginacion">
      <button
        className="btn secundario"
        disabled={pagina <= 1}
        onClick={() => onCambio(pagina - 1)}
      >
        ← Anterior
      </button>
      <span>
        Página {pagina} de {paginas}
      </span>
      <button
        className="btn secundario"
        disabled={pagina >= paginas}
        onClick={() => onCambio(pagina + 1)}
      >
        Siguiente →
      </button>
    </div>
  )
}

import type { EstadoPago } from '../../api/types'

export interface Punto {
  fecha: string
  total: number
}

const FECHA_DIA: Intl.DateTimeFormatOptions = { day: 'numeric', month: 'short' }
const FECHA_MES: Intl.DateTimeFormatOptions = { month: 'short', year: '2-digit' }

function etiquetaDe(fecha: string, agrupar: 'dia' | 'mes'): string {
  const [anio, mes, dia] = fecha.split('-').map(Number)
  return new Date(anio, mes - 1, dia).toLocaleDateString(
    'es-MX',
    agrupar === 'mes' ? FECHA_MES : FECHA_DIA,
  )
}

/** Barras de documentos emitidos por día (o por mes en periodos largos). */
export function Tendencia({ puntos, agrupar }: { puntos: Punto[]; agrupar: 'dia' | 'mes' }) {
  if (puntos.length === 0) return null
  const maximo = Math.max(1, ...puntos.map((p) => p.total))
  const ancho = 600
  const alto = 120
  const paso = ancho / puntos.length
  const grosor = Math.max(1, paso * 0.72)
  const unidad = agrupar === 'mes' ? 'por mes' : 'por día'
  return (
    <figure className="tendencia">
      <svg
        viewBox={`0 0 ${ancho} ${alto}`}
        role="img"
        aria-label={`Documentos emitidos ${unidad}`}
        preserveAspectRatio="none"
      >
        <line x1="0" x2={ancho} y1={alto - 0.5} y2={alto - 0.5} className="tendencia-base" />
        {puntos.map((p, i) => {
          const barra = (p.total / maximo) * (alto - 6)
          return (
            <rect
              key={p.fecha}
              x={i * paso + (paso - grosor) / 2}
              y={alto - barra}
              width={grosor}
              height={barra}
              rx={Math.min(2, grosor / 2)}
              className="tendencia-barra"
            >
              <title>{`${etiquetaDe(p.fecha, agrupar)}: ${p.total}`}</title>
            </rect>
          )
        })}
      </svg>
      <figcaption>
        <span>{etiquetaDe(puntos[0].fecha, agrupar)}</span>
        <span>
          Máximo {maximo} {unidad}
        </span>
        <span>{etiquetaDe(puntos[puntos.length - 1].fecha, agrupar)}</span>
      </figcaption>
    </figure>
  )
}

export interface FilaBarra {
  nombre: string
  total: number
  cancelados?: number
}

/** Lista de barras horizontales: cada fila con su cantidad. */
export function Barras({ filas }: { filas: FilaBarra[] }) {
  const maximo = Math.max(1, ...filas.map((f) => f.total))
  return (
    <ul className="barras">
      {filas.map((f) => (
        <li key={f.nombre}>
          <span className="barra-nombre">{f.nombre}</span>
          <span className="barra-pista" aria-hidden="true">
            <span className="barra-relleno" style={{ width: `${(f.total / maximo) * 100}%` }} />
          </span>
          <span className="barra-valor">
            {f.total}
            {!!f.cancelados && (
              <small>
                {' '}
                ({f.cancelados} {f.cancelados === 1 ? 'cancelado' : 'cancelados'})
              </small>
            )}
          </span>
        </li>
      ))}
    </ul>
  )
}

/** Una sola barra con el reparto del pago (pagado, no pagado, beca, sin costo). */
export function BarraApilada({
  partes,
}: {
  partes: { clave: EstadoPago; nombre: string; total: number }[]
}) {
  const suma = partes.reduce((n, p) => n + p.total, 0)
  if (suma === 0) return null
  return (
    <div
      className="apilada"
      role="img"
      aria-label={partes.map((p) => `${p.nombre}: ${p.total}`).join(', ')}
    >
      {partes
        .filter((p) => p.total > 0)
        .map((p) => (
          <span
            key={p.clave}
            className={`apilada-parte ${p.clave}`}
            style={{ flexGrow: p.total }}
            title={`${p.nombre}: ${p.total}`}
          />
        ))}
    </div>
  )
}

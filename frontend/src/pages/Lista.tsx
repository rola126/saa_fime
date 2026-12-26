import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { AYUDA_PDF_NO_PAGADO, abrirPdf, mensajeDePdf } from '../api/pdf'
import { codigoConGuiones } from '../api/codigo'
import { ETIQUETA_PAGO } from '../api/types'
import type { Documento, Pagina, TipoDocumento } from '../api/types'
import { useDatos } from '../api/useDatos'
import PagoBadge from '../components/PagoBadge'
import Paginacion from '../components/Paginacion'

const CADA_MINUTO = 60_000

export default function Lista() {
  // Los filtros van en la dirección: al volver de un documento siguen ahí.
  const [filtros, setFiltros] = useSearchParams()
  const q = filtros.get('q') ?? ''
  const pago = filtros.get('pago') ?? ''
  const tipo = filtros.get('tipo') ?? ''
  const pagina = Number(filtros.get('pagina')) || 1
  const [busqueda, setBusqueda] = useState(q)
  const pedida = useRef(q) // la última que puso esta pantalla en la dirección
  const [errorPdf, setErrorPdf] = useState('')

  /** Cambia un filtro; salvo al pasar de página, se vuelve a la primera. */
  function filtrar(clave: string, valor: string) {
    const nuevos = new URLSearchParams(filtros)
    nuevos.delete('pagina')
    if (valor) nuevos.set(clave, valor)
    else nuevos.delete(clave)
    setFiltros(nuevos, { replace: true })
  }

  // Pequeña espera para no consultar en cada tecla.
  useEffect(() => {
    if (busqueda.trim() === q) return
    const espera = setTimeout(() => {
      pedida.current = busqueda.trim()
      filtrar('q', pedida.current)
    }, 250)
    return () => clearTimeout(espera)
  })
  // La cambió el menú «Documentos» o el botón Atrás: lo escrito la sigue.
  useEffect(() => {
    if (q === pedida.current) return
    pedida.current = q
    setBusqueda(q)
  }, [q])

  const { datos: tipos } = useDatos<TipoDocumento[]>('/tipos/', '') // sin ellos solo falta el filtro
  const consulta = new URLSearchParams({ page: String(pagina) })
  if (q) consulta.set('q', q)
  if (pago) consulta.set('estado_pago', pago)
  if (tipo) consulta.set('tipo', tipo)
  const { datos, error, enCurso } = useDatos<Pagina<Documento>>(
    `/documentos/?${consulta}`,
    'No se pudo cargar la lista.',
    CADA_MINUTO,
  )

  return (
    <>
      <h1>Documentos emitidos</h1>
      <div className="filtros">
        <input
          type="search"
          placeholder="Nombre, matrícula, folio, código o recibo"
          aria-label="Buscar"
          value={busqueda}
          onChange={(e) => setBusqueda(e.target.value)}
        />
        <select
          aria-label="Filtrar por tipo de documento"
          value={tipo}
          onChange={(e) => filtrar('tipo', e.target.value)}
        >
          <option value="">Todos los documentos</option>
          {tipos?.map((t) => (
            <option key={t.id} value={t.id}>
              {t.clave} · {t.nombre}
            </option>
          ))}
        </select>
        <select
          aria-label="Filtrar por pago"
          value={pago}
          onChange={(e) => filtrar('pago', e.target.value)}
        >
          <option value="">Todos los pagos</option>
          {Object.entries(ETIQUETA_PAGO).map(([v, l]) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
        </select>
      </div>
      {(error || errorPdf) && <p className="error">{error || errorPdf}</p>}
      {datos && (
        <div className={enCurso ? 'resultado cargando' : 'resultado'}>
          <p>{datos.count} documento(s)</p>
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Folio o código</th>
                <th>Nombre</th>
                <th>Documento</th>
                <th>Fecha</th>
                <th>Pago</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {datos.results.map((d) => (
                <tr key={d.codigo}>
                  <td data-label="Folio o código">
                    <Link className="folio" to={`/documento/${d.folio ?? d.codigo}`}>
                      {d.folio ?? codigoConGuiones(d.codigo)}
                    </Link>
                  </td>
                  <td data-label="Nombre">
                    <div>
                      {d.destinatario}
                      <span className="sub">{d.alumno?.matricula ?? d.identificador}</span>
                    </div>
                  </td>
                  <td data-label="Documento">
                    <div>
                      <span className="clave">{d.tipo_clave}</span> {d.tipo}
                    </div>
                  </td>
                  <td data-label="Fecha">{new Date(d.fecha).toLocaleDateString('es-MX')}</td>
                  <td data-label="Pago">
                    <div>
                      <PagoBadge estado={d.estado_pago} />
                      {d.cancelado && <span className="etiqueta cancelado">Cancelado</span>}
                    </div>
                  </td>
                  <td>
                    {!d.cancelado && (
                      <button
                        className="btn pequeno"
                        disabled={!d.pdf_disponible}
                        title={d.pdf_disponible ? undefined : AYUDA_PDF_NO_PAGADO}
                        onClick={() => {
                          setErrorPdf('')
                          abrirPdf(d.folio ?? d.codigo).catch((e) => setErrorPdf(mensajeDePdf(e)))
                        }}
                      >
                        PDF
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {datos.results.length === 0 && (
                <tr>
                  <td colSpan={6}>Sin resultados.</td>
                </tr>
              )}
            </tbody>
          </table>
          <Paginacion
            pagina={pagina}
            total={datos.count}
            onCambio={(p) => filtrar('pagina', String(p))}
          />
        </div>
      )}
    </>
  )
}

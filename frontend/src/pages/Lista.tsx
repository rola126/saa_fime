import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { AYUDA_PDF_NO_PAGADO, abrirPdf, mensajeDePdf } from '../api/pdf'
import { ETIQUETA_PAGO } from '../api/types'
import type { Documento, Pagina, TipoDocumento } from '../api/types'
import PagoBadge from '../components/PagoBadge'

export default function Lista() {
  const [q, setQ] = useState('')
  const [enlace] = useSearchParams() // el inicio enlaza a los no pagados con ?pago=pendiente
  const [estado, setEstado] = useState(enlace.get('pago') ?? '')
  const [tipo, setTipo] = useState('')
  const [tipos, setTipos] = useState<TipoDocumento[]>([])
  const [pagina, setPagina] = useState(1)
  const [datos, setDatos] = useState<Pagina<Documento> | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .get<TipoDocumento[]>('/tipos/')
      .then(setTipos)
      .catch(() => setTipos([])) // sin tipos solo se pierde el filtro
  }, [])

  useEffect(() => {
    const params = new URLSearchParams({ page: String(pagina) })
    if (q.trim()) params.set('q', q.trim())
    if (estado) params.set('estado_pago', estado)
    if (tipo) params.set('tipo', tipo)
    // Pequeña espera para no consultar en cada tecla.
    const espera = setTimeout(() => {
      api
        .get<Pagina<Documento>>(`/documentos/?${params}`)
        .then((d) => {
          setDatos(d)
          setError('')
        })
        .catch(() => setError('No se pudo cargar la lista.'))
    }, 250)
    return () => clearTimeout(espera)
  }, [q, estado, tipo, pagina])

  const totalPaginas = datos ? Math.max(1, Math.ceil(datos.count / 25)) : 1

  return (
    <>
      <h1>Documentos emitidos</h1>
      <div className="filtros">
        <input
          type="search"
          placeholder="Buscar por nombre, matrícula o folio"
          aria-label="Buscar"
          value={q}
          onChange={(e) => {
            setQ(e.target.value)
            setPagina(1)
          }}
        />
        <select
          aria-label="Filtrar por tipo de documento"
          value={tipo}
          onChange={(e) => {
            setTipo(e.target.value)
            setPagina(1)
          }}
        >
          <option value="">Todos los documentos</option>
          {tipos.map((t) => (
            <option key={t.id} value={t.id}>
              {t.clave} · {t.nombre}
            </option>
          ))}
        </select>
        <select
          aria-label="Filtrar por pago"
          value={estado}
          onChange={(e) => {
            setEstado(e.target.value)
            setPagina(1)
          }}
        >
          <option value="">Todos los pagos</option>
          {Object.entries(ETIQUETA_PAGO).map(([v, l]) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
        </select>
      </div>
      {error && <p className="error">{error}</p>}
      {datos && (
        <>
          <p>{datos.count} documento(s)</p>
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Folio</th>
                <th>Alumno</th>
                <th>Documento</th>
                <th>Fecha</th>
                <th>Pago</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {datos.results.map((d) => (
                <tr key={d.codigo}>
                  <td data-label="Folio">
                    <Link to={`/documento/${d.folio ?? d.codigo}`}>{d.folio ?? 'Sin folio'}</Link>
                  </td>
                  <td data-label="Alumno">
                    <div>
                      {d.destinatario}
                      <span className="sub">{d.alumno?.matricula ?? d.identificador}</span>
                    </div>
                  </td>
                  <td data-label="Documento">
                    <span className="clave">{d.tipo_clave}</span> {d.tipo}
                  </td>
                  <td data-label="Fecha">{new Date(d.fecha).toLocaleDateString('es-MX')}</td>
                  <td data-label="Pago">
                    <PagoBadge estado={d.estado_pago} />
                    {d.cancelado && <span className="etiqueta cancelado">Cancelado</span>}
                  </td>
                  <td>
                    {!d.cancelado && (
                      <button
                        className="btn pequeno"
                        disabled={!d.pdf_disponible}
                        title={d.pdf_disponible ? undefined : AYUDA_PDF_NO_PAGADO}
                        onClick={() =>
                          abrirPdf(d.folio ?? d.codigo).catch((e) => setError(mensajeDePdf(e)))
                        }
                      >
                        PDF
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {datos.results.length === 0 && (
                <tr>
                  <td colSpan={7}>Sin resultados.</td>
                </tr>
              )}
            </tbody>
          </table>
          <div className="paginacion">
            <button
              className="btn secundario"
              disabled={pagina <= 1}
              onClick={() => setPagina(pagina - 1)}
            >
              ← Anterior
            </button>
            <span>
              Página {pagina} de {totalPaginas}
            </span>
            <button
              className="btn secundario"
              disabled={pagina >= totalPaginas}
              onClick={() => setPagina(pagina + 1)}
            >
              Siguiente →
            </button>
          </div>
        </>
      )}
    </>
  )
}

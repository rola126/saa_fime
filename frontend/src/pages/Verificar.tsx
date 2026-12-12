import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api } from '../api/client'
import type { Verificacion } from '../api/types'

/** Página pública a la que apunta el QR del documento. */
export default function Verificar() {
  const { folio = '' } = useParams()
  const [r, setR] = useState<Verificacion | null>(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    api
      .publico<Verificacion>(`/verificar/${encodeURIComponent(folio)}/`)
      .then(setR)
      .catch(() => setError(true))
  }, [folio])

  return (
    <main className="contenido angosto">
      <h1>Verificación de documento</h1>
      {error && <p className="error">No se pudo consultar. Intenta más tarde.</p>}
      {!r && !error && <p>Consultando…</p>}
      {r && !r.encontrado && (
        <p className="error">
          <strong>Folio {r.folio}: no encontrado.</strong> El documento no es auténtico.
        </p>
      )}
      {r?.encontrado && r.valido && (
        <div className="tarjeta valido">
          <p>
            <strong>✔ Documento auténtico y vigente</strong>
          </p>
          <p>
            Folio: {r.folio}
            <br />
            Tipo: {r.tipo}
            <br />A nombre de: {r.nombre_parcial}
            <br />
            Expedido: {r.fecha && new Date(r.fecha).toLocaleDateString('es-MX')}
          </p>
        </div>
      )}
      {r?.encontrado && !r.valido && (
        <p className="error">
          <strong>✘ Documento cancelado o con sello inválido.</strong>
        </p>
      )}
    </main>
  )
}

import { useState } from 'react'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import type { DocumentoDeFicha, FichaDePago } from '../api/types'
import { useDatos } from '../api/useDatos'

/** Con la hora: puede haber dos iguales del mismo día. */
const nombreCon = (d: DocumentoDeFicha) =>
  `${d.nombre} del ${new Date(d.fecha).toLocaleString('es-MX', { dateStyle: 'medium', timeStyle: 'short' })}`

interface Props {
  ficha: FichaDePago
  /** Cambió el documento: se vuelve a pedir la ficha. */
  onCambio: () => void
}

/** Qué se entrega con la ficha: lo hace la secretaria en Trámites y el pago lo libera. */
export default function DocumentoDePago({ ficha, onCambio }: Props) {
  const base = `/pagos/fichas/${ficha.id}/documento/`
  const actual = ficha.documento
  const falta = !actual || actual.cancelado
  const posibles = useDatos<DocumentoDeFicha[]>(
    falta ? base : null,
    'No se pudieron cargar los documentos del alumno.',
  )
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')

  async function elegir(documento: string | null) {
    setOcupado(true)
    setError('')
    try {
      await api.post(base, { documento })
      onCambio()
    } catch (e) {
      setError(primerMensaje(e))
    } finally {
      setOcupado(false)
    }
  }

  return (
    <section className="documento-pago" aria-labelledby="titulo-documento">
      <strong id="titulo-documento">Documento que se entrega</strong>
      {actual && (
        <p>
          {nombreCon(actual)}
          {actual.folio && `, ${actual.folio}`}
          {actual.cancelado && '. Está cancelado: elige el que lo reemplaza.'}
        </p>
      )}
      {!falta && (
        <p className="ayuda">
          {ficha.situacion === 'pagada'
            ? 'Ya se liberó: el alumno lo descarga con el código de su ficha.'
            : 'Se libera solo al confirmar el pago, y el alumno lo descarga con el código de su ficha.'}
        </p>
      )}
      {falta && posibles.datos?.length === 0 && (
        <p className="ayuda">
          Si es una constancia, primero hazla en Trámites como «No pagado» y aparecerá aquí.
        </p>
      )}
      <div className="acciones">
        {falta
          ? posibles.datos?.map((d) => (
              <button
                key={d.codigo}
                className="btn secundario"
                disabled={ocupado}
                onClick={() => void elegir(d.codigo)}
              >
                Entregar {nombreCon(d)}
              </button>
            ))
          : ficha.situacion !== 'pagada' && (
              <button
                className="btn pequeno secundario"
                disabled={ocupado}
                onClick={() => void elegir(null)}
              >
                Quitar el documento
              </button>
            )}
      </div>
      {(error || posibles.error) && (
        <p className="error" role="alert">
          {error || posibles.error}
        </p>
      )}
    </section>
  )
}

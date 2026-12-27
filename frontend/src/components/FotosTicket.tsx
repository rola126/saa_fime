import { useEffect, useState } from 'react'
import type { ChangeEvent } from 'react'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import { MENSAJE_FOTO_ILEGIBLE, TICKET_LADO_MAX, reducirFoto } from '../api/foto'
import type { FichaDePago } from '../api/types'

/** Cómo preparar el ticket: lo leen el personal y el alumno. */
export function MarcarTicket({ id }: { id: string }) {
  return (
    <div id={id} className="ayuda marcar-ticket">
      Antes de la foto, el ticket se marca para saber de quién es:
      <ul>
        <li>por atrás, con el nombre y, si es alumno, la matrícula, o</li>
        <li>por enfrente, con la firma, sin tapar el folio, la fecha ni el monto.</li>
      </ul>
    </div>
  )
}

/** Una foto guardada; se trae con la sesión y al tocarla se abre grande. */
export function Cara({ ruta, nombre }: { ruta: string; nombre: string }) {
  const [url, setUrl] = useState('')
  const [error, setError] = useState(false)

  useEffect(() => {
    let creada = ''
    let vigente = true
    api
      .blob(ruta)
      .then((blob) => {
        if (!vigente) return
        creada = URL.createObjectURL(blob)
        setUrl(creada)
      })
      .catch(() => {
        if (vigente) setError(true)
      })
    return () => {
      vigente = false
      if (creada) URL.revokeObjectURL(creada)
    }
  }, [ruta])

  if (error) return <span className="error">No se pudo abrir: {nombre}.</span>
  if (!url) return <span className="ayuda">Abriendo la foto…</span>
  return (
    <a href={url} target="_blank" rel="noreferrer">
      <img src={url} alt={`${nombre}: ábrela en grande`} />
    </a>
  )
}

interface Props {
  ficha: FichaDePago
  /** Hay una foto más o una menos: se vuelve a pedir la ficha. */
  onCambio: () => void
}

/** Las fotos del ticket del banco, y cómo prepararlo para que se sepa de quién es. */
export default function FotosTicket({ ficha, onCambio }: Props) {
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const base = `/pagos/fichas/${ficha.id}/fotos/`

  async function hacer(accion: () => Promise<unknown>) {
    setOcupado(true)
    setError('')
    try {
      await accion()
      onCambio()
    } catch (e) {
      setError(primerMensaje(e))
    } finally {
      setOcupado(false)
    }
  }

  async function elegir(e: ChangeEvent<HTMLInputElement>) {
    const archivo = e.target.files?.[0]
    e.target.value = '' // permite volver a elegir el mismo archivo
    if (!archivo) return
    const foto = await reducirFoto(archivo, TICKET_LADO_MAX).catch(() => '')
    if (foto) await hacer(() => api.post(base, { foto }))
    else setError(MENSAJE_FOTO_ILEGIBLE)
  }

  return (
    <section className="fotos-ticket" aria-label="Fotos del ticket">
      <label>
        Subir foto del ticket
        <input
          type="file"
          accept="image/*"
          disabled={ocupado}
          onChange={(e) => void elegir(e)}
          aria-describedby="ayuda-ticket"
        />
      </label>
      <MarcarTicket id="ayuda-ticket" />
      {ocupado && <span className="ayuda">Guardando…</span>}
      {error && (
        <span className="error" role="alert">
          {error}
        </span>
      )}
      {ficha.fotos.length > 0 && (
        <ul className="caras">
          {ficha.fotos.map((foto, i) => (
            <li key={foto}>
              <Cara ruta={`${base}${foto}/`} nombre={`Foto ${i + 1} del ticket`} />
              {ficha.situacion !== 'pagada' && (
                <button
                  type="button"
                  className="btn pequeno secundario"
                  aria-label={`Quitar la foto ${i + 1}`}
                  disabled={ocupado}
                  onClick={() => {
                    if (window.confirm('¿Quitar esta foto del ticket?'))
                      void hacer(() => api.delete(`${base}${foto}/`))
                  }}
                >
                  Quitar
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

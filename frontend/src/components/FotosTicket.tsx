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

/** Una foto guardada; se trae con la sesión y al tocarla se abre con zoom y rotación. */
export function Cara({ ruta, nombre }: { ruta: string; nombre: string }) {
  const [url, setUrl] = useState('')
  const [error, setError] = useState(false)
  const [abierta, setAbierta] = useState(false)
  const [zoom, setZoom] = useState(1)
  const [giro, setGiro] = useState(0)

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

  useEffect(() => {
    if (!abierta) return
    function tecla(e: KeyboardEvent) {
      if (e.key === 'Escape') setAbierta(false)
    }
    window.addEventListener('keydown', tecla)
    return () => window.removeEventListener('keydown', tecla)
  }, [abierta])

  function restablecer() {
    setZoom(1)
    setGiro(0)
  }

  if (error) return <span className="error">No se pudo abrir: {nombre}.</span>
  if (!url) return <span className="ayuda">Abriendo la foto…</span>
  return (
    <>
      <button
        type="button"
        className="cara-boton"
        aria-label={`Ver ${nombre} en grande`}
        onClick={() => {
          restablecer()
          setAbierta(true)
        }}
      >
        <img src={url} alt={`${nombre}: ábrela en grande`} />
      </button>
      {abierta && (
        <div
          className="visor-foto-fondo"
          role="dialog"
          aria-modal="true"
          aria-label={nombre}
          onClick={(e) => {
            if (e.target === e.currentTarget) setAbierta(false)
          }}
        >
          <div className="visor-foto-marco">
            <div className="visor-foto-controles">
              <strong>{nombre}</strong>
              <button
                type="button"
                className="btn secundario pequeno"
                onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
              >
                Alejar (−)
              </button>
              <button
                type="button"
                className="btn secundario pequeno"
                onClick={() => setZoom((z) => Math.min(4, Number((z + 0.25).toFixed(2))))}
              >
                Acercar (+)
              </button>
              <button
                type="button"
                className="btn secundario pequeno"
                onClick={() => setGiro((g) => (g - 90) % 360)}
              >
                Rotar ↺
              </button>
              <button
                type="button"
                className="btn secundario pequeno"
                onClick={() => setGiro((g) => (g + 90) % 360)}
              >
                Rotar ↻
              </button>
              <button type="button" className="btn secundario pequeno" onClick={restablecer}>
                Restablecer
              </button>
              <a className="btn secundario pequeno" href={url} target="_blank" rel="noreferrer">
                Abrir aparte
              </a>
              <button type="button" className="btn pequeno" onClick={() => setAbierta(false)}>
                Cerrar
              </button>
            </div>
            <div className="visor-foto-lienzo">
              <img
                src={url}
                alt={nombre}
                style={{ transform: `scale(${zoom}) rotate(${giro}deg)` }}
              />
            </div>
          </div>
        </div>
      )}
    </>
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

import { useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, api } from '../api/client'
import type { Documento } from '../api/types'
import { DOMINIO_CORREO, esCorreoDelDominio } from '../utils/correo'
import { urlWhatsapp } from '../utils/whatsapp'

interface Props {
  doc: Documento
  /** El servidor tiene configurado el correo (variables EMAIL_* en .env). */
  correoConfigurado: boolean
  /** Solo se envía a direcciones de este dominio (lo dicta el servidor). */
  dominioCorreo?: string
}

function motivo(error: unknown): string {
  if (error instanceof ApiError) {
    const detalle = error.detalle.detail
    if (typeof detalle === 'string') return detalle
    return error.campos().correo ?? 'No se pudo enviar el correo.'
  }
  return 'Error de conexión.'
}

/** Mandar el documento: por correo (lo envía el servidor) o abriendo WhatsApp. */
export default function EnviarDocumento({
  doc,
  correoConfigurado,
  dominioCorreo = DOMINIO_CORREO,
}: Props) {
  const [correo, setCorreo] = useState('')
  const [telefono, setTelefono] = useState('')
  const [enviando, setEnviando] = useState(false)
  const [aviso, setAviso] = useState('')
  const [error, setError] = useState('')

  async function enviarCorreo(e: FormEvent) {
    e.preventDefault()
    setAviso('')
    setError('')
    if (!esCorreoDelDominio(correo, dominioCorreo)) {
      setError(`Solo se puede enviar a correos institucionales (@${dominioCorreo}).`)
      return
    }
    setEnviando(true)
    try {
      const r = await api.post<{ detail: string }>(`/documentos/${doc.folio}/correo/`, {
        correo: correo.trim(),
      })
      setAviso(r.detail)
      setCorreo('')
    } catch (err) {
      setError(motivo(err))
    } finally {
      setEnviando(false)
    }
  }

  function abrirWhatsapp(e: FormEvent) {
    e.preventDefault()
    setAviso('')
    setError('')
    const mensaje =
      `Hola, te envío tu ${doc.tipo} con folio ${doc.folio}, expedido por la FIME. ` +
      'Va adjunto a este mensaje.'
    const url = urlWhatsapp(telefono, mensaje)
    if (!url) {
      setError('Escribe el número de WhatsApp a 10 dígitos (o con la lada del país).')
      return
    }
    window.open(url, '_blank', 'noopener,noreferrer')
  }

  return (
    <section className="enviar">
      <h2>Enviar el documento</h2>
      {correoConfigurado ? (
        <form onSubmit={enviarCorreo} className="formulario">
          <label>
            Correo del destinatario
            <input
              type="email"
              required
              maxLength={254}
              value={correo}
              onChange={(e) => setCorreo(e.target.value)}
              placeholder={`nombre@${dominioCorreo}`}
            />
          </label>
          <button className="btn" disabled={enviando}>
            {enviando ? 'Enviando…' : 'Enviar por correo'}
          </button>
          <span className="ayuda">
            Solo correos @{dominioCorreo}. Se manda el PDF adjunto y no se guarda la dirección.
          </span>
        </form>
      ) : (
        <p className="ayuda">
          El envío por correo no está configurado en el servidor (el administrador debe definir las
          variables EMAIL_* en .env).
        </p>
      )}
      <form onSubmit={abrirWhatsapp} className="formulario">
        <label>
          Número de WhatsApp
          <input
            type="tel"
            inputMode="tel"
            required
            value={telefono}
            onChange={(e) => setTelefono(e.target.value)}
            placeholder="866 123 4567"
          />
        </label>
        <button className="btn secundario">Abrir WhatsApp</button>
        <span className="ayuda">
          Se abre la conversación con el mensaje escrito. Descarga el PDF y adjúntalo tú en
          WhatsApp.
        </span>
      </form>
      {aviso && (
        <p className="aviso" role="status">
          {aviso}
        </p>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </section>
  )
}

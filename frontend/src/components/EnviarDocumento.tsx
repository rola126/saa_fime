import { useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, api } from '../api/client'
import type { Documento } from '../api/types'
import { DOMINIO_CORREO, direccionCompleta, limpiarUsuario, usuarioValido } from '../utils/correo'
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
  const [usuario, setUsuario] = useState('') // lo que va antes del @
  const [telefono, setTelefono] = useState('')
  const [enviando, setEnviando] = useState(false)
  const [aviso, setAviso] = useState('')
  const [error, setError] = useState('')

  async function enviarCorreo(e: FormEvent) {
    e.preventDefault()
    setAviso('')
    setError('')
    if (!usuarioValido(usuario)) {
      setError(
        `Escribe solo lo que va antes del @ (letras, números y . _ -): el @${dominioCorreo} ya está puesto.`,
      )
      return
    }
    setEnviando(true)
    try {
      const r = await api.post<{ detail: string }>(
        `/documentos/${doc.folio ?? doc.codigo}/correo/`,
        {
          correo: direccionCompleta(usuario, dominioCorreo),
        },
      )
      setAviso(r.detail)
      setUsuario('')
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
      `Hola, te envío tu ${doc.tipo}${doc.folio ? ` con folio ${doc.folio}` : ''}, expedido por la FIME. ` +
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
          <div className="correo-campo">
            <label htmlFor="correo-usuario">Correo del destinatario</label>
            <div className="correo-entrada">
              <input
                id="correo-usuario"
                type="text"
                inputMode="email"
                autoComplete="off"
                autoCapitalize="none"
                spellCheck={false}
                required
                maxLength={64}
                value={usuario}
                onChange={(e) => setUsuario(limpiarUsuario(e.target.value, dominioCorreo))}
                placeholder="nombre.apellido"
              />
              <span className="correo-dominio">@{dominioCorreo}</span>
            </div>
            <span className="ayuda" aria-live="polite">
              {usuarioValido(usuario)
                ? `Se enviará a ${direccionCompleta(usuario, dominioCorreo)}`
                : `Escribe solo lo que va antes del @; el @${dominioCorreo} ya está puesto.`}
            </span>
          </div>
          <button className="btn" disabled={enviando}>
            {enviando ? 'Enviando…' : 'Enviar por correo'}
          </button>
          <span className="ayuda">Se manda el PDF adjunto y no se guarda la dirección.</span>
        </form>
      ) : (
        <p className="ayuda">
          El envío por correo no está activado. Pídelo al administrador del sistema.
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

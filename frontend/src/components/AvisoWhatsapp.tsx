import { useState } from 'react'
import { urlWhatsapp } from '../utils/whatsapp'
import { Campo } from './administracion/Formulario'

interface Props {
  titulo: string
  mensaje: string
}

/** Aviso rápido por WhatsApp con texto listo; no guarda el celular. */
export default function AvisoWhatsapp({ titulo, mensaje }: Props) {
  const [celular, setCelular] = useState('')
  const [error, setError] = useState('')
  const [copiado, setCopiado] = useState(false)

  function abrir() {
    const url = urlWhatsapp(celular, mensaje)
    setError(url ? '' : 'Escribe su celular a 10 dígitos.')
    if (url) window.open(url, '_blank', 'noopener,noreferrer')
  }

  async function copiar() {
    setError('')
    try {
      await navigator.clipboard.writeText(mensaje)
      setCopiado(true)
      window.setTimeout(() => setCopiado(false), 2500)
    } catch {
      setError('Este navegador no deja copiarlo.')
    }
  }

  return (
    <section className="documento-pago" aria-label={titulo}>
      <strong>{titulo}</strong>
      <div className="edicion">
        <Campo etiqueta="Su celular" ayuda="No se guarda." error={error}>
          <input
            type="tel"
            inputMode="tel"
            autoComplete="off"
            placeholder="866 123 4567"
            value={celular}
            onChange={(e) => setCelular(e.target.value)}
          />
        </Campo>
        <div className="acciones">
          <button type="button" className="btn secundario pequeno" onClick={abrir}>
            Avisar por WhatsApp
          </button>
          <button type="button" className="btn secundario pequeno" onClick={() => void copiar()}>
            {copiado ? 'Mensaje copiado' : 'Copiar mensaje'}
          </button>
        </div>
      </div>
    </section>
  )
}

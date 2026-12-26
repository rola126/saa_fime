import { useState } from 'react'
import { useAuth } from '../auth/AuthContext'
import type { FichaDePago } from '../api/types'
import { direccionAlumnos } from '../utils/direccion'
import { pesos } from '../utils/pesos'
import { urlWhatsapp } from '../utils/whatsapp'
import { Campo } from './administracion/Formulario'

/** El enlace de su ficha, para mandárselo a quien paga: con él la valida, sin cuenta. */
export default function EnviarEnlace({ ficha }: { ficha: FichaDePago }) {
  const [celular, setCelular] = useState('')
  const [error, setError] = useState('')
  const [copiado, setCopiado] = useState(false)
  const { perfil } = useAuth()
  const enlace = `${direccionAlumnos(perfil)}/avisar/${ficha.codigo}`
  const mensaje =
    `Hola, te escribe la FIME Unidad Norte. Este es tu pago: ${ficha.concepto}, ` +
    `${pesos(ficha.monto)}. Aquí revisas que esté bien, bajas tu ficha y nos avisas ` +
    `cuando pagues: ${enlace}`

  function abrirWhatsapp() {
    const url = urlWhatsapp(celular, mensaje)
    setError(url ? '' : 'Escribe su celular a 10 dígitos.')
    if (url) window.open(url, '_blank', 'noopener,noreferrer')
  }

  async function copiar() {
    try {
      await navigator.clipboard.writeText(enlace)
      setCopiado(true)
    } catch {
      setError(`Este navegador no deja copiarlo. Es: ${enlace}`)
    }
  }

  return (
    <section className="documento-pago" aria-labelledby="titulo-enlace">
      <strong id="titulo-enlace">Mandarle su enlace</strong>
      <p className="ayuda">
        Con él revisa lo que se le cobra, baja su ficha y avisa que pagó. No necesita cuenta.
      </p>
      <form
        className="edicion"
        aria-label="Mandarle su enlace"
        onSubmit={(e) => {
          e.preventDefault()
          abrirWhatsapp()
        }}
      >
        <Campo etiqueta="Su celular" ayuda="No se guarda." error={error}>
          <input
            type="tel"
            inputMode="tel"
            autoComplete="off"
            placeholder="866 123 4567"
            value={celular}
            onChange={(e) => setCelular(e.target.value)}
            required
          />
        </Campo>
        <div className="acciones">
          <button className="btn secundario">WhatsApp</button>
          <a
            className="btn secundario"
            href={`mailto:?subject=${encodeURIComponent('Tu pago en la FIME Unidad Norte')}&body=${encodeURIComponent(mensaje)}`}
          >
            Correo
          </a>
          <button className="btn secundario" type="button" onClick={() => void copiar()}>
            {copiado ? 'Copiado' : 'Copiar enlace'}
          </button>
        </div>
      </form>
    </section>
  )
}

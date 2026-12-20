import { useState } from 'react'
import type { ChangeEvent } from 'react'
import { MENSAJE_FOTO_ILEGIBLE, reducirFoto } from '../api/foto'
import CamaraFoto from './CamaraFoto'

interface Props {
  /** Foto elegida como data URL, o '' si no hay. */
  valor: string
  error?: string
  onChange: (fotoDataUrl: string) => void
}

/** Elegir o tomar la fotografía del alumno, con vista previa del recorte de la hoja. */
export default function FotoCampo({ valor, error, onChange }: Props) {
  const [leyendo, setLeyendo] = useState(false)
  const [aviso, setAviso] = useState('')
  const [camaraAbierta, setCamaraAbierta] = useState(false)
  // La cámara solo la da el navegador en una conexión segura (HTTPS) o en localhost.
  const hayCamara = typeof navigator !== 'undefined' && !!navigator.mediaDevices?.getUserMedia

  function tomada(foto: string) {
    setAviso('')
    setCamaraAbierta(false)
    onChange(foto)
  }

  async function elegir(e: ChangeEvent<HTMLInputElement>) {
    const archivo = e.target.files?.[0]
    e.target.value = '' // permite volver a elegir el mismo archivo
    if (!archivo) return
    setCamaraAbierta(false)
    setAviso('')
    setLeyendo(true)
    try {
      onChange(await reducirFoto(archivo))
    } catch {
      setAviso(MENSAJE_FOTO_ILEGIBLE)
    } finally {
      setLeyendo(false)
    }
  }

  return (
    <div className="foto-campo">
      <div className="foto-marco">
        {valor ? <img src={valor} alt="Vista previa de la fotografía" /> : <span>Sin foto</span>}
      </div>
      <div className="foto-controles">
        <label>
          Fotografía del alumno (opcional)
          <input type="file" accept="image/*" onChange={elegir} disabled={leyendo} />
        </label>
        <span className="ayuda">
          De frente, fondo claro y rostro visible. Se recorta a tamaño infantil (2.5 × 3 cm) como se
          ve aquí. Queda sellada en este documento y quien verifique el código la verá en el portal.
        </span>
        {camaraAbierta ? (
          <CamaraFoto onCapturar={tomada} onCerrar={() => setCamaraAbierta(false)} />
        ) : hayCamara ? (
          <button
            type="button"
            className="btn secundario pequeno"
            disabled={leyendo}
            onClick={() => setCamaraAbierta(true)}
          >
            Usar cámara
          </button>
        ) : (
          <span className="ayuda">
            La cámara solo está disponible con conexión segura (HTTPS) o desde localhost: elige un
            archivo.
          </span>
        )}
        {leyendo && <span className="ayuda">Preparando fotografía…</span>}
        {(aviso || error) && (
          <span className="error" role="alert">
            {aviso || error}
          </span>
        )}
        {valor && (
          <button type="button" className="btn secundario pequeno" onClick={() => onChange('')}>
            Quitar fotografía
          </button>
        )}
      </div>
    </div>
  )
}

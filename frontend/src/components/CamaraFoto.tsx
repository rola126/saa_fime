import { useEffect, useRef, useState } from 'react'
import { fotoDeVideo, mensajeDeCamara } from '../api/foto'

interface Props {
  /** Foto tomada, ya recortada a 5:6, como data URL. */
  onCapturar: (fotoDataUrl: string) => void
  onCerrar: () => void
}

/** Vista de la cámara web con el marco 5:6 de la hoja y el botón para tomar la foto. */
export default function CamaraFoto({ onCapturar, onCerrar }: Props) {
  const video = useRef<HTMLVideoElement>(null)
  const [lista, setLista] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let flujo: MediaStream | null = null
    let cerrado = false
    navigator.mediaDevices
      .getUserMedia({
        video: { facingMode: 'user', width: { ideal: 1280 }, height: { ideal: 960 } },
        audio: false,
      })
      .then((f) => {
        if (cerrado) return f.getTracks().forEach((t) => t.stop())
        flujo = f
        if (video.current) {
          video.current.srcObject = f
          void video.current.play()?.catch(() => {}) // algunos navegadores lo exigen
        }
      })
      .catch((e: unknown) => setError(mensajeDeCamara(e)))
    return () => {
      cerrado = true
      flujo?.getTracks().forEach((t) => t.stop()) // apaga la luz de la cámara
    }
  }, [])

  function tomar() {
    if (!video.current) return
    try {
      onCapturar(fotoDeVideo(video.current))
    } catch (e) {
      setError(e instanceof Error ? e.message : mensajeDeCamara(e))
    }
  }

  return (
    <div className="camara">
      {error ? (
        <span className="error" role="alert">
          {error}
        </span>
      ) : (
        <div className="camara-marco">
          <video
            ref={video}
            autoPlay
            muted
            playsInline
            aria-label="Vista de la cámara"
            onLoadedMetadata={() => setLista(true)}
          />
        </div>
      )}
      <div className="camara-botones">
        {!error && (
          <button type="button" className="btn pequeno" disabled={!lista} onClick={tomar}>
            Tomar foto
          </button>
        )}
        <button type="button" className="btn secundario pequeno" onClick={onCerrar}>
          {error ? 'Cerrar' : 'Cancelar'}
        </button>
      </div>
    </div>
  )
}

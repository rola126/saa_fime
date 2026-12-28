import { useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import { useDatos } from '../api/useDatos'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { conHora } from '../utils/fecha'

interface Pantalla {
  id: number
  nombre: string
  visto: string | null
  /** Solo viene al hacerlo. */
  enlace: string
}

const CADA_MINUTO = 60_000

/** Las tabletas o computadoras que muestran el código; cada una se abre con su enlace. */
export default function Checadores() {
  const avisar = useAvisar()
  const [nombre, setNombre] = useState('')
  const [nuevo, setNuevo] = useState<Pantalla | null>(null)
  const { datos, error, recargar } = useDatos<Pantalla[]>(
    '/horarios/checadores/',
    'No se pudieron cargar los checadores.',
    CADA_MINUTO,
  )
  const enlace = nuevo ? `${window.location.origin}/checador#${nuevo.enlace}` : ''

  async function hacer(accion: Promise<Pantalla | void>) {
    try {
      setNuevo((await accion) ?? null)
      recargar()
      return true
    } catch (e) {
      avisar(primerMensaje(e), 'error')
      return false
    }
  }

  async function agregar(e: FormEvent) {
    e.preventDefault()
    if (await hacer(api.post<Pantalla>('/horarios/checadores/', { nombre }))) setNombre('')
  }

  return (
    <>
      <h1>Checadores</h1>
      <p className="ayuda">
        Sirve cualquier tableta o computadora con internet. Muestra un código que cambia cada pocos
        segundos y los docentes lo escanean con su celular al llegar.
      </p>
      {error && <p className="error">{error}</p>}
      <form className="herramientas" onSubmit={(e) => void agregar(e)}>
        <label>
          Dónde va a estar
          <input
            value={nombre}
            maxLength={80}
            required
            placeholder="Entrada principal"
            onChange={(e) => setNombre(e.target.value)}
          />
        </label>
        <button className="btn">Agregar checador</button>
      </form>
      {nuevo && (
        <section className="documento-pago" aria-labelledby="titulo-nuevo">
          <strong id="titulo-nuevo">Enlace de «{nuevo.nombre}»</strong>
          <p>
            Ábrelo en esa tableta o computadora y déjalo a la vista. Solo se muestra esta vez, y es
            como una llave: no lo mandes a un grupo.
          </p>
          <p className="texto-libre">
            <code>{enlace}</code>
          </p>
          <div className="acciones">
            <button
              className="btn secundario"
              onClick={() =>
                void navigator.clipboard.writeText(enlace).then(
                  () => avisar('Se copió el enlace.'),
                  () => avisar('Este navegador no deja copiarlo.', 'error'),
                )
              }
            >
              Copiar enlace
            </button>
            <a className="btn secundario" href={enlace} target="_blank" rel="noreferrer">
              Abrirlo aquí
            </a>
          </div>
        </section>
      )}
      <ul className="derivaciones">
        {datos?.map((c) => (
          <li key={c.id}>
            <strong>{c.nombre}</strong>
            <span>{c.visto ? `Encendido: ${conHora(c.visto)}` : 'Sin abrir todavía'}</span>
            <span className="entero chips">
              <button
                className="como-enlace"
                aria-label={`Otro enlace para ${c.nombre}`}
                onClick={() => {
                  if (
                    window.confirm(`La pantalla que ya está abierta en «${c.nombre}» se apagará.`)
                  )
                    void hacer(api.post<Pantalla>(`/horarios/checadores/${c.id}/enlace/`, {}))
                }}
              >
                Otro enlace
              </button>
              <button
                className="como-enlace"
                aria-label={`Quitar ${c.nombre}`}
                onClick={() => {
                  if (window.confirm(`¿Quitar «${c.nombre}»? Lo que ya se registró se conserva.`))
                    void hacer(api.delete(`/horarios/checadores/${c.id}/`))
                }}
              >
                Quitar
              </button>
            </span>
          </li>
        ))}
      </ul>
      {datos?.length === 0 && <p className="vacio">Todavía no hay ninguno.</p>}
    </>
  )
}

import { useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import { useDatos } from '../api/useDatos'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { conHora } from '../utils/fecha'

interface Checador {
  id: number
  nombre: string
  /** La del aparato; una tableta no tiene. */
  serie: string | null
  visto: string | null
  /** El de una tableta; solo viene al hacerlo. */
  enlace: string
  conectado: boolean
  desconocidos: string[]
  adelantado: boolean
}

const CADA_MINUTO = 60_000

function comoVa(c: Checador) {
  if (!c.visto) return c.serie ? 'Todavía no se conecta' : 'Sin abrir'
  return c.conectado ? 'Conectado' : 'No responde'
}

/** Los aparatos de red, que se dan de alta por su serie, y las tabletas, que se abren con un enlace. */
export default function Checadores() {
  const avisar = useAvisar()
  const [nombre, setNombre] = useState('')
  const [serie, setSerie] = useState('')
  const [nuevo, setNuevo] = useState<Checador | null>(null)
  const { datos, error, recargar } = useDatos<Checador[]>(
    '/horarios/checadores/',
    'No se pudieron cargar los checadores.',
    CADA_MINUTO,
  )
  const enlace = nuevo ? `${window.location.origin}/checador#${nuevo.enlace}` : ''

  async function hacer(accion: Promise<Checador | void>) {
    try {
      const hecho = await accion
      setNuevo(hecho?.enlace ? hecho : null)
      recargar()
      return true
    } catch (e) {
      avisar(primerMensaje(e), 'error')
      return false
    }
  }

  async function agregar(e: FormEvent) {
    e.preventDefault()
    const datos = { nombre, serie: serie.trim() }
    if (await hacer(api.post<Checador>('/horarios/checadores/', datos))) {
      setNombre('')
      setSerie('')
    }
  }

  return (
    <>
      <h1>Checadores</h1>
      <p className="ayuda">
        El checador se conecta a la red y manda solo cada registro. Agrégalo con su número de serie,
        que viene en su etiqueta o en su menú, «Información del sistema».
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
        <label>
          Número de serie (vacío si es una tableta)
          <input
            value={serie}
            maxLength={20}
            autoCapitalize="characters"
            onChange={(e) => setSerie(e.target.value)}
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
            <span className={c.visto && !c.conectado ? 'falta' : undefined}>{comoVa(c)}</span>
            <span className="entero">
              {c.serie ? `Serie ${c.serie}` : 'Tableta'}
              {c.visto && `. Última vez: ${conHora(c.visto)}`}
            </span>
            {c.adelantado && (
              <span className="entero falta">
                Su hora está adelantada: revísala en el aparato. Lo que mandó con hora futura no se
                guardó.
              </span>
            )}
            {c.desconocidos.length > 0 && (
              <span className="entero falta">
                Estos números no son el expediente de nadie: {c.desconocidos.join(', ')}. Corrígelos
                en Personas, Empleados, y apaga y prende el checador para que los mande otra vez.
              </span>
            )}
            <span className="entero chips">
              {!c.serie && (
                <button
                  className="como-enlace"
                  aria-label={`Otro enlace para ${c.nombre}`}
                  onClick={() => {
                    if (
                      window.confirm(`La pantalla que ya está abierta en «${c.nombre}» se apagará.`)
                    )
                      void hacer(api.post<Checador>(`/horarios/checadores/${c.id}/enlace/`, {}))
                  }}
                >
                  Otro enlace
                </button>
              )}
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
      <details open={datos?.some((c) => c.serie && !c.visto)}>
        <summary>Cómo conectar un checador</summary>
        <ol>
          <li>
            En su menú, pon «Tipo de dispositivo» en asistencia. Hazlo primero: al cambiarlo se
            borra lo que tenga.
          </li>
          <li>Conéctalo a la red, por cable o por wifi.</li>
          <li>
            En «Red» busca «Configuración del servidor en la nube», que a veces se llama «ADMS».
            Enciende «Nombre de dominio» y «HTTPS», y deja apagado el proxy.
          </li>
          <li>
            Ahí mismo escribe la dirección <code>{window.location.origin}</code> y el puerto{' '}
            <code>{window.location.port || 443}</code>. En un minuto aquí debe decir «Conectado».
          </li>
          <li>
            Da de alta a cada persona con su número de expediente, y su huella, su rostro o su
            tarjeta. Eso se queda en el aparato: aquí no se recibe.
          </li>
        </ol>
      </details>
    </>
  )
}

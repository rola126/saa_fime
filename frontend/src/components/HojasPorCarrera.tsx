import { useState } from 'react'
import type { ReactNode } from 'react'
import { primerMensaje } from '../api/errores'
import { abrirArchivo } from '../api/pdf'
import { useDatos } from '../api/useDatos'
import { Campo } from './administracion/Formulario'
import Panel from './administracion/Panel'

export interface DeCarrera {
  carrera: string
  faltan: number
}

interface Props<T> {
  titulo: string
  /** Con GET dice cuántos faltan en cada carrera; con POST da el PDF de una. */
  ruta: string
  boton: string
  opcion: (de: T) => string
  /** Cuántos papelitos van a salir. */
  cuantos: (de: T) => number
  /** Lo que se manda, además de la carrera. */
  cuerpo?: object
  /** Qué hay que saber de la carrera que se eligió. */
  sobre: (de: T) => ReactNode
  /** Qué decir si no falta nadie en ninguna. */
  nadie: string
  children: ReactNode
  onCerrar: () => void
}

/** Un papelito por alumno de una carrera, para repartirlos. */
export default function HojasPorCarrera<T extends DeCarrera>({
  titulo,
  ruta,
  boton,
  opcion,
  cuantos,
  cuerpo,
  sobre,
  nadie,
  children,
  onCerrar,
}: Props<T>) {
  const { datos: carreras, error, recargar } = useDatos<T[]>(ruta, 'No se pudo cargar la lista.')
  const [carrera, setCarrera] = useState('')
  const [falla, setFalla] = useState('')
  const [enviando, setEnviando] = useState(false)
  const elegida = carreras?.find((c) => c.carrera === carrera)

  async function sacar() {
    setEnviando(true)
    setFalla('')
    try {
      await abrirArchivo(ruta, { carrera, ...cuerpo })
      recargar()
    } catch (e) {
      setFalla(primerMensaje(e))
    }
    setEnviando(false)
  }

  return (
    <Panel titulo={titulo} onCerrar={onCerrar}>
      {children}
      {error && <p className="error">{error}</p>}
      {carreras?.length === 0 && <p className="vacio">{nadie}</p>}
      {carreras && carreras.length > 0 && (
        <form
          className="edicion"
          aria-label={titulo}
          onSubmit={(e) => {
            e.preventDefault()
            void sacar()
          }}
        >
          <Campo etiqueta="Carrera" error={falla}>
            <select
              value={carrera}
              onChange={(e) => {
                setCarrera(e.target.value)
                setFalla('')
              }}
              required
            >
              <option value="">Elige una</option>
              {carreras.map((c) => (
                <option key={c.carrera} value={c.carrera} disabled={c.faltan === 0}>
                  {opcion(c)}
                </option>
              ))}
            </select>
          </Campo>
          {elegida && sobre(elegida)}
          <div className="acciones">
            <button className="btn" disabled={enviando || !elegida || !cuantos(elegida)}>
              {enviando ? 'Un momento…' : boton}
            </button>
          </div>
        </form>
      )}
    </Panel>
  )
}

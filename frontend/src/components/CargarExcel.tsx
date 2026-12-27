import { useRef, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { api } from '../api/client'
import { listaDeErrores, primerMensaje } from '../api/errores'
import { guardarArchivo } from '../api/reportes'
import { useAvisar } from './administracion/contextoAvisos'

interface Props<R> {
  /** Lo que se carga: «materias» de `/horarios/materias/`, con su machote y su importar. */
  que: string
  ruta: string
  /** Lo que va con el archivo. */
  con?: Record<string, string>
  onCargado: (resultado: R) => void
  /** Cómo se llena. */
  children: ReactNode
}

/** Subir varios de una vez desde un Excel; si algo está mal dice en qué fila. */
export default function CargarExcel<R>({ que, ruta, con = {}, onCargado, children }: Props<R>) {
  const avisar = useAvisar()
  const [archivo, setArchivo] = useState<File | null>(null)
  const [errores, setErrores] = useState<string[]>([])
  const [cargando, setCargando] = useState(false)
  const entrada = useRef<HTMLInputElement>(null)

  async function descargar() {
    try {
      guardarArchivo(await api.blob(`${ruta}machote/`), `machote_${que}.xlsx`)
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  async function cargar(e: FormEvent) {
    e.preventDefault()
    if (!archivo) return
    setCargando(true)
    setErrores([])
    try {
      const formulario = new FormData()
      for (const [campo, valor] of Object.entries(con)) formulario.append(campo, valor)
      formulario.append('archivo', archivo)
      const r = await api.postForm<R>(`${ruta}importar/`, formulario)
      setArchivo(null)
      if (entrada.current) entrada.current.value = ''
      onCargado(r)
    } catch (err) {
      setErrores(listaDeErrores(err, 'archivo'))
    } finally {
      setCargando(false)
    }
  }

  return (
    <details>
      <summary>Cargar desde Excel</summary>
      <p className="ayuda">{children}</p>
      <form className="herramientas" onSubmit={(e) => void cargar(e)}>
        <label>
          Archivo de Excel
          <input
            ref={entrada}
            type="file"
            accept=".xlsx,.xls"
            onChange={(e) => {
              setArchivo(e.target.files?.[0] ?? null)
              setErrores([])
            }}
          />
        </label>
        <button className="btn" disabled={!archivo || cargando}>
          {cargando ? 'Cargando…' : `Cargar ${que}`}
        </button>
        <button className="btn secundario" type="button" onClick={() => void descargar()}>
          Descargar machote
        </button>
      </form>
      {errores.length > 0 && (
        <ul className="errores-texto" role="alert">
          {errores.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      )}
    </details>
  )
}

import { useState } from 'react'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import type { FichaDePago, ReciboDePago } from '../api/types'
import { Campo } from './administracion/Formulario'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }

interface Props {
  ficha: FichaDePago
  recibo: ReciboDePago | null
  /** Quien valida pagos lo guarda; los demás solo lo ven. */
  guarda: boolean
  onCambio: () => void
}

/** El recibo oficial se hace en el sistema de la Universidad: aquí queda como evidencia. */
export default function ReciboOficial({ ficha, recibo, guarda, onCambio }: Props) {
  const ruta = `/pagos/fichas/${ficha.id}/recibo/`
  const [abierto, setAbierto] = useState(false)
  const [folio, setFolio] = useState(recibo?.folio ?? '')
  const [pdf, setPdf] = useState<File>()
  const [error, setError] = useState('')
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [ocupado, setOcupado] = useState(false)

  async function guardar() {
    const datos = new FormData()
    datos.append('folio', folio)
    if (pdf) datos.append('pdf', pdf)
    setOcupado(true)
    setErrores(SIN_ERRORES)
    try {
      await api.postForm(ruta, datos)
      setAbierto(false)
      setPdf(undefined)
      onCambio()
    } catch (e) {
      setErrores(erroresDeFormulario(e))
    } finally {
      setOcupado(false)
    }
  }

  async function quitar() {
    if (!window.confirm('¿Quitar este recibo de la ficha?')) return
    setError('')
    try {
      await api.delete(ruta)
      setFolio('')
      onCambio()
    } catch (e) {
      setError(primerMensaje(e))
    }
  }

  return (
    <section className="documento-pago" aria-labelledby="titulo-recibo">
      <strong id="titulo-recibo">Recibo oficial</strong>
      {recibo ? (
        <>
          <p>{recibo.folio}</p>
          <p className="ayuda">
            Lo guardó {recibo.guardado_por}.{' '}
            {recibo.con_pdf
              ? 'Quien pagó lo descarga con el código de su ficha.'
              : 'Falta subir su PDF.'}
          </p>
        </>
      ) : (
        <p className="ayuda">
          Falta. Hazlo en el sistema de la Universidad y guarda aquí su número y su PDF.
        </p>
      )}
      <div className="acciones">
        {recibo?.con_pdf && (
          <button
            className="btn secundario"
            onClick={() => {
              setError('')
              abrirArchivo(`${ruta}pdf/`).catch((e) => setError(mensajeDePdf(e)))
            }}
          >
            Ver el recibo
          </button>
        )}
        {guarda && !abierto && (
          <button className="btn secundario" onClick={() => setAbierto(true)}>
            {recibo ? 'Cambiar el recibo' : 'Guardar el recibo oficial'}
          </button>
        )}
        {guarda && recibo && !abierto && (
          <button className="btn secundario" onClick={() => void quitar()}>
            Quitar el recibo
          </button>
        )}
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {abierto && (
        <form
          className="edicion"
          aria-label="Guardar el recibo oficial"
          onSubmit={(e) => {
            e.preventDefault()
            void guardar()
          }}
        >
          <div className="edicion-campos">
            <Campo etiqueta="Número del recibo" error={errores.campos.folio}>
              <input
                value={folio}
                onChange={(e) => setFolio(e.target.value)}
                maxLength={40}
                autoComplete="off"
                spellCheck={false}
                autoFocus
                required
              />
            </Campo>
            <Campo
              etiqueta="PDF del recibo"
              ayuda={recibo?.con_pdf ? 'Si no eliges otro, se queda el que ya está.' : undefined}
              error={errores.campos.pdf}
            >
              <input
                type="file"
                accept="application/pdf"
                onChange={(e) => setPdf(e.target.files?.[0])}
              />
            </Campo>
          </div>
          {errores.general && (
            <p className="error" role="alert">
              {errores.general}
            </p>
          )}
          <div className="acciones">
            <button className="btn" disabled={ocupado}>
              {ocupado ? 'Guardando…' : 'Guardar'}
            </button>
            <button type="button" className="btn secundario" onClick={() => setAbierto(false)}>
              Cancelar
            </button>
          </div>
        </form>
      )}
    </section>
  )
}

import { useState } from 'react'
import { ApiError, api, urlApi } from '../api/client'
import { erroresDeFormulario } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import type { Derecho, PaginaDeAlumno } from '../api/types'
import { DERECHOS } from '../utils/derechos'
import { soloDia } from '../utils/fecha'
import { Campo } from './administracion/Formulario'
import AvisoPrivacidad from './AvisoPrivacidad'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }

interface Props {
  suyos: NonNullable<PaginaDeAlumno['privacidad']>
  onCambio: (datos: PaginaDeAlumno) => void
  onSalir: (motivo?: string) => Promise<void>
}

/** En la página del alumno: qué se tiene de él, y pedir que se corrija o se borre. */
export default function TusDatos({ suyos, onCambio, onSalir }: Props) {
  const [derecho, setDerecho] = useState<Derecho | ''>('')
  const [detalle, setDetalle] = useState('')
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [enviando, setEnviando] = useState(false)

  async function pedir() {
    setEnviando(true)
    setErrores(SIN_ERRORES)
    try {
      onCambio(
        await api.publico<PaginaDeAlumno>('/privacidad/mis-datos/', {
          derecho,
          detalle: detalle.trim(),
        }),
      )
      setDerecho('')
      setDetalle('')
    } catch (e) {
      if (e instanceof ApiError && e.status === 401)
        return void onSalir('Tu sesión terminó. Vuelve a entrar para continuar.')
      setErrores(erroresDeFormulario(e))
    }
    setEnviando(false)
  }

  return (
    <section>
      <h2>Tus datos</h2>
      <dl className="datos">
        <dt>Correo</dt>
        <dd>{suyos.correo || 'No lo tenemos'}</dd>
        <dt>Carrera</dt>
        <dd>{suyos.carrera}</dd>
      </dl>
      <p>
        <a className="btn secundario" href={urlApi('/privacidad/mis-datos/excel/')}>
          Descargar todo lo que hay de mí
        </a>
      </p>
      <AvisoPrivacidad />
      {suyos.peticiones.length > 0 && (
        <ul className="derivaciones">
          {suyos.peticiones.map((p) => (
            <li key={p.id}>
              <strong>{p.derecho}</strong>
              <span>{p.folio}</span>
              <span className="entero texto-libre">
                {p.resultado
                  ? `${p.resultado}: ${p.respuesta}`
                  : `Te contestamos a más tardar el ${soloDia(p.limite)}.`}
              </span>
            </li>
          ))}
        </ul>
      )}
      <details>
        <summary>Pedir algo sobre mis datos</summary>
        <form
          className="edicion"
          aria-label="Pedir algo sobre mis datos"
          onSubmit={(e) => {
            e.preventDefault()
            void pedir()
          }}
        >
          <Campo etiqueta="¿Qué quieres pedir?" error={errores.campos.derecho}>
            <select
              value={derecho}
              onChange={(e) => setDerecho(e.target.value as Derecho)}
              required
            >
              <option value="">Elige una</option>
              {DERECHOS.map(([clave, texto]) => (
                <option key={clave} value={clave}>
                  {texto}
                </option>
              ))}
            </select>
          </Campo>
          <Campo
            etiqueta="Explícalo"
            ayuda="Qué dato es y cómo debe quedar, o qué quieres que se borre."
            error={errores.campos.detalle}
          >
            <textarea
              rows={3}
              maxLength={1000}
              value={detalle}
              onChange={(e) => setDetalle(e.target.value)}
              required
            />
          </Campo>
          {errores.general && (
            <p className="error" role="alert">
              {errores.general}
            </p>
          )}
          <div className="acciones">
            <button className="btn" disabled={enviando}>
              {enviando ? 'Enviando…' : 'Enviar'}
            </button>
          </div>
        </form>
      </details>
    </section>
  )
}

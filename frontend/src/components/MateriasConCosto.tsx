import { useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, api } from '../api/client'
import { primerMensaje } from '../api/errores'
import type { EncuestaDeAlumno, PaginaDeAlumno } from '../api/types'
import { soloDia } from '../utils/fecha'
import { pesos } from '../utils/pesos'

interface Props {
  de: EncuestaDeAlumno
  onCambio: (datos: PaginaDeAlumno) => void
  onSalir: (motivo?: string) => Promise<void>
}

/** Las intrasemestrales o las intersemestrales: cuáles se abren y, mientras se pueda, cuáles llevaría. */
export default function MateriasConCosto({ de, onCambio, onSalir }: Props) {
  const [marcadas, setMarcadas] = useState(de.marcadas)
  const [enviando, setEnviando] = useState(false)
  const [error, setError] = useState('')
  const [listo, setListo] = useState(false)
  const seguras = de.materias.filter((m) => m.se_abre)
  const semestres = [...new Set(de.materias.map((m) => m.semestre))]

  function marcar(id: number, si: boolean) {
    setListo(false)
    setMarcadas(si ? [...marcadas, id] : marcadas.filter((m) => m !== id))
  }

  async function enviar(e: FormEvent) {
    e.preventDefault()
    setEnviando(true)
    setError('')
    try {
      onCambio(
        await api.publico<PaginaDeAlumno>('/portal/encuesta/', {
          encuesta: de.id,
          materias: marcadas,
        }),
      )
      setListo(true)
    } catch (err) {
      if (err instanceof ApiError && err.status === 401)
        return void onSalir('Tu sesión terminó. Vuelve a entrar para continuar.')
      setError(primerMensaje(err))
    }
    setEnviando(false)
  }

  return (
    <section>
      <h2>{de.titulo}</h2>
      <p>
        Son materias que se abren aparte.{' '}
        <strong>
          {de.precio
            ? `Tienen costo: ${pesos(de.precio)} cada una.`
            : 'Tienen costo; la Facultad te dirá cuánto.'}
        </strong>
      </p>
      {seguras.length > 0 && (
        <>
          <h3>Ya es seguro que se abren</h3>
          <ul className="derivaciones">
            {seguras.map((m) => (
              <li key={m.id}>
                <strong>{m.nombre}</strong>
                <span>{m.semestre}.º semestre</span>
              </li>
            ))}
          </ul>
          <p className="ayuda">Para llevarla, pregunta en la ventanilla de tu secretaria.</p>
        </>
      )}
      {de.abierta && !de.materias.length && (
        <p className="aviso">
          Todavía no tenemos anotadas las materias de tu carrera. Pide en la ventanilla de tu
          secretaria que revisen tu carrera y tu plan.
        </p>
      )}
      {de.abierta && de.materias.length > 0 && (
        <form onSubmit={(e) => void enviar(e)}>
          <h3>¿Cuáles llevarías?</h3>
          <p className="ayuda">
            Marca las que de verdad llevarías: con eso se decide cuáles abrir. No te inscribe ni te
            cobra. Puedes cambiarlo hasta el {soloDia(de.hasta)}.
          </p>
          {semestres.map((s) => {
            const suyas = de.materias.filter((m) => m.semestre === s)
            const cuantas = suyas.filter((m) => marcadas.includes(m.id)).length
            return (
              // Se abre solo donde ya había guardado alguna; al marcar no se mueve nada.
              <details
                key={s}
                className="mes"
                open={semestres.length === 1 || suyas.some((m) => de.marcadas.includes(m.id))}
              >
                <summary>
                  <strong>{s}.º semestre</strong>{' '}
                  <span>{cuantas ? `Elegiste ${cuantas}` : `${suyas.length} para elegir`}</span>
                </summary>
                {suyas.map((m) => (
                  <label key={m.id} className="casilla-linea materia-por-elegir">
                    <input
                      type="checkbox"
                      checked={marcadas.includes(m.id)}
                      onChange={(e) => marcar(m.id, e.target.checked)}
                    />
                    {m.nombre}
                    {m.optativa && ' (optativa)'}
                  </label>
                ))}
              </details>
            )
          })}
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          {listo && (
            <p className="aviso" role="status">
              {marcadas.length ? 'Listo, ya quedó anotado.' : 'Listo: no elegiste ninguna.'}
            </p>
          )}
          <div className="acciones">
            <button className="btn" disabled={enviando}>
              {enviando ? 'Guardando…' : 'Guardar lo que elegí'}
            </button>
          </div>
        </form>
      )}
    </section>
  )
}

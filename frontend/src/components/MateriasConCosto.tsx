import { useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, api } from '../api/client'
import { primerMensaje } from '../api/errores'
import type { EncuestaDeAlumno, LugarEnMateria, PaginaDeAlumno } from '../api/types'
import { soloDia } from '../utils/fecha'
import { pesos } from '../utils/pesos'

const LUGAR: Record<LugarEnMateria, string> = {
  '': '',
  por_pagar: 'Ya te apuntaste. Falta que la pagues.',
  en_ficha: 'Ya tienes tu ficha. Falta que la pagues.',
  en_revision: 'La Facultad está revisando tu pago.',
  pagada: 'Listo: tu lugar es seguro.',
}

interface Props {
  de: EncuestaDeAlumno
  /** Las cuotas que se le vencieron: antes las paga. */
  cuotas: string[]
  onPagar: () => void
  onCambio: (datos: PaginaDeAlumno) => void
  onSalir: (motivo?: string) => Promise<void>
}

/** Las intrasemestrales o las intersemestrales: cuáles se abren y, mientras se pueda, cuáles llevaría. */
export default function MateriasConCosto({ de, cuotas, onPagar, onCambio, onSalir }: Props) {
  const [marcadas, setMarcadas] = useState(() =>
    de.materias.filter((m) => m.marcada).map((m) => m.id),
  )
  const [enviando, setEnviando] = useState(false)
  const [error, setError] = useState('')
  const [listo, setListo] = useState(false)
  const seguras = de.materias.filter((m) => m.se_abre)
  const seApunta = de.puede_apuntarse && !cuotas.length
  const semestres = [...new Set(de.materias.map((m) => m.semestre))]

  function marcar(id: number, si: boolean) {
    setListo(false)
    setMarcadas(si ? [...marcadas, id] : marcadas.filter((m) => m !== id))
  }

  async function mandar(ruta: string, datos: object, alTerminar: () => void) {
    setEnviando(true)
    setError('')
    try {
      onCambio(await api.publico<PaginaDeAlumno>(ruta, { encuesta: de.id, ...datos }))
      alTerminar()
    } catch (err) {
      if (err instanceof ApiError && err.status === 401)
        return void onSalir('Tu sesión terminó. Vuelve a entrar para continuar.')
      setError(primerMensaje(err))
    }
    setEnviando(false)
  }

  function enviar(e: FormEvent) {
    e.preventDefault()
    void mandar('/portal/encuesta/', { materias: marcadas }, () => setListo(true))
  }

  // Lo que se apunta también queda elegido, y lo que se quita, no.
  const apuntar = (materia: number, va: boolean) =>
    void mandar('/portal/encuesta/apuntarse/', { materia, va }, () => marcar(materia, va))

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
        {de.empiezan && ` Empiezan el ${soloDia(de.empiezan)}.`}
      </p>
      {seguras.length > 0 && (
        <>
          <h3>Ya es seguro que se abren</h3>
          <ul className="derivaciones">
            {seguras.map((m) => (
              <li key={m.id}>
                <strong>{m.nombre}</strong>
                <span>{m.semestre}.º semestre</span>
                <span className="entero">
                  {m.horario.length > 0
                    ? `${m.horario.join('; ')}.`
                    : 'Todavía no tiene día ni hora: aquí te va a salir.'}
                  {m.docente && ` La da ${m.docente}.`}
                </span>
                {m.situacion && <strong className="entero">{LUGAR[m.situacion]}</strong>}
                {(m.situacion || seApunta) && (
                  <span className="entero acciones">
                    {!m.situacion && (
                      <button
                        className="btn"
                        aria-label={`Apuntarme a ${m.nombre}`}
                        disabled={enviando}
                        onClick={() => apuntar(m.id, true)}
                      >
                        Apuntarme
                      </button>
                    )}
                    {['por_pagar', 'en_ficha'].includes(m.situacion) && (
                      <button className="btn" onClick={onPagar}>
                        Ir a pagarla
                      </button>
                    )}
                    {m.situacion === 'por_pagar' && (
                      <button
                        className="btn secundario"
                        aria-label={`Ya no llevar ${m.nombre}`}
                        disabled={enviando}
                        onClick={() => apuntar(m.id, false)}
                      >
                        Ya no la llevo
                      </button>
                    )}
                  </span>
                )}
              </li>
            ))}
          </ul>
          {seguras.every((m) => m.situacion) ? null : cuotas.length > 0 ? (
            <p className="aviso alerta">
              Para apuntarte, primero paga lo que debes: {cuotas.join('; ')}.
            </p>
          ) : (
            <p className="ayuda">
              {!de.puede_apuntarse
                ? 'Para llevarla, pregunta en la ventanilla de tu secretaria.'
                : 'Al apuntarte te queda por pagar, y tu lugar es seguro cuando validemos tu pago.'}
              {de.puede_apuntarse &&
                de.apuntarse_hasta &&
                ` Puedes apuntarte hasta el ${soloDia(de.apuntarse_hasta)}.`}
            </p>
          )}
        </>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {de.abierta && !de.materias.length && (
        <p className="aviso">
          Todavía no tenemos anotadas las materias de tu carrera. Pide en la ventanilla de tu
          secretaria que revisen tu carrera y tu plan.
        </p>
      )}
      {de.abierta && de.materias.length > 0 && (
        <form onSubmit={enviar}>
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
                open={semestres.length === 1 || suyas.some((m) => m.marcada)}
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
                      disabled={m.situacion !== ''}
                      onChange={(e) => marcar(m.id, e.target.checked)}
                    />
                    {m.nombre}
                    {m.optativa && ' (optativa)'}
                  </label>
                ))}
              </details>
            )
          })}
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

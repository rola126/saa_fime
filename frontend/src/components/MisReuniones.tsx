import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import type { JuntaPorVenir } from '../api/types'
import { cuandoEs } from '../utils/fecha'
import { useAvisar } from './administracion/contextoAvisos'

interface Props {
  reuniones: JuntaPorVenir[]
  titulo?: string
  /** Dónde se contesta: ahí van el número de la junta y `contestar/`. */
  ruta?: string
  onCambio: () => void
}

/** Las reuniones de academia, o las juntas, que vienen, para decir si va; sin ninguna, nada. */
export default function MisReuniones({
  reuniones,
  onCambio,
  titulo = 'Tus próximas reuniones de academia',
  ruta = '/docentes/reuniones/',
}: Props) {
  const avisar = useAvisar()

  async function contestar(r: JuntaPorVenir, va: boolean) {
    try {
      await api.post(`${ruta}${r.id}/contestar/`, { va })
      onCambio()
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  if (reuniones.length === 0) return null
  return (
    <section>
      <h2>{titulo}</h2>
      <ul className="derivaciones">
        {reuniones.map((r) => (
          <li key={r.id}>
            <strong>{cuandoEs(r)}</strong>
            <span>{r.cancelada ? 'Se canceló' : r.lugar}</span>
            <span className="entero">{r.academia}</span>
            <span className="entero texto-libre">{r.asunto}</span>
            {!r.cancelada && !r.folio && (
              <span
                className="entero chips"
                role="group"
                aria-label={`¿Vas a la reunión de ${r.academia}?`}
              >
                {[true, false].map((va) => (
                  <button
                    key={String(va)}
                    className={r.voy === va ? 'chip activo' : 'chip'}
                    aria-pressed={r.voy === va}
                    onClick={() => void contestar(r, va)}
                  >
                    {va ? 'Sí voy' : 'No puedo'}
                  </button>
                ))}
              </span>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}

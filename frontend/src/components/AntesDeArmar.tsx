import { useState } from 'react'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import type { GrupoEscolar, Turno } from '../api/types'
import { useAvisar } from './administracion/contextoAvisos'
import { Campo, MarcoDeFormulario } from './administracion/Formulario'

interface TurnosProps {
  turnos: Turno[]
  tramos: string[]
  onCambio: () => void
}

/** De qué hora a qué hora va cada turno. */
export function Turnos({ turnos, tramos, onCambio }: TurnosProps) {
  const [editando, setEditando] = useState<Turno | 'nuevo' | null>(null)
  return (
    <details>
      <summary>
        Turnos: {turnos.map((t) => `${t.nombre}, ${t.horas}`).join('; ') || 'ninguno'}
      </summary>
      <p className="ayuda">
        Son las horas ideales: si hace falta, un grupo entra hasta dos clases antes o sale hasta dos
        después. Pueden empalmarse. Sin turnos, las clases van a cualquier hora del día.
      </p>
      <ul className="derivaciones">
        {turnos.map((t) => (
          <li key={t.id}>
            <button className="como-enlace" onClick={() => setEditando(t)}>
              {t.nombre}
            </button>
            <span>{t.horas}</span>
          </li>
        ))}
      </ul>
      <button className="btn pequeno secundario" onClick={() => setEditando('nuevo')}>
        Agregar turno
      </button>
      {editando && (
        <FormTurno
          turno={editando === 'nuevo' ? null : editando}
          tramos={tramos}
          onGuardado={() => {
            setEditando(null)
            onCambio()
          }}
          onCancelar={() => setEditando(null)}
        />
      )}
    </details>
  )
}

interface FormTurnoProps {
  turno: Turno | null
  tramos: string[]
  onGuardado: () => void
  onCancelar: () => void
}

function FormTurno({ turno, tramos, onGuardado, onCancelar }: FormTurnoProps) {
  const [nombre, setNombre] = useState(turno?.nombre ?? '')
  const [desde, setDesde] = useState(turno?.desde ?? 1)
  const [hasta, setHasta] = useState(turno?.hasta ?? 7)
  const [errores, setErrores] = useState<ErroresDeFormulario>({ general: '', campos: {} })
  const [guardando, setGuardando] = useState(false)

  async function hacer(accion: () => Promise<unknown>) {
    setGuardando(true)
    try {
      await accion()
      onGuardado()
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  const cuerpo = { nombre, desde, hasta }
  return (
    <MarcoDeFormulario
      titulo={turno ? `Editar ${turno.nombre}` : 'Agregar turno'}
      onSubmit={() =>
        void hacer(() =>
          turno
            ? api.patch(`/horarios/turnos/${turno.id}/`, cuerpo)
            : api.post('/horarios/turnos/', cuerpo),
        )
      }
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general}
    >
      <Campo etiqueta="Nombre" error={errores.campos.nombre}>
        <input
          value={nombre}
          maxLength={30}
          autoComplete="off"
          onChange={(e) => setNombre(e.target.value)}
          required
        />
      </Campo>
      <Campo etiqueta="Empieza a las" error={errores.campos.desde}>
        <select value={desde} onChange={(e) => setDesde(Number(e.target.value))}>
          {tramos.map((t, i) => (
            <option key={t} value={i + 1}>
              {t.split(' a ')[0]}
            </option>
          ))}
        </select>
      </Campo>
      <Campo etiqueta="Termina a las" error={errores.campos.hasta}>
        <select value={hasta} onChange={(e) => setHasta(Number(e.target.value))}>
          {tramos.map((t, i) => (
            <option key={t} value={i + 1}>
              {t.split(' a ')[1]}
            </option>
          ))}
        </select>
      </Campo>
      {turno && (
        <button
          type="button"
          className="btn pequeno secundario"
          disabled={guardando}
          onClick={() => void hacer(() => api.delete(`/horarios/turnos/${turno.id}/`))}
        >
          Quitar el turno
        </button>
      )}
    </MarcoDeFormulario>
  )
}

interface GruposProps {
  grupos: GrupoEscolar[]
  turnos: Turno[]
  onCambio: () => void
}

/** Cuántos alumnos se esperan en cada grupo y en qué turno va; se guarda solo. */
export function GruposPorArmar({ grupos, turnos, onCambio }: GruposProps) {
  const avisar = useAvisar()

  async function guardar(
    g: GrupoEscolar,
    cambio: Partial<Pick<GrupoEscolar, 'alumnos' | 'turno'>>,
  ) {
    try {
      await api.patch(`/horarios/grupos/${g.id}/`, cambio)
    } catch (e) {
      avisar(`${g.texto}: ${primerMensaje(e)}`, 'error')
    }
    onCambio()
  }

  const conAlumnos = grupos.filter((g) => g.alumnos).length
  return (
    <details>
      <summary>
        Grupos: {conAlumnos} de {grupos.length} dicen cuántos alumnos se esperan
      </summary>
      <p className="ayuda">
        Con los alumnos se elige un salón en que quepan. El turno puedes ponerlo tú o dejar que lo
        reparta el sistema. Se guarda solo.
      </p>
      <table className="tabla-montos">
        <thead>
          <tr>
            <th scope="col">Grupo</th>
            <th scope="col">Alumnos</th>
            <th scope="col">Turno</th>
          </tr>
        </thead>
        <tbody>
          {grupos.map((g) => (
            <tr key={g.id}>
              <th scope="row">{g.texto}</th>
              <td>
                <input
                  type="number"
                  min={1}
                  max={1000}
                  aria-label={`Alumnos de ${g.texto}`}
                  defaultValue={g.alumnos ?? ''}
                  onBlur={(e) => {
                    const alumnos = e.target.value ? Number(e.target.value) : null
                    if (alumnos !== g.alumnos) void guardar(g, { alumnos })
                  }}
                />
              </td>
              <td>
                <select
                  aria-label={`Turno de ${g.texto}`}
                  value={g.turno ?? ''}
                  onChange={(e) =>
                    void guardar(g, { turno: e.target.value ? Number(e.target.value) : null })
                  }
                >
                  <option value="">El que mejor acomode</option>
                  {turnos.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.nombre}
                    </option>
                  ))}
                </select>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  )
}

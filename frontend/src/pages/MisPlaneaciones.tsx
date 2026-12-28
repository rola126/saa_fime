import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import type { MisPlaneaciones as Datos } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { soloDia } from '../utils/fecha'
import { avanceDe } from '../utils/planeacion'

/** Las materias que da el docente que entra y cómo va la planeación de cada una. */
export default function MisPlaneaciones() {
  const avisar = useAvisar()
  const navegar = useNavigate()
  const [periodo, setPeriodo] = useState('')
  const { datos, error } = useDatos<Datos>(
    `/docentes/mio/planeaciones/${periodo && `?periodo=${periodo}`}`,
    'No se pudieron cargar tus materias.',
  )

  async function empezar(materia: number, de: string) {
    try {
      const cuerpo = { periodo: de, materia }
      const suya = await api.post<{ id: number }>('/docentes/mio/planeaciones/', cuerpo)
      void navegar(`/mis-planeaciones/${suya.id}`)
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  return (
    <>
      <h1>Mis planeaciones</h1>
      <p className="ayuda">
        La carta descriptiva y la planeación, hora por hora, de cada materia que das. Es una por
        materia, aunque la des en varios grupos, y sale en PDF como pide el syllabus de PRODEP.
      </p>
      {error && <p className="error">{error}</p>}
      {datos?.id === null && (
        <p className="vacio">
          Tu cuenta no es de un docente. La de cada docente es su número de expediente: el
          administrador las crea en Personas, Empleados.
        </p>
      )}
      {datos?.id && datos.periodos.length === 0 && (
        <p className="vacio">Tus materias salen aquí cuando te las asignen en un grupo.</p>
      )}
      {datos?.id && datos.periodos.length > 0 && (
        <>
          <div className="herramientas">
            <label>
              Semestre
              <select value={datos.periodo} onChange={(e) => setPeriodo(e.target.value)}>
                {datos.periodos.map((p) => (
                  <option key={p.clave} value={p.clave}>
                    {p.texto}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <p role="status">
            {!datos.hasta
              ? 'Todavía no se piden: puedes ir adelantando.'
              : datos.faltan === 0
                ? 'Ya terminaste todas.'
                : `Te ${datos.faltan === 1 ? 'falta 1' : `faltan ${datos.faltan}`}. ${
                    datos.atrasada ? 'Se pedían' : 'Se piden'
                  } hasta el ${soloDia(datos.hasta)}.`}
          </p>
          <ul className="derivaciones">
            {datos.materias.map((m) => (
              <li key={m.materia}>
                {m.planeacion ? (
                  <Link to={`/mis-planeaciones/${m.planeacion}`}>{m.nombre}</Link>
                ) : (
                  <strong>{m.nombre}</strong>
                )}
                <span>
                  {!m.planeacion && (
                    <button
                      className="como-enlace"
                      aria-label={`Empezar la de ${m.nombre}`}
                      onClick={() => void empezar(m.materia, datos.periodo)}
                    >
                      Empezar
                    </button>
                  )}
                </span>
                <span className="entero">{avanceDe(m)}</span>
                <span className="entero">{m.grupos.join(', ') || 'Ya no la das'}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  )
}

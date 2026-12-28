import { useState } from 'react'
import { api } from '../api/client'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import type { MiHorario as Datos } from '../api/types'
import { useDatos } from '../api/useDatos'
import HorasDelDocente from '../components/HorasDelDocente'
import Semana from '../components/Semana'
import { useAvisar } from '../components/administracion/contextoAvisos'

/** El horario del docente que entra, y lo que dice para que se lo armen. */
export default function MiHorario() {
  const avisar = useAvisar()
  const [periodo, setPeriodo] = useState('')
  const { datos, error } = useDatos<Datos>(
    `/horarios/mio/${periodo && `?periodo=${periodo}`}`,
    'No se pudo cargar tu horario.',
  )
  return (
    <>
      <h1>Mi horario</h1>
      {error && <p className="error">{error}</p>}
      {datos?.id === null && (
        <p className="vacio">
          Tu cuenta no es de un docente. La de cada docente es su número de expediente: el
          administrador las crea en Personas, Empleados.
        </p>
      )}
      {datos?.id && (
        <>
          {datos.periodo ? (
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
                <button
                  className="btn secundario"
                  onClick={() =>
                    void abrirArchivo(`/horarios/mio/hoja/?periodo=${datos.periodo}`).catch(
                      (e: unknown) => avisar(mensajeDePdf(e), 'error'),
                    )
                  }
                >
                  Mi horario en PDF
                </button>
              </div>
              <Semana horario={datos} de="docente" />
            </>
          ) : (
            <p className="ayuda">
              Tu horario sale aquí cuando se publique. Mientras tanto, di a qué horas puedes dar
              clases y cuáles prefieres.
            </p>
          )}
          <HorasDelDocente
            key={datos.id}
            docencia={datos}
            onGuardar={async (cuerpo) => {
              await api.patch('/horarios/mio/', cuerpo)
              avisar('Se guardó. Se toma en cuenta la próxima vez que se arme el horario.')
            }}
          />
        </>
      )}
    </>
  )
}

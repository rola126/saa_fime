import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import type { EmpleadoPtc, EvidenciasDeTodos } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { contiene } from '../utils/texto'

/** Lo que le falta a cada PTC, para que Vinculación se lo busque. */
export default function Evidencias() {
  const { datos, error, recargar } = useDatos<EvidenciasDeTodos>(
    '/evidencias/todos/',
    'No se pudieron cargar las evidencias.',
  )
  const [clave, setClave] = useState('perfil')
  const elegida = datos?.convocatorias.find((c) => c.clave === clave)
  const pendientes = elegida?.requisitos.filter((r) => r.sin_el.length > 0) ?? []

  return (
    <>
      <h1>Evidencias de PTC</h1>
      <p className="ayuda">
        Qué le falta a cada profesor de tiempo completo para Perfil Deseable, SNII y el estímulo
        docente, según lo que ha guardado. Sirve para buscarles proyectos, comités, tesis o cursos.
      </p>
      {error && <p className="error">{error}</p>}
      {datos && datos.ptc.length === 0 && (
        <p className="vacio">Primero di quiénes son PTC, aquí abajo.</p>
      )}
      {datos && datos.ptc.length > 0 && elegida && (
        <>
          <div className="chips" role="group" aria-label="Convocatoria">
            {datos.convocatorias.map((c) => (
              <button
                key={c.clave}
                className={c.clave === clave ? 'chip activo' : 'chip'}
                aria-pressed={c.clave === clave}
                onClick={() => setClave(c.clave)}
              >
                {c.nombre}
              </button>
            ))}
          </div>
          <h2>
            Qué les falta para {elegida.nombre} {elegida.anio}
          </h2>
          <p className="ayuda">{elegida.cuando}</p>
          {pendientes.length === 0 && <p className="vacio">A nadie le falta nada.</p>}
          {pendientes.map((r) => (
            <details key={r.que} className="mes">
              <summary>
                <strong>{r.que}</strong>
                <span>
                  {r.suma ? 'Sumaría puntos a' : 'Falta a'} {r.sin_el.length}
                </span>
              </summary>
              {r.nota && <p className="ayuda">{r.nota}</p>}
              <ul>
                {r.sin_el.map((p) => (
                  <li key={p.id}>
                    <Link to={`/evidencias/${p.id}`}>{p.nombre}</Link>
                    {p.lleva > 0 && `: lleva ${p.lleva} de ${p.cuantas}`}
                  </li>
                ))}
              </ul>
            </details>
          ))}
          <h2>Cada PTC</h2>
          <ul className="derivaciones">
            {datos.ptc.map((p) => (
              <li key={p.id}>
                <Link to={`/evidencias/${p.id}`}>{p.nombre}</Link>
                <span>
                  {p.faltan[clave] === 0
                    ? 'Completo'
                    : `Le ${p.faltan[clave] === 1 ? 'falta' : 'faltan'} ${p.faltan[clave]}`}
                </span>
                <span className="entero">
                  {p.evidencias} {p.evidencias === 1 ? 'evidencia' : 'evidencias'}
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
      <Quienes onCambio={recargar} />
    </>
  )
}

function Quienes({ onCambio }: { onCambio: () => void }) {
  const avisar = useAvisar()
  const [busqueda, setBusqueda] = useState('')
  const { datos, error, modificar } = useDatos<EmpleadoPtc[]>(
    '/evidencias/ptc/',
    'No se pudo cargar la lista de empleados.',
  )

  async function cambiar(empleado: EmpleadoPtc, va: boolean) {
    try {
      const nueva = await api.post<EmpleadoPtc[]>('/evidencias/ptc/', { empleado: empleado.id, va })
      modificar(() => nueva)
      onCambio()
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  return (
    <details className="mes">
      <summary>
        <strong>Quiénes son PTC</strong>
        <span>{datos?.filter((e) => e.ptc).length ?? 0}</span>
      </summary>
      <p className="ayuda">
        Marca a cada profesor de tiempo completo. Al quitarlo, lo que guardó se conserva.
      </p>
      {error && <p className="error">{error}</p>}
      <input
        type="search"
        placeholder="Buscar por nombre o puesto"
        aria-label="Buscar empleados"
        value={busqueda}
        onChange={(e) => setBusqueda(e.target.value)}
      />
      {datos
        ?.filter((e) => contiene(`${e.nombre} ${e.puesto}`, busqueda))
        .map((e) => (
          <label key={e.id} className="casilla-linea materia-por-elegir">
            <input
              type="checkbox"
              checked={e.ptc}
              onChange={(ev) => void cambiar(e, ev.target.checked)}
            />
            <span>
              {e.nombre}
              {e.puesto && <small> {e.puesto}</small>}
            </span>
          </label>
        ))}
    </details>
  )
}

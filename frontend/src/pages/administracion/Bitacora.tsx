import { useState } from 'react'
import type { Evento, Pagina } from '../../api/types'
import { useDatos } from '../../api/useDatos'
import Paginacion from '../../components/Paginacion'

/** Quién hizo qué y cuándo, en todos los módulos. Solo se consulta: nadie la edita. */
export default function Bitacora() {
  const [busqueda, setBusqueda] = useState('')
  const [todo, setTodo] = useState(false)
  const [pagina, setPagina] = useState(1)
  const { datos, error } = useDatos<Pagina<Evento>>(
    `/gestion/bitacora/?q=${encodeURIComponent(busqueda.trim())}&page=${pagina}${todo ? '&todo=1' : ''}`,
    'No se pudo cargar la bitácora.',
    60_000,
  )
  return (
    <>
      <h1>Bitácora</h1>
      <p className="ayuda">
        Quién entró y qué cambió, lo más reciente primero. No se puede editar ni borrar. Para saber
        quién vio los datos de alguien, busca su matrícula en «También quién vio datos».
      </p>
      <div className="herramientas">
        <input
          type="search"
          placeholder="Usuario, acción, folio o matrícula"
          aria-label="Buscar en la bitácora"
          value={busqueda}
          onChange={(e) => {
            setBusqueda(e.target.value)
            setPagina(1)
          }}
        />
        <div className="chips" role="group" aria-label="Qué se muestra">
          {[false, true].map((opcion) => (
            <button
              key={String(opcion)}
              className={todo === opcion ? 'chip activo' : 'chip'}
              aria-pressed={todo === opcion}
              onClick={() => {
                setTodo(opcion)
                setPagina(1)
              }}
            >
              {opcion ? 'También quién vio datos' : 'Solo cambios'}
            </button>
          ))}
        </div>
      </div>
      {error && <p className="error">{error}</p>}
      {datos && (
        <>
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Cuándo</th>
                <th>Usuario</th>
                <th>Qué hizo</th>
                <th>Detalle</th>
              </tr>
            </thead>
            <tbody>
              {datos.results.map((e) => (
                <tr key={e.id}>
                  <td data-label="Cuándo">{new Date(e.fecha).toLocaleString('es-MX')}</td>
                  <td data-label="Usuario">
                    {e.usuario}
                    {e.ip && <span className="sub">{e.ip}</span>}
                  </td>
                  <td data-label="Qué hizo">
                    {e.accion}
                    {e.objeto && <span className="sub">{e.objeto}</span>}
                  </td>
                  <td data-label="Detalle" className="texto-libre">
                    {e.detalle || '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {datos.results.length === 0 && <p className="vacio">Nada coincide con la búsqueda.</p>}
          <Paginacion pagina={pagina} total={datos.count} onCambio={setPagina} />
        </>
      )}
    </>
  )
}

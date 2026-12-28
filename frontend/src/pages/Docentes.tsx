import { useState } from 'react'
import { Link } from 'react-router-dom'
import type { Docente } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useSemestre } from '../api/useSemestre'
import ElegirSemestre from '../components/ElegirSemestre'
import { contiene } from '../utils/texto'

/** Qué da cada quien en el semestre y cuántas horas suma. */
export default function Docentes() {
  const semestre = useSemestre()
  const [busqueda, setBusqueda] = useState('')
  const { datos, error } = useDatos<Docente[]>(
    semestre.periodo && `/horarios/docentes/?periodo=${semestre.periodo}`,
    'No se pudieron cargar los docentes.',
  )
  const dan = (datos ?? []).filter((d) => d.clases.length > 0)
  const visibles = dan.filter((d) =>
    contiene(`${d.nombre} ${d.clases.map((c) => c.materia).join(' ')}`, busqueda),
  )
  return (
    <>
      <h1>Docentes</h1>
      <p className="ayuda">
        Qué da cada docente y cuántas horas suma a la semana. Se le ponen materias desde{' '}
        <Link to="/grupos">Grupos</Link>.
      </p>
      <div className="herramientas">
        <ElegirSemestre de={semestre} />
        <input
          type="search"
          placeholder="Buscar por docente o materia"
          aria-label="Buscar docentes"
          value={busqueda}
          onChange={(e) => setBusqueda(e.target.value)}
        />
      </div>
      {(error || semestre.error) && <p className="error">{error || semestre.error}</p>}
      <ul className="derivaciones">
        {visibles.map((d) => (
          <li key={d.id}>
            <Link to={`/horario?periodo=${semestre.periodo}&docente=${d.id}`}>{d.nombre}</Link>
            <span>{d.horas} h</span>
            {d.clases.map((c) => (
              <span key={`${c.grupo} ${c.materia}`} className="entero">
                {c.materia}, <Link to={`/grupos/${c.grupo}`}>{c.grupo_texto}</Link> ({c.horas} h)
              </span>
            ))}
          </li>
        ))}
      </ul>
      {datos && visibles.length === 0 && (
        <p className="vacio">
          {dan.length ? 'Ninguno coincide.' : 'En este semestre nadie tiene materias todavía.'}
        </p>
      )}
    </>
  )
}

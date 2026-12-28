import { useState } from 'react'
import { Link } from 'react-router-dom'
import type { Docente } from '../api/types'
import { useDatos } from '../api/useDatos'
import EnlaceSiEntra from '../components/EnlaceSiEntra'
import { useSemestre } from '../api/useSemestre'
import ElegirSemestre from '../components/ElegirSemestre'
import { contiene } from '../utils/texto'

/** Qué da cada quien en el semestre y cuántas horas suma. */
export default function Docentes() {
  const semestre = useSemestre(false, 'docentes')
  const [busqueda, setBusqueda] = useState('')
  const { datos, error } = useDatos<Docente[]>(
    semestre.periodo && `/docentes/?periodo=${semestre.periodo}`,
    'No se pudieron cargar los docentes.',
  )
  // Al buscar salen todos, para poder anotar a quien todavía no da nada.
  const dan = (datos ?? []).filter((d) => busqueda || d.clases.length + d.anotadas > 0)
  const visibles = dan.filter((d) =>
    contiene(`${d.nombre} ${d.clases.map((c) => c.materia).join(' ')}`, busqueda),
  )
  return (
    <>
      <h1>Docentes</h1>
      <p className="ayuda">
        Qué da cada docente y cuántas horas suma a la semana. Toca su nombre para anotar qué
        materias da y a qué horas puede; con eso el sistema{' '}
        <EnlaceSiEntra modulo="horarios" to="/armar">
          arma el horario
        </EnlaceSiEntra>
        . Busca por su nombre a quien no salga aquí.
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
            <Link to={`/docentes/${d.id}`}>{d.nombre}</Link>
            <span>
              {d.clases.length > 0 && (
                <EnlaceSiEntra
                  modulo="horarios"
                  to={`/horario?periodo=${semestre.periodo}&docente=${d.id}`}
                >
                  Su horario
                </EnlaceSiEntra>
              )}{' '}
              {d.horas} h
            </span>
            {d.anotadas + d.clases.length === 0 && (
              <span className="entero">Falta anotar qué materias da</span>
            )}
            {d.clases.map((c) => (
              <span key={`${c.grupo} ${c.materia}`} className="entero">
                {c.materia},{' '}
                <EnlaceSiEntra modulo="horarios" to={`/grupos/${c.grupo}`}>
                  {c.grupo_texto}
                </EnlaceSiEntra>{' '}
                ({c.horas} h)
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

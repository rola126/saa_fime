import { useState } from 'react'
import type { ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import type {
  Docente,
  GrupoDetalle,
  GrupoEscolar,
  HoraDeClase,
  HoraOcupada,
  Horario as Datos,
  Salon,
} from '../api/types'
import { useDatos } from '../api/useDatos'
import { useSemestre } from '../api/useSemestre'
import { useAuth } from '../auth/AuthContext'
import ElegirSemestre from '../components/ElegirSemestre'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { TIPOS_DE_SALON } from './tiposDeSalon'

const DIAS = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado']
const DE_QUIEN = ['grupo', 'docente', 'salon'] as const
type DeQuien = (typeof DE_QUIEN)[number]
/** Las clases del día que siempre se ven: hasta las 12:50. */
const MANANA = 7

/** El horario de un grupo, un docente o un salón; el del grupo se arma aquí. */
export default function Horario() {
  const [params, setParams] = useSearchParams()
  const { perfil } = useAuth()
  const arma = perfil?.es_admin || perfil?.permisos?.arma_horarios === true
  const semestre = useSemestre()
  const periodo = params.get('periodo') || semestre.periodo
  const de = DE_QUIEN.find((quien) => params.get(quien))
  const id = de ? (params.get(de) ?? '') : ''
  const grupos = useDatos<GrupoEscolar[]>(
    periodo && `/horarios/grupos/?periodo=${periodo}`,
    'No se pudieron cargar los grupos.',
  )
  const docentes = useDatos<Docente[]>(
    periodo && `/horarios/docentes/?periodo=${periodo}`,
    'No se pudieron cargar los docentes.',
  )
  const salones = useDatos<Salon[]>('/horarios/salones/', 'No se pudieron cargar los salones.')
  const horario = useDatos<Datos>(
    periodo && de ? `/horarios/horario/?periodo=${periodo}&${de}=${id}` : null,
    'No se pudo cargar el horario.',
  )
  const error = semestre.error || grupos.error || docentes.error || salones.error || horario.error
  // Al cambiar de grupo se conserva un momento el del anterior: no se muestra.
  const datos = horario.enCurso ? null : horario.datos

  return (
    <>
      <h1>Horario</h1>
      <p className="ayuda">
        Cada clase es de 50 minutos. Elige un grupo para ponerle días, horas y salón; el de un
        docente o un salón sale de ahí.
      </p>
      <div className="herramientas">
        <ElegirSemestre
          de={{ ...semestre, periodo, setElegido: (p) => setParams({ periodo: p }) }}
        />
        <label>
          Horario de
          <select
            value={de ? `${de}=${id}` : ''}
            onChange={(e) => setParams(`periodo=${periodo}&${e.target.value}`)}
          >
            <option value="">Todos los grupos</option>
            <optgroup label="Grupos">
              {grupos.datos?.map((g) => (
                <option key={g.id} value={`grupo=${g.id}`}>
                  {g.texto}
                </option>
              ))}
            </optgroup>
            <optgroup label="Docentes">
              {docentes.datos
                ?.filter((d) => d.clases.length > 0 || (de === 'docente' && String(d.id) === id))
                .map((d) => (
                  <option key={d.id} value={`docente=${d.id}`}>
                    {d.nombre}
                  </option>
                ))}
            </optgroup>
            <optgroup label="Salones">
              {salones.datos?.map((s) => (
                <option key={s.id} value={`salon=${s.id}`}>
                  {s.nombre}
                </option>
              ))}
            </optgroup>
          </select>
        </label>
      </div>
      {error && <p className="error">{error}</p>}
      {!de && (
        <ul className="derivaciones">
          {grupos.datos?.map((g) => (
            <li key={g.id}>
              <Link to={`/horario?periodo=${periodo}&grupo=${g.id}`}>{g.texto}</Link>
              <span className={`etiqueta ${g.puestas < g.horas ? 'pendiente' : 'pagado'}`}>
                {g.puestas} de {g.horas} h puestas
              </span>
            </li>
          ))}
        </ul>
      )}
      {!de && grupos.datos?.length === 0 && (
        <p className="vacio">
          Todavía no hay grupos en este semestre: <Link to="/grupos/nuevo">ábrelos primero</Link>.
        </p>
      )}
      {de === 'grupo' && arma
        ? datos &&
          salones.datos && (
            <Armar
              key={id}
              grupo={id}
              horario={datos}
              salones={salones.datos.filter((s) => s.activo)}
              onCambio={() => {
                horario.recargar()
                grupos.recargar()
              }}
            />
          )
        : de && datos && <Semana horario={datos} de={de} />}
    </>
  )
}

interface ArmarProps {
  grupo: string
  horario: Datos
  salones: Salon[]
  onCambio: () => void
}

/** Se elige la materia y el salón, y se tocan las horas: cada una se guarda sola. */
function Armar({ grupo, horario, salones, onCambio }: ArmarProps) {
  const avisar = useAvisar()
  const [materia, setMateria] = useState<number | null>(null)
  const [salon, setSalon] = useState<string | null>(null)
  const { datos: g, error } = useDatos<GrupoDetalle>(
    `/horarios/grupos/${grupo}/`,
    'No se encontró este grupo.',
  )
  const puestas = (id: number) => horario.horas.filter((h) => h.materia === id).length
  const clases = g?.clases ?? []
  // De entrada, la primera a la que le faltan horas y el salón que ya usa el grupo.
  const clase =
    clases.find((c) => c.materia.id === materia) ??
    clases.find((c) => puestas(c.materia.id) < c.materia.horas) ??
    clases.at(0)
  const suSalon = salones.find((s) => horario.horas.some((h) => h.salon === s.id))
  const donde = salon ?? String(suSalon?.id ?? '')
  const ocupadas = useDatos<HoraOcupada[]>(
    clase ? `/horarios/grupos/${grupo}/ocupadas/?materia=${clase.materia.id}&salon=${donde}` : null,
    'No se pudo revisar qué horas están libres.',
  )
  const faltan = clases.reduce(
    (n, c) => n + Math.max(0, c.materia.horas - puestas(c.materia.id)),
    0,
  )
  const sinSalon = horario.horas.filter((h) => !h.salon).length

  async function cambiar(dia: number, numero: number, va: boolean) {
    if (!clase) return
    setMateria(clase.materia.id) // al completarla no se pasa sola a otra
    setSalon(donde)
    try {
      const cuerpo = {
        materia: clase.materia.id,
        salon: va && donde ? Number(donde) : null,
        dia,
        numero,
        va,
      }
      await api.post(`/horarios/grupos/${grupo}/hora/`, cuerpo)
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
    onCambio()
  }

  function celda(dia: number, numero: number, aqui: HoraDeClase[]) {
    const esta = aqui.at(0)
    const cuando = `el ${DIAS[dia - 1].toLowerCase()} de ${horario.tramos[numero - 1]}`
    if (!clase || (esta && esta.materia !== clase.materia.id)) return null
    const ocupada = ocupadas.datos?.find((o) => o.dia === dia && o.numero === numero)
    if (!esta && ocupada && !ocupada.cabe) return <small>{ocupada.que}</small>
    if (!esta && puestas(clase.materia.id) >= clase.materia.horas) return null
    const pasar = esta && donde && String(esta.salon) !== donde
    const accion = !esta ? (ocupada?.que ?? 'Poner') : pasar ? 'Pasar a este salón' : 'Quitar'
    return (
      <button
        type="button"
        className={esta ? 'como-enlace' : 'libre'}
        aria-label={`${accion} ${cuando}`}
        onClick={() => void cambiar(dia, numero, !esta || Boolean(pasar))}
      >
        {!esta && !ocupada ? '+' : accion}
      </button>
    )
  }

  return (
    <>
      {(error || ocupadas.error) && <p className="error">{error || ocupadas.error}</p>}
      {clase && (
        <fieldset>
          <legend>Qué vas a poner</legend>
          <div className="reparto">
            {clases.map((c) => (
              <label key={c.materia.id} className="opcion">
                <input
                  type="radio"
                  name="materia"
                  checked={c === clase}
                  onChange={() => setMateria(c.materia.id)}
                />
                <span>
                  {c.materia.nombre}
                  <br />
                  <small>
                    {puestas(c.materia.id)} de {c.materia.horas} h,{' '}
                    {c.docente_nombre || 'sin docente'}
                  </small>
                </span>
              </label>
            ))}
          </div>
          <div className="herramientas">
            <label>
              En qué salón
              <select value={donde} onChange={(e) => setSalon(e.target.value)}>
                <option value="">Todavía sin salón</option>
                {Object.entries(TIPOS_DE_SALON).map(([tipo, nombre]) => (
                  <optgroup key={tipo} label={nombre}>
                    {salones
                      .filter((s) => s.tipo === tipo)
                      .map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.nombre}
                          {s.lugares && ` (${s.lugares} lugares)`}
                        </option>
                      ))}
                  </optgroup>
                ))}
              </select>
            </label>
          </div>
        </fieldset>
      )}
      {salones.length === 0 && (
        <p className="ayuda">
          Todavía no hay salones: <Link to="/salones">agrégalos</Link>, o pon las horas y elige el
          salón después.
        </p>
      )}
      {g && (
        <p role="status">
          {faltan === 0
            ? 'Todas sus horas están puestas.'
            : `${faltan === 1 ? 'Falta 1 hora' : `Faltan ${faltan} horas`} por poner.`}{' '}
          {sinSalon > 0 && `${sinSalon} sin salón. `}
          <Link to={`/grupos/${grupo}`}>Ver el grupo</Link>
        </p>
      )}
      <Semana horario={horario} de="grupo" celda={celda} />
    </>
  )
}

interface SemanaProps {
  horario: Datos
  de: DeQuien
  /** Al armarlo, lo que se puede hacer a esa hora. */
  celda?: (dia: number, numero: number, aqui: HoraDeClase[]) => ReactNode
}

/** La semana en una tabla; en el celular se recorre hacia los lados. */
function Semana({ horario, de, celda }: SemanaProps) {
  const [todas, setTodas] = useState(false)
  const { horas, tramos } = horario
  const dias = celda || horas.some((h) => h.dia === 6) ? DIAS : DIAS.slice(0, 5)
  const hasta = todas ? tramos.length : Math.max(MANANA, ...horas.map((h) => h.numero))
  if (!celda && horas.length === 0) return <p className="vacio">Todavía no tiene horas puestas.</p>
  return (
    <>
      <div className="semana" role="region" aria-label="Horario de la semana" tabIndex={0}>
        <table>
          <thead>
            <tr>
              <th scope="col">Hora</th>
              {dias.map((d) => (
                <th key={d} scope="col">
                  {d}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {tramos.slice(0, hasta).map((tramo, i) => (
              <tr key={tramo}>
                <th scope="row">{tramo}</th>
                {dias.map((d, j) => {
                  const aqui = horas.filter((h) => h.dia === j + 1 && h.numero === i + 1)
                  return (
                    <td key={d} className={aqui.length > 0 ? 'con-clase' : ''}>
                      {aqui.map((h) => (
                        <UnaClase key={h.grupo} de={de} h={h} />
                      ))}
                      {celda?.(j + 1, i + 1, aqui)}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {celda && hasta < tramos.length && (
        <button type="button" className="btn pequeno secundario" onClick={() => setTodas(true)}>
          Ver las de la tarde
        </button>
      )}
    </>
  )
}

/** La materia y lo que no se sabe ya por de quién es el horario. */
function UnaClase({ de, h }: { de: DeQuien; h: HoraDeClase }) {
  const datos = [
    de !== 'grupo' && h.grupo_texto,
    de !== 'docente' && (h.docente_nombre || 'Sin docente'),
    de !== 'salon' && (h.salon_nombre || 'Sin salón'),
    de === 'grupo' && h.junto.length > 0 && `Junto con ${h.junto.join(', ')}`,
  ]
  return (
    <div>
      <strong>{h.materia_nombre}</strong>
      {datos.filter(Boolean).map((d) => (
        <small key={String(d)}>{d}</small>
      ))}
    </div>
  )
}

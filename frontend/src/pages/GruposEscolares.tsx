import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import type {
  Carrera,
  Docente,
  GrupoDetalle,
  GrupoEscolar,
  Materia,
  Proyeccion,
} from '../api/types'
import { useDatos } from '../api/useDatos'
import { useSemestre } from '../api/useSemestre'
import { useAuth } from '../auth/AuthContext'
import ElegirPlan from '../components/ElegirPlan'
import ElegirSemestre from '../components/ElegirSemestre'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, Casilla, MarcoDeFormulario } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import { horasPuestas } from '../utils/semana'

/** Los grupos del semestre y quién da cada materia; `/grupos/nuevo` y `/grupos/:id`. */
export default function GruposEscolares() {
  const { id } = useParams()
  const navegar = useNavigate()
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const semestre = useSemestre()
  const arma = perfil?.es_admin || perfil?.permisos?.arma_horarios === true
  const { datos, error, recargar } = useDatos<GrupoEscolar[]>(
    semestre.periodo && `/horarios/grupos/?periodo=${semestre.periodo}`,
    'No se pudieron cargar los grupos.',
  )
  const faltan = (datos ?? []).reduce((n, g) => n + g.materias - g.con_docente, 0)
  const cerrar = () => void navegar('/grupos')
  const actualizar = () => {
    recargar()
    semestre.recargar()
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Grupos</h1>
        {arma && (
          <Link className="btn" to="/grupos/nuevo">
            Abrir grupos
          </Link>
        )}
      </div>
      <p className="ayuda">
        Cada grupo ya trae las materias de su semestre. Ábrelo y elige quién da cada una.
      </p>
      <div className="herramientas">
        <ElegirSemestre de={semestre} />
      </div>
      {(error || semestre.error) && <p className="error">{error || semestre.error}</p>}
      {datos && datos.length > 0 && (
        <p role="status">
          {faltan === 0
            ? 'Todas las materias tienen docente.'
            : faltan === 1
              ? 'Falta 1 materia por asignar.'
              : `Faltan ${faltan} materias por asignar.`}
        </p>
      )}
      <ul className="derivaciones">
        {datos?.map((g) => (
          <li key={g.id}>
            <Link to={`/grupos/${g.id}`}>{g.texto}</Link>
            <span className={`etiqueta ${g.con_docente < g.materias ? 'pendiente' : 'pagado'}`}>
              {g.con_docente} de {g.materias} con docente
            </span>
          </li>
        ))}
      </ul>
      {datos?.length === 0 && (
        <p className="vacio">Todavía no hay grupos abiertos en este semestre.</p>
      )}
      {id === 'nuevo' && arma && semestre.periodo && (
        <FormGrupos
          periodo={semestre.periodo}
          abiertos={datos ?? []}
          onGuardado={(nuevos) => {
            avisar(
              nuevos.length === 1
                ? `Se abrió ${nuevos[0].texto}.`
                : `Se abrieron ${nuevos.length} grupos.`,
            )
            actualizar()
            void navegar(nuevos.length === 1 ? `/grupos/${nuevos[0].id}` : '/grupos')
          }}
          onCancelar={cerrar}
        />
      )}
      {id && id !== 'nuevo' && (
        <Ficha
          key={id}
          id={id}
          arma={arma}
          onCambio={recargar}
          onQuitado={(texto) => {
            avisar(`Se quitó ${texto}.`)
            actualizar()
            cerrar()
          }}
          onCerrar={cerrar}
        />
      )}
    </>
  )
}

interface FormGruposProps {
  periodo: string
  abiertos: GrupoEscolar[]
  onGuardado: (grupos: Pick<GrupoEscolar, 'id' | 'texto'>[]) => void
  onCancelar: () => void
}

/** «A, B» son dos grupos. */
const separar = (texto = '') =>
  texto
    .split(',')
    .map((n) => n.trim())
    .filter(Boolean)

/** Los grupos de toda la carrera: cuáles hay en cada semestre y qué optativas llevan. */
function FormGrupos({ periodo, abiertos, onGuardado, onCancelar }: FormGruposProps) {
  const [plan, setPlan] = useState('')
  const [nombres, setNombres] = useState<Record<number, string>>({})
  const [optativas, setOptativas] = useState<number[]>([])
  const [alumnos, setAlumnos] = useState<Record<number, string>>({})
  const [errores, setErrores] = useState<ErroresDeFormulario>({ general: '', campos: {} })
  const [guardando, setGuardando] = useState(false)
  const carreras = useDatos<Carrera[]>('/carreras/', 'No se pudieron cargar las carreras.')
  const materias = useDatos<Materia[]>(
    plan ? `/horarios/materias/?plan=${plan}` : null,
    'No se pudieron cargar las materias.',
  )
  const proyeccion = useDatos<Proyeccion>(
    plan ? `/horarios/proyeccion/?plan=${plan}&periodo=${periodo}` : null,
    'No se pudo ver cuántos alumnos se esperan.',
  )
  const esperados = proyeccion.enCurso ? null : proyeccion.datos
  const yaAbiertos = (s: number) =>
    abiertos.filter((g) => String(g.plan) === plan && g.semestre === s).map((g) => g.nombre)
  /** Lo que se escribió o, si son los primeros del semestre, lo que dice el padrón. */
  const cuantos = (s: number) =>
    alumnos[s] ?? String((yaAbiertos(s).length === 0 && esperados?.semestres[s]) || '')
  // Al cambiar de plan se conservan un momento las del anterior: no se muestran.
  const suyas = materias.datos?.filter((m) => String(m.plan) === plan) ?? []
  const semestres = [...new Set(suyas.map((m) => m.semestre))]
  const porAbrir = semestres.filter((s) => separar(nombres[s]).length > 0)

  async function guardar() {
    if (porAbrir.length === 0) {
      setErrores({ general: 'Escribe qué grupos hay en algún semestre.', campos: {} })
      return
    }
    setGuardando(true)
    try {
      const cuerpo = {
        periodo,
        plan,
        semestres: porAbrir.map((s) => ({
          semestre: s,
          nombres: separar(nombres[s]),
          alumnos: cuantos(s) ? Number(cuantos(s)) : null,
          optativas: suyas
            .filter((m) => m.semestre === s && optativas.includes(m.id))
            .map((m) => m.id),
        })),
      }
      onGuardado(await api.post('/horarios/grupos/', cuerpo))
    } catch (e) {
      const nuevos = erroresDeFormulario(e)
      setErrores({ ...nuevos, general: nuevos.general || nuevos.campos.semestres })
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo="Abrir grupos"
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general || carreras.error || materias.error || proyeccion.error}
    >
      <Campo etiqueta="Carrera y plan" error={errores.campos.plan}>
        <ElegirPlan
          carreras={carreras.datos ?? []}
          valor={plan}
          onCambio={(p) => {
            setPlan(p)
            setNombres({})
            setOptativas([])
            setAlumnos({})
          }}
        />
      </Campo>
      {semestres.length > 0 && (
        <p className="ayuda">
          Escribe los grupos que hay en cada semestre, separados por comas. Cada uno se abre ya con
          sus materias.
          {esperados &&
            esperados.sin_carrera > 0 &&
            ` En el padrón hay ${esperados.sin_carrera} alumnos sin carrera anotada, que no se cuentan en los esperados.`}
        </p>
      )}
      {plan && materias.datos && suyas.length === 0 && (
        <p className="ayuda">
          Este plan todavía no tiene materias: <Link to="/materias">cárgalas primero</Link>.
        </p>
      )}
      {semestres.map((s) => {
        const deEste = suyas.filter((m) => m.semestre === s)
        const aElegir = deEste.filter((m) => m.optativa)
        const fijas = deEste.length - aElegir.length
        const ya = yaAbiertos(s)
        return (
          <div key={s} className="edicion-campos">
            <Campo
              etiqueta={`${s}.º semestre`}
              ayuda={`${fijas} ${fijas === 1 ? 'materia' : 'materias'}${
                ya.length ? `. Ya abiertos: ${ya.join(', ')}` : ''
              }`}
            >
              <input
                value={nombres[s] ?? ''}
                placeholder="Ej. A, B"
                autoComplete="off"
                onChange={(e) => setNombres({ ...nombres, [s]: e.target.value })}
              />
            </Campo>
            {porAbrir.includes(s) && (
              <Campo
                etiqueta={`Alumnos esperados en ${s}.º (opcional)`}
                ayuda="Entre los grupos que estás abriendo: se reparten parejos, para elegir su salón."
              >
                <input
                  type="number"
                  min={1}
                  max={5000}
                  value={cuantos(s)}
                  onChange={(e) => setAlumnos({ ...alumnos, [s]: e.target.value })}
                />
              </Campo>
            )}
            {porAbrir.includes(s) && aElegir.length > 0 && (
              <div className="sangria" role="group" aria-label={`Optativas de ${s}.º semestre`}>
                <strong>¿Qué optativas llevan?</strong>
                {aElegir.map((m) => (
                  <Casilla
                    key={m.id}
                    etiqueta={`${m.nombre} (${m.horas} h)`}
                    marcada={optativas.includes(m.id)}
                    onCambio={(si) =>
                      setOptativas(si ? [...optativas, m.id] : optativas.filter((o) => o !== m.id))
                    }
                  />
                ))}
              </div>
            )}
          </div>
        )
      })}
    </MarcoDeFormulario>
  )
}

/** En qué otros grupos se podría llevar ese semestre, y si se empalma con lo demás del grupo. */
const tambien = ({ tambien }: GrupoDetalle['clases'][number]) => {
  const otros = tambien.map(({ texto, docente, se_empalma }) => {
    const choca = se_empalma === null ? '' : se_empalma ? ' (se empalma)' : ' (no se empalma)'
    return texto + (docente && ` con ${docente}`) + choca
  })
  return otros.length > 0 ? `. También la lleva ${otros.join('; ')}` : ''
}

interface FichaProps {
  id: string
  arma: boolean
  onCambio: () => void
  onQuitado: (texto: string) => void
  onCerrar: () => void
}

/** Las materias del grupo; al elegir un docente se guarda solo. */
function Ficha({ id, arma, onCambio, onQuitado, onCerrar }: FichaProps) {
  const {
    datos: g,
    error,
    modificar,
  } = useDatos<GrupoDetalle>(`/horarios/grupos/${id}/`, 'No se encontró este grupo.')
  const docentes = useDatos<Docente[]>(
    g && `/horarios/docentes/?periodo=${g.periodo}`,
    'No se pudieron cargar los docentes.',
  )
  const [guardando, setGuardando] = useState(false)
  const [aviso, setAviso] = useState('')
  const horas = (docente: number | null) => docentes.datos?.find((d) => d.id === docente)?.horas

  async function hacer(accion: () => Promise<void>) {
    setGuardando(true)
    setAviso('')
    try {
      await accion()
    } catch (e) {
      setAviso(primerMensaje(e))
    } finally {
      setGuardando(false)
    }
  }

  const asignar = (materia: number, docente: string) =>
    hacer(async () => {
      const cuerpo = { materia, docente: docente ? Number(docente) : null }
      const nuevo = await api.post<GrupoDetalle>(`/horarios/grupos/${id}/asignar/`, cuerpo)
      modificar(() => nuevo)
      docentes.recargar()
      onCambio()
    })

  const llevar = (materia: number, lleva: boolean) =>
    hacer(async () => {
      const ruta = `/horarios/grupos/${id}/llevar/`
      const nuevo = await api.post<GrupoDetalle>(ruta, { materia, lleva })
      modificar(() => nuevo)
      onCambio()
    })

  const quitar = (grupo: GrupoDetalle) =>
    hacer(async () => {
      await api.delete(`/horarios/grupos/${id}/`)
      onQuitado(grupo.texto)
    })

  return (
    <Panel titulo={g?.texto ?? 'Grupo'} onCerrar={onCerrar}>
      {(error || docentes.error) && <p className="error">{error || docentes.error}</p>}
      {aviso && (
        <p className="error" role="alert">
          {aviso}
        </p>
      )}
      {g && (
        <>
          <p className="ayuda">
            {arma
              ? 'Elige quién da cada materia: se guarda solo. Entre paréntesis, las horas que ya suma en el semestre.'
              : 'Quién da cada materia y las horas que suma en el semestre.'}
          </p>
          <p>
            <Link to={`/horario?periodo=${g.periodo}&grupo=${g.id}`}>Ver su horario</Link> (
            {horasPuestas(g, g)} puestas)
          </p>
          <div className="edicion-campos">
            {g.clases.map((c) =>
              arma ? (
                <Campo
                  key={c.materia.id}
                  etiqueta={c.materia.nombre}
                  ayuda={`${c.materia.clave}, ${c.materia.horas} h a la semana${tambien(c)}`}
                >
                  <select
                    value={c.docente ?? ''}
                    disabled={guardando || !docentes.datos}
                    onChange={(e) => void asignar(c.materia.id, e.target.value)}
                  >
                    <option value="">Sin docente</option>
                    {docentes.datos?.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.nombre} ({d.horas} h)
                      </option>
                    ))}
                  </select>
                </Campo>
              ) : (
                <p key={c.materia.id}>
                  <strong>{c.materia.nombre}</strong> ({c.materia.horas} h)
                  <br />
                  {c.docente
                    ? `${c.docente_nombre}, ${horas(c.docente) ?? '…'} h en total`
                    : 'Sin docente'}
                  {tambien(c)}
                </p>
              ),
            )}
          </div>
          {arma && docentes.datos?.length === 0 && (
            <p className="ayuda">
              No hay a quién elegir: el administrador carga a los docentes en Personas, Empleados.
            </p>
          )}
          {arma && !g.tipo && <CambiarMaterias grupo={g} guardando={guardando} onLlevar={llevar} />}
          {arma && !g.tipo && g.con_docente + g.puestas === 0 && (
            <div className="acciones">
              <button
                className="btn secundario"
                disabled={guardando}
                onClick={() => void quitar(g)}
              >
                Quitar el grupo
              </button>
            </div>
          )}
        </>
      )}
    </Panel>
  )
}

interface CambiarMateriasProps {
  grupo: GrupoDetalle
  guardando: boolean
  onLlevar: (materia: number, lleva: boolean) => Promise<void>
}

/** Las de su semestre y las optativas de su plan; se quita la que nadie da todavía. */
function CambiarMaterias({ grupo, guardando, onLlevar }: CambiarMateriasProps) {
  const [abierto, setAbierto] = useState(false)
  const { datos, error } = useDatos<Materia[]>(
    abierto ? `/horarios/materias/?plan=${grupo.plan}` : null,
    'No se pudieron cargar las materias.',
  )
  const clase = (m: Materia) => grupo.clases.find((c) => c.materia.id === m.id)
  const opciones = datos?.filter((m) => m.semestre === grupo.semestre || m.optativa || clase(m))
  return (
    <details onToggle={(e) => setAbierto(e.currentTarget.open)}>
      <summary>Cambiar las materias que lleva</summary>
      <p className="ayuda">
        Se guarda solo. Para quitar una que ya tiene docente u horas, déjala sin ellos.
      </p>
      {error && <p className="error">{error}</p>}
      {opciones?.map((m) => (
        <Casilla
          key={m.id}
          etiqueta={m.nombre}
          ayuda={[
            m.optativa && 'Optativa',
            m.semestre !== grupo.semestre && `De ${m.semestre}.º semestre`,
          ]
            .filter(Boolean)
            .join('. ')}
          marcada={Boolean(clase(m))}
          deshabilitada={guardando || Boolean(clase(m)?.docente)}
          onCambio={(si) => void onLlevar(m.id, si)}
        />
      ))}
    </details>
  )
}

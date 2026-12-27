import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import type { Carrera, Docente, GrupoDetalle, GrupoEscolar } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useSemestre } from '../api/useSemestre'
import { useAuth } from '../auth/AuthContext'
import ElegirPlan from '../components/ElegirPlan'
import ElegirSemestre from '../components/ElegirSemestre'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, MarcoDeFormulario } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'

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
            Abrir un grupo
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
        <FormGrupo
          periodo={semestre.periodo}
          onGuardado={(g) => {
            avisar(`Se abrió ${g.texto}.`)
            actualizar()
            void navegar(`/grupos/${g.id}`)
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

interface FormGrupoProps {
  periodo: string
  onGuardado: (grupo: GrupoEscolar) => void
  onCancelar: () => void
}

function FormGrupo({ periodo, onGuardado, onCancelar }: FormGrupoProps) {
  const [datos, setDatos] = useState({ plan: '', semestre: '', nombre: '' })
  const [errores, setErrores] = useState<ErroresDeFormulario>({ general: '', campos: {} })
  const [guardando, setGuardando] = useState(false)
  const { datos: carreras, error } = useDatos<Carrera[]>(
    '/carreras/',
    'No se pudieron cargar las carreras.',
  )
  const poner = (cambio: Partial<typeof datos>) => setDatos({ ...datos, ...cambio })
  const plan = carreras?.flatMap((c) => c.planes).find((p) => String(p.id) === datos.plan)

  async function guardar() {
    setGuardando(true)
    try {
      onGuardado(await api.post<GrupoEscolar>('/horarios/grupos/', { ...datos, periodo }))
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo="Abrir un grupo"
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general || error}
    >
      <Campo etiqueta="Carrera y plan" error={errores.campos.plan}>
        <ElegirPlan
          carreras={carreras ?? []}
          valor={datos.plan}
          onCambio={(p) => poner({ plan: p, semestre: '' })}
        />
      </Campo>
      <Campo etiqueta="Semestre" error={errores.campos.semestre}>
        <select
          value={datos.semestre}
          onChange={(e) => poner({ semestre: e.target.value })}
          disabled={!plan}
          required
        >
          <option value="">Elige un semestre</option>
          {Array.from({ length: plan?.duracion_semestres ?? 0 }, (_, i) => (
            <option key={i} value={i + 1}>
              {i + 1}.º
            </option>
          ))}
        </select>
      </Campo>
      <Campo etiqueta="Grupo" error={errores.campos.nombre}>
        <input
          value={datos.nombre}
          maxLength={20}
          placeholder="Ej. A"
          onChange={(e) => poner({ nombre: e.target.value })}
          required
        />
      </Campo>
    </MarcoDeFormulario>
  )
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
          <div className="edicion-campos">
            {g.clases.map((c) =>
              arma ? (
                <Campo
                  key={c.materia.id}
                  etiqueta={c.materia.nombre}
                  ayuda={`${c.materia.clave}, ${c.materia.horas} h a la semana`}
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
                </p>
              ),
            )}
          </div>
          {arma && docentes.datos?.length === 0 && (
            <p className="ayuda">
              No hay a quién elegir: el administrador carga a los docentes en Personas, Empleados.
            </p>
          )}
          {arma && g.con_docente === 0 && (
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

import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { Carrera, Equivalente, Equivalentes as Datos, Materia } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import ElegirPlan from '../components/ElegirPlan'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, Casilla, MarcoDeFormulario } from '../components/administracion/Formulario'
import { contiene, sinAcentos } from '../utils/texto'

const RUTA = '/horarios/equivalentes/'
const detalle = (m: Pick<Materia, 'clave' | 'semestre' | 'horas'>) =>
  `${m.clave}, ${m.semestre}.º semestre, ${m.horas} h`
/** Su plan y, si no se escribe igual que las demás, su nombre. */
const deQuePlan = (m: Equivalente, nombre: string) =>
  sinAcentos(m.nombre) === sinAcentos(nombre) ? m.plan_texto : `${m.plan_texto}: ${m.nombre}`
const conOtrasHoras = (materias: Pick<Materia, 'horas'>[]) =>
  new Set(materias.map((m) => m.horas)).size > 1

/** La misma materia en varios planes: el sistema las propone y una persona lo confirma. */
export default function Equivalentes() {
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const arma = perfil?.es_admin || perfil?.permisos?.arma_horarios === true
  const [busqueda, setBusqueda] = useState('')
  const [juntando, setJuntando] = useState(false)
  const [aviso, setAviso] = useState('')
  const { datos, error, modificar } = useDatos<Datos>(
    RUTA,
    'No se pudieron cargar las materias equivalentes.',
  )
  const porRevisar = datos?.por_revisar ?? []
  const visibles = (datos?.juntas ?? []).filter((c) =>
    c.some((m) => contiene(`${m.nombre} ${m.clave} ${m.plan_texto}`, busqueda)),
  )

  async function separar(m: Equivalente) {
    setAviso('')
    try {
      const nuevos = await api.post<Datos>(`/horarios/materias/${m.id}/separar/`, {})
      modificar(() => nuevos)
      avisar(`Se quitó ${m.nombre} de ${m.plan_texto}.`)
    } catch (e) {
      setAviso(primerMensaje(e))
    }
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Materias equivalentes</h1>
        {arma && (
          <button className="btn" onClick={() => setJuntando(true)}>
            Juntar materias
          </button>
        )}
      </div>
      <p className="ayuda">
        La misma materia en los planes de varias carreras. Así se sabe qué grupos podrían tomarla
        juntos.
      </p>
      {(error || aviso) && (
        <p className="error" role="alert">
          {error || aviso}
        </p>
      )}
      {porRevisar.length > 0 && (
        <section>
          <h2>
            Por revisar <small>{porRevisar.length}</small>
          </h2>
          <p className="ayuda">
            {arma
              ? 'Se llaman igual en otro plan. Deja marcadas las que de verdad son la misma.'
              : 'Se llaman igual en otro plan y falta decir si son la misma.'}
          </p>
          {porRevisar.map((p) =>
            arma ? (
              <Propuesta
                key={p.materias.map((m) => m.id).join()}
                de={p}
                onRevisada={(nuevos, texto) => {
                  modificar(() => nuevos)
                  avisar(texto)
                }}
              />
            ) : (
              <p key={p.nombre}>
                <strong>{p.nombre}</strong>: {p.materias.map((m) => m.plan_texto).join('; ')}
              </p>
            ),
          )}
        </section>
      )}
      {datos && datos.juntas.length > 0 && (
        <section>
          <h2>Ya confirmadas</h2>
          <div className="herramientas">
            <input
              type="search"
              placeholder="Buscar por materia, clave o plan"
              aria-label="Buscar equivalentes"
              value={busqueda}
              onChange={(e) => setBusqueda(e.target.value)}
            />
          </div>
          <ul className="derivaciones">
            {visibles.map((c) => (
              <li key={c[0].id}>
                <strong>{c[0].nombre}</strong>
                <span>
                  {conOtrasHoras(c) && <span className="etiqueta pendiente">Horas distintas</span>}
                </span>
                {c.map((m) => (
                  <span key={m.id} className="entero">
                    {deQuePlan(m, c[0].nombre)} <small>{detalle(m)}</small>{' '}
                    {arma && (
                      <button
                        className="como-enlace"
                        aria-label={`Quitar la de ${m.plan_texto}`}
                        onClick={() => void separar(m)}
                      >
                        Quitar
                      </button>
                    )}
                  </span>
                ))}
              </li>
            ))}
          </ul>
          {visibles.length === 0 && <p className="vacio">Ninguna coincide.</p>}
        </section>
      )}
      {datos && porRevisar.length + datos.juntas.length === 0 && (
        <p className="vacio">
          Ninguna materia se llama igual en dos planes. Salen aquí al{' '}
          <Link to="/materias">cargar las de cada plan</Link>.
        </p>
      )}
      {juntando && (
        <FormJuntar
          onGuardado={(nuevos) => {
            modificar(() => nuevos)
            setJuntando(false)
            avisar('Quedaron juntas.')
          }}
          onCancelar={() => setJuntando(false)}
        />
      )}
    </>
  )
}

interface PropuestaProps {
  de: Datos['por_revisar'][number]
  onRevisada: (nuevos: Datos, aviso: string) => void
}

/** Las que se llaman igual: se marcan las que son la misma, o ninguna. */
function Propuesta({ de, onRevisada }: PropuestaProps) {
  const [marcadas, setMarcadas] = useState(de.propuestas)
  const [guardando, setGuardando] = useState(false)
  const [error, setError] = useState('')
  const elegidas = de.materias.filter((m) => marcadas.includes(m.id))

  async function revisar(son: number[], aviso: string) {
    setGuardando(true)
    setError('')
    const otras = de.materias.map((m) => m.id).filter((id) => !son.includes(id))
    try {
      onRevisada(await api.post<Datos>(RUTA, { materias: son, otras }), aviso)
    } catch (e) {
      setError(primerMensaje(e))
      setGuardando(false)
    }
  }

  return (
    <section className="edicion" aria-label={de.nombre}>
      <h3>{de.nombre}</h3>
      <div className="reparto">
        {de.materias.map((m) => (
          <Casilla
            key={m.id}
            etiqueta={deQuePlan(m, de.nombre)}
            ayuda={
              detalle(m) +
              (m.optativa ? ', optativa' : '') +
              (de.confirmadas.includes(m.id) ? '. Ya confirmada' : '')
            }
            marcada={marcadas.includes(m.id)}
            onCambio={(si) =>
              setMarcadas(si ? [...marcadas, m.id] : marcadas.filter((id) => id !== m.id))
            }
          />
        ))}
      </div>
      {conOtrasHoras(elegidas) && (
        <p>
          <span className="etiqueta pendiente">No tienen las mismas horas</span> Revisa que sí sean
          la misma.
        </p>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="acciones">
        <button
          className="btn"
          disabled={guardando || elegidas.length < 2}
          onClick={() => void revisar(marcadas, `«${de.nombre}» quedó como la misma materia.`)}
        >
          Son la misma
        </button>
        <button
          className="btn secundario"
          disabled={guardando}
          onClick={() => void revisar([], `Ya no se pregunta por «${de.nombre}».`)}
        >
          No son la misma
        </button>
      </div>
    </section>
  )
}

interface FormJuntarProps {
  onGuardado: (nuevos: Datos) => void
  onCancelar: () => void
}

/** Las que no se llaman igual. */
function FormJuntar({ onGuardado, onCancelar }: FormJuntarProps) {
  const carreras = useDatos<Carrera[]>('/carreras/', 'No se pudieron cargar las carreras.')
  const [una, setUna] = useState('')
  const [otra, setOtra] = useState('')
  const [error, setError] = useState('')
  const [guardando, setGuardando] = useState(false)

  async function guardar() {
    setGuardando(true)
    try {
      onGuardado(await api.post<Datos>(RUTA, { materias: [Number(una), Number(otra)] }))
    } catch (e) {
      const { general, campos } = erroresDeFormulario(e)
      setError(general || campos.materias)
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo="Juntar materias"
      boton="Son la misma"
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={error || carreras.error}
    >
      <p className="ayuda">
        Para las que son la misma y no se llaman igual. Si una ya está con otras, se juntan todas.
      </p>
      <ElegirMateria titulo="Una" carreras={carreras.datos ?? []} valor={una} onCambio={setUna} />
      <ElegirMateria
        titulo="La otra"
        carreras={carreras.datos ?? []}
        valor={otra}
        onCambio={setOtra}
      />
    </MarcoDeFormulario>
  )
}

interface ElegirMateriaProps {
  titulo: string
  carreras: Carrera[]
  valor: string
  onCambio: (materia: string) => void
}

function ElegirMateria({ titulo, carreras, valor, onCambio }: ElegirMateriaProps) {
  const [plan, setPlan] = useState('')
  const { datos, error } = useDatos<Materia[]>(
    plan ? `/horarios/materias/?plan=${plan}` : null,
    'No se pudieron cargar las materias.',
  )
  // Al cambiar de plan se conservan un momento las del anterior: no se muestran.
  const suyas = datos?.filter((m) => String(m.plan) === plan) ?? []
  return (
    <fieldset>
      <legend>{titulo}</legend>
      <Campo etiqueta="Carrera y plan">
        <ElegirPlan
          carreras={carreras}
          valor={plan}
          onCambio={(p) => {
            setPlan(p)
            onCambio('')
          }}
        />
      </Campo>
      <Campo etiqueta="Materia" error={error}>
        <select value={valor} disabled={!plan} onChange={(e) => onCambio(e.target.value)} required>
          <option value="">Elige una materia</option>
          {suyas.map((m) => (
            <option key={m.id} value={m.id}>
              {m.nombre} ({detalle(m)})
            </option>
          ))}
        </select>
      </Campo>
    </fieldset>
  )
}

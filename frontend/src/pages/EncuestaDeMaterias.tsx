import { useState } from 'react'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import type {
  EncuestaDeMaterias as Datos,
  Interesado,
  LugarEnMateria,
  MateriaDeEncuesta,
} from '../api/types'
import { useDatos } from '../api/useDatos'
import { useSemestre } from '../api/useSemestre'
import { useAuth } from '../auth/AuthContext'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, Casilla, MarcoDeFormulario } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import ElegirSemestre from '../components/ElegirSemestre'
import { comoCampo, soloDia } from '../utils/fecha'
import { pesos } from '../utils/pesos'
import { contiene } from '../utils/texto'

const RUTA = '/horarios/encuesta/'
const alumnos = (n: number) => `${n} ${n === 1 ? 'alumno' : 'alumnos'}`
const LUGAR: Record<LugarEnMateria, string> = {
  pagada: 'Lugar seguro',
  en_revision: 'Falta validar su pago',
  en_ficha: 'Tiene su ficha, falta que la pague',
  por_pagar: 'Se apuntó, falta que pague',
  '': 'Solo dijo que la llevaría',
}

/** Materias con costo, en el semestre o al terminar: se les avisa y dicen cuál llevarían. */
export default function EncuestaDeMaterias() {
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const arma = perfil?.es_admin || perfil?.permisos?.arma_horarios === true
  const semestre = useSemestre()
  const [tipo, setTipo] = useState('intrasemestral')
  const [busqueda, setBusqueda] = useState('')
  const [editando, setEditando] = useState(false)
  const [viendo, setViendo] = useState<MateriaDeEncuesta | null>(null)
  const cual = `periodo=${semestre.periodo}&tipo=${tipo}`
  const { datos, error, enCurso, modificar } = useDatos<Datos>(
    semestre.periodo && `${RUTA}?${cual}`,
    'No se pudo cargar la encuesta.',
  )
  const encuesta = enCurso ? null : datos?.encuesta
  const abierta = encuesta && encuesta.hasta >= comoCampo()
  const concepto = datos?.conceptos.find((c) => c.id === encuesta?.concepto)
  // Las que nadie ha elegido salen al buscarlas, para poder decir que también se abren.
  const pedidas = (encuesta && datos?.materias) || []
  const visibles = pedidas.filter((m) =>
    busqueda ? contiene(`${m.nombre} ${m.planes.join(' ')}`, busqueda) : m.alumnos > 0 || m.se_abre,
  )

  async function decir(m: MateriaDeEncuesta, se_abre: boolean) {
    const quita = `¿Ya no se abre ${m.nombre}? A quienes se apuntaron se les quita el cobro.`
    if (!se_abre && m.apuntados && !window.confirm(quita)) return
    try {
      const nuevos = await api.post<Datos>(`${RUTA}se-abre/`, {
        periodo: semestre.periodo,
        tipo,
        materia: m.id,
        se_abre,
      })
      modificar(() => nuevos)
      avisar(
        se_abre
          ? `Los alumnos ya ven que se abre ${m.nombre}.`
          : `Ya no se les dice que se abre ${m.nombre}.`,
      )
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Intra e intersemestrales</h1>
        {arma && datos && !enCurso && (
          <button className="btn" onClick={() => setEditando(true)}>
            {encuesta ? 'Cambiar la encuesta' : 'Abrir la encuesta'}
          </button>
        )}
      </div>
      <p className="ayuda">
        Materias que se abren aparte y tienen costo. En su página, cada alumno se entera y dice
        cuáles llevaría; aquí ves cuántos son y dices cuáles se abren. A esas se apunta y las paga.
      </p>
      <div className="herramientas">
        <ElegirSemestre de={semestre} />
        <label>
          Cuáles
          <select value={tipo} onChange={(e) => setTipo(e.target.value)}>
            <option value="intrasemestral">Intrasemestrales</option>
            <option value="intersemestral">Intersemestrales</option>
          </select>
        </label>
        {encuesta && (
          <input
            type="search"
            placeholder="Buscar por materia o carrera"
            aria-label="Buscar materias"
            value={busqueda}
            onChange={(e) => setBusqueda(e.target.value)}
          />
        )}
      </div>
      {(error || semestre.error) && (
        <p className="error" role="alert">
          {error || semestre.error}
        </p>
      )}
      {datos && !enCurso && !encuesta && (
        <p className="vacio">
          Todavía no se abre esta encuesta: los alumnos no ven nada de estas materias.
        </p>
      )}
      {encuesta && (
        <>
          <p className="aviso">
            {abierta
              ? `Abierta hasta el ${soloDia(encuesta.hasta)}.`
              : `Cerrada desde el ${soloDia(encuesta.hasta)}.`}{' '}
            {encuesta.contestaron
              ? `Ya eligieron: ${alumnos(encuesta.contestaron)}.`
              : 'Nadie ha elegido todavía.'}{' '}
            {concepto
              ? `Cada materia cuesta ${pesos(concepto.precio)}.`
              : 'A los alumnos se les dice que tienen costo, pero falta decir cuánto: por eso no se pueden apuntar.'}
            {concepto &&
              encuesta.apuntarse_hasta &&
              ` Se apuntan hasta el ${soloDia(encuesta.apuntarse_hasta)}.`}
          </p>
          <ul className="derivaciones">
            {visibles.map((m) => (
              <li key={m.id}>
                <strong>{m.nombre}</strong>
                <span>
                  {m.alumnos > 0 ? (
                    <button
                      className="como-enlace"
                      aria-label={`Ver quiénes llevarían ${m.nombre}`}
                      onClick={() => setViendo(m)}
                    >
                      {alumnos(m.alumnos)}
                    </button>
                  ) : (
                    'Nadie todavía'
                  )}
                </span>
                <span className="entero">{m.planes.join('; ')}</span>
                {m.apuntados > 0 && (
                  <strong className="entero">
                    Apuntados: {m.apuntados}. Con su lugar seguro: {m.pagados}.
                  </strong>
                )}
                <div className="entero">
                  {arma ? (
                    <Casilla
                      etiqueta="Ya es seguro que se abre"
                      marcada={m.se_abre}
                      onCambio={(si) => void decir(m, si)}
                    />
                  ) : (
                    m.se_abre && <span className="etiqueta pagado">Se va a abrir</span>
                  )}
                </div>
              </li>
            ))}
          </ul>
          {visibles.length === 0 && (
            <p className="vacio">
              {busqueda
                ? 'Ninguna coincide. Si ya la lleva un grupo de este semestre, no sale aquí.'
                : 'Aquí van a salir las que elijan. Para abrir una sin esperar, búscala.'}
            </p>
          )}
        </>
      )}
      {editando && datos && semestre.periodo && (
        <FormEncuesta
          datos={datos}
          cual={{ periodo: semestre.periodo, tipo }}
          onGuardada={(nuevos) => {
            modificar(() => nuevos)
            setEditando(false)
            avisar('Se guardó la encuesta.')
          }}
          onCancelar={() => setEditando(false)}
        />
      )}
      {viendo && (
        <Interesados
          de={viendo}
          ruta={`${RUTA}alumnos/?${cual}&materia=${viendo.id}`}
          onQuitar={
            arma
              ? async () => {
                  const datos = { periodo: semestre.periodo, tipo, materia: viendo.id }
                  const nuevos = await api.post<Datos>(`${RUTA}sin-pagar/`, datos)
                  modificar(() => nuevos)
                  setViendo(null)
                }
              : undefined
          }
          onCerrar={() => setViendo(null)}
        />
      )}
    </>
  )
}

interface FormProps {
  datos: Datos
  cual: { periodo: string; tipo: string }
  onGuardada: (nuevos: Datos) => void
  onCancelar: () => void
}

function FormEncuesta({ datos, cual, onGuardada, onCancelar }: FormProps) {
  const ya = datos.encuesta
  const [hasta, setHasta] = useState(ya?.hasta ?? '')
  const [apuntarse, setApuntarse] = useState(ya?.apuntarse_hasta ?? '')
  const [concepto, setConcepto] = useState(String(ya?.concepto ?? ''))
  const [guardando, setGuardando] = useState(false)
  const [errores, setErrores] = useState<ErroresDeFormulario>({ general: '', campos: {} })

  async function guardar() {
    setGuardando(true)
    try {
      onGuardada(
        await api.post<Datos>(RUTA, {
          ...cual,
          hasta,
          apuntarse_hasta: apuntarse || null,
          concepto: concepto ? Number(concepto) : null,
        }),
      )
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={ya ? 'Cambiar la encuesta' : 'Abrir la encuesta'}
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general || errores.campos.periodo || errores.campos.tipo || ''}
      boton={ya ? 'Guardar' : 'Abrirla a los alumnos'}
    >
      <Campo
        etiqueta="Último día para contestar"
        ayuda={ya ? 'Para cerrarla antes, pon un día que ya pasó.' : undefined}
        error={errores.campos.hasta}
      >
        <input
          type="date"
          value={hasta}
          min={ya ? undefined : comoCampo()}
          onChange={(e) => setHasta(e.target.value)}
          required
        />
      </Campo>
      <Campo etiqueta="Con qué se cobra cada materia" error={errores.campos.concepto}>
        <select value={concepto} onChange={(e) => setConcepto(e.target.value)}>
          <option value="">Todavía no se sabe cuánto cuesta</option>
          {datos.conceptos.map((c) => (
            <option key={c.id} value={c.id}>
              {c.nombre}, {pesos(c.precio)}
            </option>
          ))}
        </select>
      </Campo>
      <p className="ayuda">
        El alumno ve ese precio, y es lo que se le cobra al apuntarse. Si no está en la lista, se
        agrega en Pagos → Conceptos y precios, marcando «Se carga en la cuenta del alumno».
      </p>
      <Campo
        etiqueta="Último día para apuntarse"
        ayuda="A las que ya es seguro que se abren. Vacío, hasta que acabe el semestre."
        error={errores.campos.apuntarse_hasta}
      >
        <input type="date" value={apuntarse} onChange={(e) => setApuntarse(e.target.value)} />
      </Campo>
    </MarcoDeFormulario>
  )
}

interface InteresadosProps {
  de: MateriaDeEncuesta
  ruta: string
  onCerrar: () => void
  /** Quita a quienes se apuntaron y no la pagaron, si puede. */
  onQuitar?: () => Promise<void>
}

function Interesados({ de, ruta, onCerrar, onQuitar }: InteresadosProps) {
  const avisar = useAvisar()
  const { datos, error } = useDatos<Interesado[]>(ruta, 'No se pudo cargar la lista.')

  async function copiar() {
    try {
      await navigator.clipboard.writeText(
        (datos ?? []).map((a) => `${a.matricula} ${a.nombre}`).join('\n'),
      )
      avisar('Se copió la lista.')
    } catch {
      avisar('Este navegador no deja copiarla.', 'error')
    }
  }

  async function quitar() {
    const pregunta = `¿Quitar de ${de.nombre} a quienes no la han pagado? Dejan de deberla. A quien ya hizo su ficha no se le quita.`
    if (!onQuitar || !window.confirm(pregunta)) return
    try {
      await onQuitar()
      avisar('Se quitó a quienes no la pagaron.')
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  return (
    <Panel titulo={`Llevarían ${de.nombre}`} onCerrar={onCerrar}>
      {error && <p className="error">{error}</p>}
      {datos && (
        <>
          <ul className="derivaciones">
            {datos.map((a) => (
              <li key={a.matricula}>
                <strong>{a.nombre}</strong>
                <span>{a.matricula}</span>
                <span className="entero">
                  {[a.carrera, a.semestre && `${a.semestre}.º semestre`].filter(Boolean).join(', ')}
                </span>
                <span className="entero">{LUGAR[a.situacion]}</span>
              </li>
            ))}
          </ul>
          <div className="acciones">
            <button className="btn secundario" onClick={() => void copiar()}>
              Copiar la lista
            </button>
            {onQuitar && datos.some((a) => a.situacion === 'por_pagar') && (
              <button className="btn secundario" onClick={() => void quitar()}>
                Quitar a quienes no pagaron
              </button>
            )}
          </div>
          <p className="ayuda">
            Cada alumno se apunta en su página y ahí le queda por pagar: no se la cobres también en
            Adeudos.
          </p>
        </>
      )}
    </Panel>
  )
}

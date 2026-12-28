import { useState } from 'react'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import type { AvanceDePlaneacion, PlaneacionesDeDocente } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useSemestre } from '../api/useSemestre'
import { useAuth } from '../auth/AuthContext'
import ElegirSemestre from '../components/ElegirSemestre'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, MarcoDeFormulario } from '../components/administracion/Formulario'
import { soloDia } from '../utils/fecha'
import { avanceDe } from '../utils/planeacion'
import { contiene } from '../utils/texto'

interface Plazo {
  hasta: string
  semanas: number
}

interface Datos {
  plazo: Plazo | null
  docentes: PlaneacionesDeDocente[]
}

/** Hasta cuándo se piden las cartas descriptivas y planeaciones, y cómo va cada docente. */
export default function Planeaciones() {
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const arma = perfil?.es_admin || perfil?.permisos?.coordina_docentes === true
  const semestre = useSemestre(true, 'docentes')
  const [pidiendo, setPidiendo] = useState(false)
  const [busqueda, setBusqueda] = useState('')
  const [soloFaltan, setSoloFaltan] = useState(false)
  const ruta = `/docentes/planeaciones/?periodo=${semestre.periodo}`
  const { datos, error, recargar } = useDatos<Datos>(
    semestre.periodo && ruta,
    'No se pudieron cargar las planeaciones.',
  )
  const plazo = datos?.plazo
  const docentes = datos?.docentes ?? []
  const deben = docentes.flatMap((d) => d.materias.filter((m) => m.grupos.length > 0))
  const visibles = docentes.filter(
    (d) =>
      (!soloFaltan || d.faltan > 0) &&
      contiene(`${d.nombre} ${d.materias.map((m) => m.nombre).join(' ')}`, busqueda),
  )

  async function dejarDePedir() {
    if (!window.confirm('¿Ya no se van a pedir? Lo que cada docente escribió se conserva.')) return
    try {
      await api.delete(ruta)
      avisar('Ya no se piden en este semestre.')
      recargar()
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Planeaciones</h1>
        {arma && datos && (
          <button className="btn" onClick={() => setPidiendo(true)}>
            {plazo ? 'Cambiar el plazo' : 'Pedir las planeaciones'}
          </button>
        )}
      </div>
      <p className="ayuda">
        La carta descriptiva y la planeación de clase, hora por hora, que cada docente escribe de
        las materias que da, con lo que pide el syllabus de PRODEP.
      </p>
      <div className="herramientas">
        <ElegirSemestre de={semestre} />
      </div>
      {(error || semestre.error) && <p className="error">{error || semestre.error}</p>}
      {datos && (
        <>
          <p role="status">
            {plazo
              ? `Se piden hasta el ${soloDia(plazo.hasta)}, de ${plazo.semanas} semanas de clase. `
              : 'En este semestre todavía no se piden. '}
            {`Terminadas: ${deben.filter((m) => m.completa).length} de ${deben.length}.`}{' '}
            {plazo && arma && (
              <button className="como-enlace" onClick={() => void dejarDePedir()}>
                Ya no pedirlas
              </button>
            )}
          </p>
          <div className="herramientas">
            <input
              type="search"
              placeholder="Buscar por docente o materia"
              aria-label="Buscar docentes"
              value={busqueda}
              onChange={(e) => setBusqueda(e.target.value)}
            />
            <div className="chips" role="group" aria-label="Filtrar docentes">
              {[false, true].map((faltan) => (
                <button
                  key={String(faltan)}
                  className={soloFaltan === faltan ? 'chip activo' : 'chip'}
                  aria-pressed={soloFaltan === faltan}
                  onClick={() => setSoloFaltan(faltan)}
                >
                  {faltan ? 'Les falta algo' : 'Todos'}
                </button>
              ))}
            </div>
          </div>
          {visibles.map((d) => (
            <details key={d.id} className="mes">
              <summary>
                <strong>{d.nombre}</strong>
                <span>
                  {d.faltan === 0
                    ? plazo
                      ? 'No le falta nada'
                      : `${d.materias.length} ${d.materias.length === 1 ? 'materia' : 'materias'}`
                    : `Le ${d.faltan === 1 ? 'falta 1' : `faltan ${d.faltan}`}${
                        d.atrasada ? ', con atraso' : ''
                      }`}
                </span>
              </summary>
              <ul className="derivaciones">
                {d.materias.map((m) => (
                  <Materia key={m.materia} m={m} />
                ))}
              </ul>
            </details>
          ))}
          {visibles.length === 0 && (
            <p className="vacio">
              {docentes.length
                ? 'Ninguno coincide.'
                : 'En este semestre nadie da materias todavía.'}
            </p>
          )}
        </>
      )}
      {pidiendo && semestre.periodo && (
        <FormPlazo
          plazo={plazo ?? null}
          periodo={semestre.periodo}
          onGuardado={() => {
            setPidiendo(false)
            avisar('Se guardó el plazo.')
            recargar()
          }}
          onCancelar={() => setPidiendo(false)}
        />
      )}
    </>
  )
}

function Materia({ m }: { m: AvanceDePlaneacion }) {
  const avisar = useAvisar()
  return (
    <li>
      <strong>{m.nombre}</strong>
      <span>
        {m.planeacion && (
          <button
            className="como-enlace"
            aria-label={`Ver la planeación de ${m.nombre}`}
            onClick={() =>
              abrirArchivo(`/docentes/planeaciones/${m.planeacion}/pdf/`).catch((e) =>
                avisar(mensajeDePdf(e), 'error'),
              )
            }
          >
            Ver PDF
          </button>
        )}
      </span>
      <span className="entero">{avanceDe(m)}</span>
      <span className="entero">{m.grupos.join(', ') || 'Ya no la da'}</span>
    </li>
  )
}

interface FormProps {
  plazo: Plazo | null
  periodo: string
  onGuardado: () => void
  onCancelar: () => void
}

function FormPlazo({ plazo, periodo, onGuardado, onCancelar }: FormProps) {
  const [hasta, setHasta] = useState(plazo?.hasta ?? '')
  const [semanas, setSemanas] = useState(String(plazo?.semanas ?? 16))
  const [errores, setErrores] = useState<ErroresDeFormulario>({ general: '', campos: {} })
  const [guardando, setGuardando] = useState(false)

  async function guardar() {
    setGuardando(true)
    try {
      await api.post('/docentes/planeaciones/', { periodo, hasta, semanas })
      onGuardado()
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={plazo ? 'Cambiar el plazo' : 'Pedir las planeaciones'}
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general}
    >
      <Campo
        etiqueta="Último día para terminarlas"
        ayuda="A cada docente le sale en su Inicio. Después de ese día sale con atraso, pero todavía puede escribir."
        error={errores.campos.hasta}
      >
        <input type="date" value={hasta} onChange={(e) => setHasta(e.target.value)} required />
      </Campo>
      <Campo
        etiqueta="Semanas de clase"
        ayuda="Por las horas a la semana de cada materia, dan las horas que se planean: 16 semanas de 4 horas son 64."
        error={errores.campos.semanas}
      >
        <input
          type="number"
          min={1}
          max={30}
          value={semanas}
          onChange={(e) => setSemanas(e.target.value)}
          required
        />
      </Campo>
    </MarcoDeFormulario>
  )
}

import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import type { Pagina, SolicitudEnLinea } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import Paginacion from '../components/Paginacion'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import { usa } from '../modulos'
import { direccionAlumnos } from '../utils/direccion'
import { haceCuanto } from '../utils/fecha'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }
const FILTROS = [
  ['por_atender', 'Por atender'],
  ['atendidas', 'Atendidas'],
] as const
const SITUACION: Record<SolicitudEnLinea['situacion'], string> = {
  pedida: 'Por atender',
  por_pagar: 'Hecha, falta el pago',
  lista: 'Lista para descargar',
  rechazada: 'Rechazada',
}

/** Lo que piden los alumnos en su página; `/solicitudes/codigo` y `/solicitudes/:id`, su panel. */
export default function Solicitudes() {
  const { id } = useParams()
  const navegar = useNavigate()
  const [estado, setEstado] = useState<string>('por_atender')
  const [busqueda, setBusqueda] = useState('')
  const [pagina, setPagina] = useState(1)
  const { datos, error, recargar } = useDatos<Pagina<SolicitudEnLinea>>(
    `/solicitudes/?estado=${estado}&q=${encodeURIComponent(busqueda.trim())}&page=${pagina}`,
    'No se pudieron cargar las solicitudes.',
    60_000,
  )
  const cerrar = () => void navegar('/solicitudes')
  const suPagina = `${direccionAlumnos(useAuth().perfil)}/alumnos`

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Solicitudes en línea</h1>
        <Link className="btn" to="/solicitudes/codigo">
          Dar su código a un alumno
        </Link>
      </div>
      <p className="ayuda">
        Lo que piden los alumnos en su página: {suPagina}. Lo más antiguo sale primero.
      </p>
      <div className="herramientas">
        <input
          type="search"
          placeholder="Nombre o matrícula"
          aria-label="Buscar solicitudes"
          value={busqueda}
          onChange={(e) => {
            setBusqueda(e.target.value)
            setPagina(1)
          }}
        />
        <div className="chips" role="group" aria-label="Filtrar por estado">
          {FILTROS.map(([clave, texto]) => (
            <button
              key={clave}
              className={estado === clave ? 'chip activo' : 'chip'}
              aria-pressed={estado === clave}
              onClick={() => {
                setEstado(clave)
                setPagina(1)
              }}
            >
              {texto}
            </button>
          ))}
        </div>
      </div>
      {error && <p className="error">{error}</p>}
      {datos && (
        <>
          <ul className="derivaciones">
            {datos.results.map((s) => (
              <li key={s.id}>
                <Link to={`/solicitudes/${s.id}`}>{s.alumno.nombre}</Link>
                <span>{haceCuanto(s.creada)}</span>
                <span className="entero">
                  {s.tipo}
                  {estado === 'atendidas' && `. ${SITUACION[s.situacion]}`}
                </span>
              </li>
            ))}
          </ul>
          {datos.results.length === 0 && (
            <p className="vacio">
              {busqueda.trim()
                ? 'Ninguna solicitud coincide con la búsqueda.'
                : estado === 'por_atender'
                  ? 'No hay nada por atender.'
                  : 'Todavía no se ha atendido ninguna.'}
            </p>
          )}
          <Paginacion pagina={pagina} total={datos.count} onCambio={setPagina} />
        </>
      )}
      {id === 'codigo' && <DarCodigo onCerrar={cerrar} />}
      {id && id !== 'codigo' && (
        <Solicitud
          key={id}
          id={id}
          onCerrar={cerrar}
          onRechazada={() => {
            recargar()
            cerrar()
          }}
        />
      )}
    </>
  )
}

interface SolicitudProps {
  id: string
  onCerrar: () => void
  onRechazada: () => void
}

function Solicitud({ id, onCerrar, onRechazada }: SolicitudProps) {
  const { perfil } = useAuth()
  const { datos: s, error } = useDatos<SolicitudEnLinea>(
    `/solicitudes/${id}/`,
    'No se encontró esta solicitud o no puedes hacer ese documento.',
  )
  return (
    <Panel titulo={s?.alumno.nombre ?? 'Solicitud'} onCerrar={onCerrar}>
      {error && <p className="error">{error}</p>}
      {s && (
        <>
          <dl className="datos">
            <dt>Pide</dt>
            <dd>{s.tipo}</dd>
            <dt>Matrícula</dt>
            <dd>{s.alumno.matricula}</dd>
            <dt>La pidió</dt>
            <dd>{haceCuanto(s.creada)}</dd>
            {s.detalles.map((d) => (
              <div key={d.etiqueta} style={{ display: 'contents' }}>
                <dt>{d.etiqueta}</dt>
                <dd>{d.valor}</dd>
              </div>
            ))}
            <dt>En qué va</dt>
            <dd>
              {SITUACION[s.situacion]}
              {s.situacion !== 'pedida' && `, la atendió ${s.atendida_por}`}
            </dd>
          </dl>
          {s.rechazo && <p className="texto-libre">{s.rechazo}</p>}
          {s.situacion !== 'pedida' && s.documento && usa(perfil, 'tramites') && (
            <Link className="btn secundario" to={`/documento/${s.documento}`}>
              Abrir el documento
            </Link>
          )}
          {s.situacion === 'pedida' && (
            <>
              {usa(perfil, 'tramites') ? (
                <p>
                  <Link className="btn" to={`/emitir?solicitud=${s.id}`}>
                    Hacer el documento
                  </Link>
                </p>
              ) : (
                <p className="aviso alerta">Para hacer el documento necesitas entrar a Trámites.</p>
              )}
              <Rechazar solicitud={s} onRechazada={onRechazada} />
            </>
          )}
        </>
      )}
    </Panel>
  )
}

function Rechazar({
  solicitud,
  onRechazada,
}: {
  solicitud: SolicitudEnLinea
  onRechazada: () => void
}) {
  const avisar = useAvisar()
  const [motivo, setMotivo] = useState('')
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)

  async function enviar() {
    setEnviando(true)
    try {
      await api.post(`/solicitudes/${solicitud.id}/rechazar/`, { motivo })
      avisar(`Se le avisa a ${solicitud.alumno.nombre} en su página.`)
      onRechazada()
    } catch (e) {
      setError(primerMensaje(e))
      setEnviando(false)
    }
  }

  return (
    <form
      className="edicion"
      aria-label="Rechazar la solicitud"
      onSubmit={(e) => {
        e.preventDefault()
        void enviar()
      }}
    >
      <Campo etiqueta="Si no se puede hacer, ¿por qué?" ayuda="Lo lee el alumno." error={error}>
        <textarea
          rows={3}
          maxLength={300}
          value={motivo}
          onChange={(e) => setMotivo(e.target.value)}
          required
        />
      </Campo>
      <div className="acciones">
        <button className="btn secundario" disabled={enviando}>
          Rechazarla
        </button>
      </div>
    </form>
  )
}

/** En ventanilla: con él crea su contraseña, la primera vez o si la olvidó. */
function DarCodigo({ onCerrar }: { onCerrar: () => void }) {
  const suPagina = `${direccionAlumnos(useAuth().perfil)}/alumnos`
  const [matricula, setMatricula] = useState('')
  const [dado, setDado] = useState<{ nombre: string; clave: string } | null>(null)
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [enviando, setEnviando] = useState(false)

  async function pedir() {
    setEnviando(true)
    setErrores(SIN_ERRORES)
    setDado(null)
    try {
      setDado(await api.post('/solicitudes/codigos/', { matricula: matricula.trim() }))
    } catch (e) {
      setErrores(erroresDeFormulario(e))
    }
    setEnviando(false)
  }

  return (
    <Panel titulo="Dar su código a un alumno" onCerrar={onCerrar}>
      <p>
        Con él crea su contraseña, la primera vez o si la olvidó. Revisa antes su credencial: quien
        tenga el código entra a su cuenta.
      </p>
      <form
        className="edicion"
        aria-label="Dar su código a un alumno"
        onSubmit={(e) => {
          e.preventDefault()
          void pedir()
        }}
      >
        <Campo etiqueta="Matrícula" error={errores.campos.matricula || errores.general}>
          <input
            value={matricula}
            inputMode="numeric"
            autoComplete="off"
            onChange={(e) => {
              setMatricula(e.target.value)
              setDado(null)
            }}
            required
          />
        </Campo>
        <div className="acciones">
          <button className="btn" disabled={enviando}>
            Ver su código
          </button>
        </div>
      </form>
      {dado && (
        <div role="status">
          <p>El código de {dado.nombre} es:</p>
          <p className="codigo-entrada">{dado.clave.replace(/^(.{4})/, '$1 ')}</p>
          <p className="ayuda">
            Dura 30 minutos y sirve una vez. En {suPagina} elige «Es mi primera vez, o la olvidé».
            Si pides otro, este ya no sirve.
          </p>
        </div>
      )}
    </Panel>
  )
}

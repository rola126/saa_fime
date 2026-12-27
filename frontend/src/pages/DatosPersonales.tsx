import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { guardarArchivo } from '../api/reportes'
import type { AvisoDePrivacidad, Pagina, PeticionDeDatos } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import Paginacion from '../components/Paginacion'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import { TextoDelAviso } from '../components/AvisoPrivacidad'
import { AVISO_PROPUESTO, DERECHOS } from '../utils/derechos'
import { comoCampo, haceCuanto, soloDia } from '../utils/fecha'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }
const FILTROS = [
  ['por_contestar', 'Por contestar'],
  ['atendidas', 'Contestadas'],
] as const
const RESULTADOS = [
  ['hecha', 'Se hizo'],
  ['no_procede', 'No procede'],
  ['turnada', 'Se mandó a la Unidad de Transparencia'],
] as const

/** Lo que piden sobre sus datos; `…/aviso`, `…/nueva` y `…/:id` abren su panel. */
export default function DatosPersonales() {
  const { id } = useParams()
  const navegar = useNavigate()
  const [estado, setEstado] = useState<string>('por_contestar')
  const [busqueda, setBusqueda] = useState('')
  const [pagina, setPagina] = useState(1)
  const { datos, error, recargar } = useDatos<Pagina<PeticionDeDatos>>(
    `/privacidad/peticiones/?estado=${estado}&q=${encodeURIComponent(busqueda.trim())}&page=${pagina}`,
    'No se pudieron cargar las peticiones.',
  )
  const cerrar = () => void navegar('/datos-personales')
  const listo = () => {
    recargar()
    cerrar()
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Datos personales</h1>
        <div className="acciones">
          <Link className="btn secundario" to="/datos-personales/aviso">
            Aviso de privacidad
          </Link>
          <Link className="btn" to="/datos-personales/nueva">
            Anotar una petición
          </Link>
        </div>
      </div>
      <p className="ayuda">
        Lo que piden las personas sobre sus datos: verlos, corregirlos, borrarlos u oponerse a un
        uso. Lo que se vence antes sale primero.
      </p>
      <div className="herramientas">
        <input
          type="search"
          placeholder="Nombre o matrícula"
          aria-label="Buscar peticiones"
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
            {datos.results.map((p) => (
              <li key={p.id}>
                <Link to={`/datos-personales/${p.id}`}>{p.nombre}</Link>
                <span>{p.folio}</span>
                <span className="entero">
                  {p.derecho}. {p.resultado || <Limite dia={p.limite} />}
                </span>
              </li>
            ))}
          </ul>
          {datos.results.length === 0 && (
            <p className="vacio">
              {busqueda.trim()
                ? 'Ninguna petición coincide con la búsqueda.'
                : estado === 'atendidas'
                  ? 'Todavía no se ha contestado ninguna.'
                  : 'No hay nada por contestar.'}
            </p>
          )}
          <Paginacion pagina={pagina} total={datos.count} onCambio={setPagina} />
        </>
      )}
      {id === 'aviso' && <Aviso onCerrar={cerrar} />}
      {id === 'nueva' && <Anotar onCerrar={cerrar} onLista={listo} />}
      {id && id !== 'aviso' && id !== 'nueva' && (
        <Peticion key={id} id={id} onCerrar={cerrar} onContestada={listo} />
      )}
    </>
  )
}

function Limite({ dia }: { dia: string }) {
  if (dia < comoCampo()) return <strong className="error">Se venció el {soloDia(dia)}.</strong>
  return <>Hay que contestar a más tardar el {soloDia(dia)}.</>
}

interface PeticionProps {
  id: string
  onCerrar: () => void
  onContestada: () => void
}

function Peticion({ id, onCerrar, onContestada }: PeticionProps) {
  const avisar = useAvisar()
  const { datos: p, error } = useDatos<PeticionDeDatos>(
    `/privacidad/peticiones/${id}/`,
    'No se encontró esta petición.',
  )
  const [resultado, setResultado] = useState('')
  const [respuesta, setRespuesta] = useState('')
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [enviando, setEnviando] = useState(false)

  async function hacer(accion: () => Promise<void>) {
    setEnviando(true)
    setErrores(SIN_ERRORES)
    try {
      await accion()
    } catch (e) {
      setErrores(erroresDeFormulario(e))
    }
    setEnviando(false)
  }

  const contestar = () =>
    hacer(async () => {
      await api.post(`/privacidad/peticiones/${id}/atender/`, { resultado, respuesta })
      avisar(
        p?.matricula
          ? `${p.nombre} ya lo puede leer en su página.`
          : `Contestada. Avísale a ${p?.nombre}: no tiene cuenta.`,
      )
      onContestada()
    })

  return (
    <Panel titulo={p?.nombre ?? 'Petición'} onCerrar={onCerrar}>
      {error && <p className="error">{error}</p>}
      {p && (
        <>
          <dl className="datos">
            <dt>Pide</dt>
            <dd>{p.derecho}</dd>
            <dt>Folio</dt>
            <dd>{p.folio}</dd>
            {p.matricula && (
              <>
                <dt>Matrícula</dt>
                <dd>{p.matricula}</dd>
              </>
            )}
            {p.contacto && (
              <>
                <dt>Contacto</dt>
                <dd>{p.contacto}</dd>
              </>
            )}
            <dt>La pidió</dt>
            <dd>
              {haceCuanto(p.creada)}
              {p.registrada_por ? `, la anotó ${p.registrada_por}` : ', en su página'}
            </dd>
            <dt>{p.resultado ? 'Se contestó' : 'Límite'}</dt>
            <dd>
              {p.resultado && p.atendida ? (
                `${haceCuanto(p.atendida)}, ${p.atendida_por}`
              ) : (
                <Limite dia={p.limite} />
              )}
            </dd>
          </dl>
          <p className="texto-libre">{p.detalle}</p>
          {p.matricula && (
            <p>
              <button
                className="btn secundario"
                disabled={enviando}
                onClick={() =>
                  void hacer(async () =>
                    guardarArchivo(
                      await api.blob(`/privacidad/peticiones/${id}/excel/`),
                      `datos_${p.matricula}.xlsx`,
                    ),
                  )
                }
              >
                Descargar todo lo que hay de esta persona
              </button>
            </p>
          )}
          {p.resultado ? (
            <p className="texto-libre">
              <strong>{p.resultado}.</strong> {p.respuesta}
            </p>
          ) : (
            <form
              className="edicion"
              aria-label="Contestar la petición"
              onSubmit={(e) => {
                e.preventDefault()
                void contestar()
              }}
            >
              <p className="ayuda">
                Primero corrige o entrega lo que pide, y luego contéstale. Lo de sus pagos y sus
                documentos ya hechos no se borra sin consultar a la Unidad de Transparencia.
              </p>
              <Campo etiqueta="¿Cómo quedó?" error={errores.campos.resultado}>
                <select value={resultado} onChange={(e) => setResultado(e.target.value)} required>
                  <option value="">Elige una</option>
                  {RESULTADOS.map(([clave, texto]) => (
                    <option key={clave} value={clave}>
                      {texto}
                    </option>
                  ))}
                </select>
              </Campo>
              <Campo
                etiqueta="Qué se le contesta"
                ayuda="Lo lee quien la pidió. Si no procede, explica por qué."
                error={errores.campos.respuesta}
              >
                <textarea
                  rows={4}
                  maxLength={1000}
                  value={respuesta}
                  onChange={(e) => setRespuesta(e.target.value)}
                  required
                />
              </Campo>
              <div className="acciones">
                <button className="btn" disabled={enviando}>
                  Contestar
                </button>
              </div>
            </form>
          )}
          {errores.general && (
            <p className="error" role="alert">
              {errores.general}
            </p>
          )}
        </>
      )}
    </Panel>
  )
}

/** La de quien viene en persona, o la que llega por escrito. */
function Anotar({ onCerrar, onLista }: { onCerrar: () => void; onLista: () => void }) {
  const avisar = useAvisar()
  const [datos, setDatos] = useState({
    matricula: '',
    nombre: '',
    contacto: '',
    derecho: '',
    detalle: '',
  })
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [enviando, setEnviando] = useState(false)
  const poner = (campo: keyof typeof datos) => (e: { target: { value: string } }) =>
    setDatos({ ...datos, [campo]: e.target.value })

  async function guardar() {
    setEnviando(true)
    setErrores(SIN_ERRORES)
    const { matricula, nombre, ...otros } = datos
    try {
      const nueva = await api.post<PeticionDeDatos>('/privacidad/peticiones/', {
        ...otros,
        ...(matricula.trim() ? { matricula: matricula.trim() } : nombre.trim() && { nombre }),
      })
      avisar(
        `Quedó con el folio ${nueva.folio}. Contesta a más tardar el ${soloDia(nueva.limite)}.`,
      )
      onLista()
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setEnviando(false)
    }
  }

  return (
    <Panel titulo="Anotar una petición" onCerrar={onCerrar}>
      <p>Para quien la pide en persona o por escrito. Revisa antes su identificación.</p>
      <form
        className="edicion"
        aria-label="Anotar una petición"
        onSubmit={(e) => {
          e.preventDefault()
          void guardar()
        }}
      >
        <Campo etiqueta="Matrícula, si tiene" error={errores.campos.matricula}>
          <input value={datos.matricula} autoComplete="off" onChange={poner('matricula')} />
        </Campo>
        {!datos.matricula.trim() && (
          <Campo etiqueta="Nombre completo" error={errores.campos.nombre}>
            <input
              value={datos.nombre}
              maxLength={200}
              autoComplete="off"
              onChange={poner('nombre')}
              required
            />
          </Campo>
        )}
        <Campo etiqueta="Su teléfono o su correo" error={errores.campos.contacto}>
          <input
            value={datos.contacto}
            maxLength={120}
            autoComplete="off"
            onChange={poner('contacto')}
            required
          />
        </Campo>
        <Campo etiqueta="Qué pide" error={errores.campos.derecho}>
          <select value={datos.derecho} onChange={poner('derecho')} required>
            <option value="">Elige una</option>
            {DERECHOS.map(([clave, texto]) => (
              <option key={clave} value={clave}>
                {texto}
              </option>
            ))}
          </select>
        </Campo>
        <Campo etiqueta="Con sus palabras" error={errores.campos.detalle}>
          <textarea
            rows={4}
            maxLength={1000}
            value={datos.detalle}
            onChange={poner('detalle')}
            required
          />
        </Campo>
        {errores.general && (
          <p className="error" role="alert">
            {errores.general}
          </p>
        )}
        <div className="acciones">
          <button className="btn" disabled={enviando}>
            Anotarla
          </button>
        </div>
      </form>
    </Panel>
  )
}

interface AvisoVigente {
  aviso: AvisoDePrivacidad | null
  /** Alumnos y fichas que dijeron que lo leyeron. */
  enterados: number
}

function Aviso({ onCerrar }: { onCerrar: () => void }) {
  const { perfil } = useAuth()
  const { datos, error, recargar } = useDatos<AvisoVigente>(
    '/privacidad/avisos/',
    'No se pudo cargar el aviso.',
  )
  return (
    <Panel titulo="Aviso de privacidad" onCerrar={onCerrar}>
      {error && <p className="error">{error}</p>}
      {datos && (
        <>
          {datos.aviso ? (
            <>
              <p className="ayuda">
                Publicado el {soloDia(datos.aviso.publicado)}.{' '}
                {datos.enterados === 0
                  ? 'Nadie lo ha leído todavía.'
                  : `Lo han leído: ${datos.enterados.toLocaleString('es-MX')}.`}
              </p>
              <TextoDelAviso aviso={datos.aviso} />
            </>
          ) : (
            <p className="aviso alerta">
              Todavía no hay uno publicado.
              {!perfil?.es_admin && ' Lo publica el administrador.'}
            </p>
          )}
          {perfil?.es_admin &&
            (datos.aviso ? (
              <details key={datos.aviso.publicado}>
                <summary>Publicar otro</summary>
                <Publicar vigente={datos.aviso} onPublicado={recargar} />
              </details>
            ) : (
              <Publicar vigente={null} onPublicado={recargar} />
            ))}
        </>
      )}
    </Panel>
  )
}

interface PublicarProps {
  vigente: AvisoDePrivacidad | null
  onPublicado: () => void
}

function Publicar({ vigente, onPublicado }: PublicarProps) {
  const avisar = useAvisar()
  const [texto, setTexto] = useState(vigente?.texto ?? AVISO_PROPUESTO)
  const [enlace, setEnlace] = useState(vigente?.enlace ?? '')
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [enviando, setEnviando] = useState(false)

  async function publicar() {
    setEnviando(true)
    setErrores(SIN_ERRORES)
    try {
      await api.post('/privacidad/avisos/', { texto, enlace: enlace.trim() })
      avisar('Publicado. Los alumnos lo leen al entrar a su página.')
      onPublicado()
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setEnviando(false)
    }
  }

  return (
    <form
      className="edicion"
      aria-label="Publicar el aviso"
      onSubmit={(e) => {
        e.preventDefault()
        void publicar()
      }}
    >
      <p className="ayuda">
        {vigente
          ? 'Todos lo tienen que leer otra vez. El de antes se conserva, con quién lo leyó.'
          : 'Este texto es una propuesta. Antes de publicarlo, que lo revise la Unidad de Transparencia de la Universidad.'}
      </p>
      <Campo etiqueta="Texto" error={errores.campos.texto}>
        <textarea
          rows={14}
          maxLength={6000}
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
          required
        />
      </Campo>
      <Campo
        etiqueta="Enlace al aviso de la Universidad"
        ayuda="Si lo tiene en internet. Empieza con https://"
        error={errores.campos.enlace}
      >
        <input
          type="url"
          value={enlace}
          maxLength={200}
          onChange={(e) => setEnlace(e.target.value)}
        />
      </Campo>
      {errores.general && (
        <p className="error" role="alert">
          {errores.general}
        </p>
      )}
      <div className="acciones">
        <button
          className="btn"
          disabled={enviando || (texto === vigente?.texto && enlace === vigente.enlace)}
        >
          Publicarlo
        </button>
      </div>
    </form>
  )
}

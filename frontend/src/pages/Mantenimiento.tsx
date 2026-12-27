import { useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { CATEGORIA_FALLA, ESTADO_FALLA } from '../api/types'
import type { Equipo, EstadoFalla, Falla, FallaDetalle, Pagina } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import { Circuito, CircuitoCorto } from '../components/Circuito'
import type { Contacto, Paso } from '../components/Circuito'
import EstadoFallaBadge from '../components/EstadoFallaBadge'
import { Cara } from '../components/FotosTicket'
import Paginacion from '../components/Paginacion'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, Casilla, MarcoDeFormulario } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import { haceCuanto } from '../utils/fecha'
import { pesos } from '../utils/pesos'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }
const FILTROS = [
  ['abiertas', 'Abiertas'],
  ['cerradas', 'Cerradas'],
  ['', 'Todas'],
] as const

/** Reportada, en proceso, reparación y la lámpara: qué ya pasó y qué falta. */
const CONTACTOS: Record<EstadoFalla, Contacto[]> = {
  nueva: ['cerrado', 'abierto', 'apagado', 'apagado'],
  en_proceso: ['cerrado', 'cerrado', 'abierto', 'apagado'],
  terminada: ['cerrado', 'cerrado', 'cerrado', 'cerrado'],
  descartada: ['cerrado', 'fundido', 'apagado', 'apagado'],
}

/** El historial como circuito: lo que ya pasó, lo que sigue y la lámpara al terminar. */
function pasosDe(f: FallaDetalle): Paso[] {
  const nota = (texto: string, usuario: string, fecha: string, costo?: string | null) => (
    <>
      {texto && <p className="texto-libre">{texto}</p>}
      {costo && <p>Costó {pesos(costo)}</p>}
      <p className="ayuda">
        {usuario}, {new Date(fecha).toLocaleString('es-MX')}
      </p>
    </>
  )
  const pasos: Paso[] = [
    {
      contacto: 'cerrado',
      titulo: f.categoria === 'limpieza' ? 'Pedida' : 'Reportada',
      contenido: nota('', f.reportada_por, f.fecha),
    },
    ...f.avances.map((a): Paso => ({
      contacto: a.estado === 'descartada' ? 'fundido' : 'cerrado',
      titulo: ESTADO_FALLA[a.estado],
      contenido: nota(a.nota, a.usuario, a.fecha, a.costo),
    })),
  ]
  if (f.estado === 'terminada') return pasos
  if (f.estado !== 'descartada')
    pasos.push({
      contacto: 'abierto',
      titulo: f.estado === 'nueva' ? 'Falta que alguien la atienda' : 'Falta terminarla',
    })
  return [...pasos, { contacto: 'apagado', titulo: 'Terminada' }]
}

/** Fallas y limpieza; `/mantenimiento/nueva`, `/limpieza` y `/:id` abren su panel. */
export default function Mantenimiento() {
  const { id } = useParams()
  const navegar = useNavigate()
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const [estado, setEstado] = useState<string>('abiertas')
  const [tipo, setTipo] = useState('')
  const [busqueda, setBusqueda] = useState('')
  const [pagina, setPagina] = useState(1)
  const { datos, error, recargar } = useDatos<Pagina<Falla>>(
    `/mantenimiento/?estado=${estado}&tipo=${tipo}&q=${encodeURIComponent(busqueda.trim())}&page=${pagina}`,
    'No se pudo cargar la lista.',
    60_000,
  )
  const atiende = perfil?.es_admin || perfil?.permisos?.mantenimiento === true
  const cerrar = () => void navegar('/mantenimiento')

  function guardado(texto: string) {
    avisar(texto)
    recargar()
    cerrar()
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Mantenimiento</h1>
        <div className="acciones">
          <Link className="btn" to="/mantenimiento/nueva">
            Reportar una falla
          </Link>
          <Link className="btn secundario" to="/mantenimiento/limpieza">
            Pedir limpieza
          </Link>
        </div>
      </div>
      <p className="ayuda">
        {atiende
          ? 'Las fallas y la limpieza que se pide: lo urgente y lo más antiguo sale primero.'
          : 'Aquí sigues las fallas que has reportado y la limpieza que has pedido.'}
      </p>
      <div className="herramientas">
        <input
          type="search"
          placeholder="Buscar por qué es, lugar o responsable"
          aria-label="Buscar"
          value={busqueda}
          onChange={(e) => {
            setBusqueda(e.target.value)
            setPagina(1)
          }}
        />
        <select
          aria-label="Filtrar por tipo"
          value={tipo}
          onChange={(e) => {
            setTipo(e.target.value)
            setPagina(1)
          }}
        >
          <option value="">Fallas y limpieza</option>
          <option value="fallas">Solo fallas</option>
          <option value="limpieza">Solo limpieza</option>
        </select>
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
          <ul className="derivaciones con-circuito">
            {datos.results.map((f) => (
              <li key={f.id}>
                <Link to={`/mantenimiento/${f.id}`}>{f.titulo}</Link>
                <span>{haceCuanto(f.fecha)}</span>
                <span className="entero">
                  {f.equipo_nombre && `${f.equipo_nombre}, `}
                  {f.lugar}. {CATEGORIA_FALLA[f.categoria]}.
                </span>
                <CircuitoCorto contactos={CONTACTOS[f.estado]} />
                <span>
                  <EstadoFallaBadge estado={f.estado} />
                  {f.urgente && <span className="etiqueta cancelado">Urgente</span>}
                  {f.responsable && `La atiende ${f.responsable}`}
                </span>
                <span className="ayuda">{f.folio}</span>
              </li>
            ))}
          </ul>
          {datos.results.length === 0 && (
            <div className="vacio">
              <p>
                {busqueda.trim()
                  ? 'Nada coincide con la búsqueda.'
                  : estado === 'abiertas'
                    ? 'No hay nada pendiente. Si algo no funciona, repórtalo aquí; si algo está sucio, pide limpieza.'
                    : 'Todavía no hay nada en esta lista.'}
              </p>
            </div>
          )}
          <Paginacion pagina={pagina} total={datos.count} onCambio={setPagina} />
        </>
      )}
      {(id === 'nueva' || id === 'limpieza') && (
        <FormReportar
          key={id}
          limpieza={id === 'limpieza'}
          onGuardado={guardado}
          onCancelar={cerrar}
        />
      )}
      {id && id !== 'nueva' && id !== 'limpieza' && (
        <Ficha key={id} id={id} atiende={atiende} onGuardado={guardado} onCerrar={cerrar} />
      )}
    </>
  )
}

interface FormProps {
  /** No es algo descompuesto: solo hay que limpiar. */
  limpieza: boolean
  onGuardado: (aviso: string) => void
  onCancelar: () => void
}

function FormReportar({ limpieza, onGuardado, onCancelar }: FormProps) {
  // Viene de la ficha de un equipo: ya se sabe cuál es y dónde está.
  const equipo = (useLocation().state as { equipo?: Equipo } | null)?.equipo
  const [datos, setDatos] = useState({
    titulo: '',
    lugar: equipo?.lugar ?? '',
    categoria: limpieza ? 'limpieza' : equipo ? 'laboratorio' : '',
    equipo: equipo?.id ?? null,
    urgente: false,
    detalle: '',
  })
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)
  const poner = (cambio: Partial<typeof datos>) => setDatos({ ...datos, ...cambio })

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    try {
      const f = await api.post<Falla>('/mantenimiento/', datos)
      onGuardado(
        `${limpieza ? 'Se pidió la limpieza' : 'Se reportó la falla'} con el folio ${f.folio}.`,
      )
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={limpieza ? 'Pedir limpieza' : 'Reportar una falla'}
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general}
    >
      {limpieza ? null : equipo ? (
        <p>
          Equipo: <strong>{equipo.nombre}</strong>
        </p>
      ) : (
        <p className="ayuda">
          ¿Es un equipo de un taller o laboratorio? Búscalo en{' '}
          <Link to="/equipos">Equipo y talleres</Link> y repórtalo desde ahí.
        </p>
      )}
      {errores.campos.equipo && <p className="error">{errores.campos.equipo}</p>}
      <Campo
        etiqueta={limpieza ? '¿Qué hay que limpiar?' : '¿Qué falla?'}
        error={errores.campos.titulo}
      >
        <input
          value={datos.titulo}
          onChange={(e) => poner({ titulo: e.target.value })}
          placeholder={limpieza ? 'Ej. El piso y las mesas' : 'Ej. El clima no enfría'}
          maxLength={120}
          required
        />
      </Campo>
      <Campo etiqueta="¿Dónde?" error={errores.campos.lugar}>
        <input
          value={datos.lugar}
          onChange={(e) => poner({ lugar: e.target.value })}
          placeholder="Ej. Edificio A, aula 12"
          maxLength={120}
          required
        />
      </Campo>
      {!limpieza && (
        <Campo etiqueta="Tipo de falla" error={errores.campos.categoria}>
          <select
            value={datos.categoria}
            onChange={(e) => poner({ categoria: e.target.value })}
            required
          >
            <option value="">Elige una opción</option>
            {Object.entries(CATEGORIA_FALLA)
              .filter(([clave]) => clave !== 'limpieza')
              .map(([clave, texto]) => (
                <option key={clave} value={clave}>
                  {texto}
                </option>
              ))}
          </select>
        </Campo>
      )}
      <Casilla
        etiqueta="Es urgente"
        ayuda="Hay riesgo para las personas o detiene clases."
        marcada={datos.urgente}
        onCambio={(urgente) => poner({ urgente })}
      />
      <Campo
        etiqueta={limpieza ? 'Para cuándo y otros detalles (opcional)' : 'Más detalles (opcional)'}
        error={errores.campos.detalle}
      >
        <textarea
          rows={4}
          value={datos.detalle}
          onChange={(e) => poner({ detalle: e.target.value })}
          maxLength={2000}
        />
      </Campo>
    </MarcoDeFormulario>
  )
}

interface FichaProps {
  id: string
  atiende: boolean
  onGuardado: (aviso: string) => void
  onCerrar: () => void
}

/** La falla con su historial y, para quien la atiende, el siguiente paso. */
function Ficha({ id, atiende, onGuardado, onCerrar }: FichaProps) {
  const { datos: f, error } = useDatos<FallaDetalle>(
    `/mantenimiento/${id}/`,
    'No se encontró o no tienes permiso para verla.',
  )
  return (
    <Panel titulo={f ? `${f.folio} ${f.titulo}` : 'Mantenimiento'} onCerrar={onCerrar}>
      {error && <p className="error">{error}</p>}
      {f && (
        <>
          <p>
            <EstadoFallaBadge estado={f.estado} />
            {f.urgente && <span className="etiqueta cancelado">Urgente</span>}
          </p>
          <dl className="datos">
            {f.equipo && (
              <>
                <dt>Equipo</dt>
                <dd>
                  <Link to={`/equipos/${f.equipo}`}>{f.equipo_nombre}</Link>
                </dd>
              </>
            )}
            <dt>Lugar</dt>
            <dd>{f.lugar}</dd>
            <dt>Tipo</dt>
            <dd>{CATEGORIA_FALLA[f.categoria]}</dd>
            <dt>Reportó</dt>
            <dd>
              {f.alumno_matricula ? (
                <Link to={`/expediente/${encodeURIComponent(f.alumno_matricula)}`}>
                  {f.reportada_por}
                </Link>
              ) : (
                f.reportada_por
              )}
            </dd>
            <dt>La atiende</dt>
            <dd>{f.responsable || 'Sin responsable'}</dd>
          </dl>
          {f.detalle && <p className="texto-libre">{f.detalle}</p>}
          {f.fotos && f.fotos.length > 0 && (
            <div className="caras-ticket">
              {f.fotos.map((fid, i) => (
                <Cara
                  key={fid}
                  ruta={`/mantenimiento/${f.id}/fotos/${fid}/`}
                  nombre={`Foto ${i + 1} de la falla ${f.folio}`}
                />
              ))}
            </div>
          )}
          <Circuito pasos={pasosDe(f)} />
          {atiende && <FormAtender falla={f} onGuardado={onGuardado} />}
        </>
      )}
    </Panel>
  )
}

function FormAtender({ falla, onGuardado }: { falla: Falla; onGuardado: (aviso: string) => void }) {
  const [estado, setEstado] = useState<EstadoFalla>(
    falla.estado === 'nueva' ? 'en_proceso' : falla.estado,
  )
  const [responsable, setResponsable] = useState(falla.responsable)
  const [nota, setNota] = useState('')
  const [costo, setCosto] = useState('')
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)
  const cierra = estado === 'terminada' || estado === 'descartada'

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    try {
      await api.post(`/mantenimiento/${falla.id}/atender/`, {
        estado,
        responsable,
        nota,
        costo: costo || null,
      })
      onGuardado(`${falla.folio}: ${ESTADO_FALLA[estado].toLowerCase()}.`)
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <form
      className="edicion"
      aria-label="Registrar avance"
      onSubmit={(e) => {
        e.preventDefault()
        void guardar()
      }}
    >
      <h4>Registrar avance</h4>
      <div className="edicion-campos">
        <Campo etiqueta="Estado" error={errores.campos.estado}>
          <select value={estado} onChange={(e) => setEstado(e.target.value as EstadoFalla)}>
            {Object.entries(ESTADO_FALLA).map(([clave, texto]) => (
              <option key={clave} value={clave}>
                {texto}
              </option>
            ))}
          </select>
        </Campo>
        <Campo etiqueta="Quién la atiende" error={errores.campos.responsable}>
          <input
            value={responsable}
            onChange={(e) => setResponsable(e.target.value)}
            placeholder="Persona o proveedor"
            maxLength={120}
          />
        </Campo>
        <Campo
          etiqueta={cierra ? 'Qué se hizo o por qué se descarta' : 'Nota (opcional)'}
          error={errores.campos.nota}
        >
          <textarea
            rows={3}
            value={nota}
            onChange={(e) => setNota(e.target.value)}
            maxLength={2000}
            required={cierra}
          />
        </Campo>
        <Campo
          etiqueta="Cuánto costó (opcional)"
          ayuda="Refacciones y servicio de este avance. Se van sumando."
          error={errores.campos.costo}
        >
          <input
            type="number"
            min="0"
            max="99999999.99"
            step="0.01"
            value={costo}
            onChange={(e) => setCosto(e.target.value)}
          />
        </Campo>
      </div>
      {errores.general && (
        <p className="error" role="alert">
          {errores.general}
        </p>
      )}
      <div className="acciones">
        <button className="btn" disabled={guardando}>
          {guardando ? 'Guardando…' : 'Guardar avance'}
        </button>
      </div>
    </form>
  )
}

import { useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import { CADA, CATEGORIA_FALLA } from '../api/types'
import type { Equipo, Pagina, Rutina, RutinaDetalle, RutinasPorLugar } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import Paginacion from '../components/Paginacion'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, Casilla, MarcoDeFormulario } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import { comoCampo, soloDia } from '../utils/fecha'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }
const FILTROS = [
  ['tocan', 'Por hacer'],
  ['', 'Todas'],
  ['pausadas', 'Pausadas'],
] as const

/** Para no empezar en blanco: lo que propone el TPM (orden, limpieza, revisión y seguridad). */
const PROPUESTAS = [
  {
    titulo: 'Limpiar el aula',
    categoria: 'limpieza',
    cada: 1,
    puntos: [
      'Piso barrido y trapeado',
      'Mesas y pizarrón limpios',
      'Basura vacía',
      'Luces y contactos en buen estado',
    ],
  },
  {
    titulo: 'Dejar en orden el taller (5S)',
    categoria: 'laboratorio',
    cada: 7,
    puntos: [
      'Solo está lo que se usa',
      'Cada herramienta en su lugar',
      'Piso y mesas limpios, sin aceite',
      'Cables y contactos en buen estado',
      'Nada estorba la salida ni el extintor',
    ],
  },
  {
    titulo: 'Cuidar la máquina',
    categoria: 'laboratorio',
    cada: 7,
    puntos: [
      'Limpia, sin rebaba ni polvo',
      'Lubricada y sin fugas',
      'Tornillos y bandas bien apretados',
      'Guardas puestas y paro de emergencia funcionando',
      'Sin ruidos ni vibraciones raras',
    ],
  },
  {
    titulo: 'Revisar el clima',
    categoria: 'clima',
    cada: 91,
    puntos: ['Filtros limpios', 'Enfría bien', 'No gotea', 'Sin ruidos raros'],
  },
  {
    titulo: 'Revisar los extintores',
    categoria: 'otro',
    cada: 30,
    puntos: ['En su lugar y a la vista', 'Con presión, en verde', 'Con su sello', 'Sin vencer'],
  },
]

function Estado({ de: r }: { de: Rutina }) {
  const hoy = comoCampo()
  if (!r.activa) return <span className="etiqueta">Pausada</span>
  if (r.toca < hoy) return <span className="etiqueta cancelado">Atrasada</span>
  if (r.toca === hoy) return <span className="etiqueta pendiente">Toca hoy</span>
  return <span className="etiqueta pagado">Toca el {soloDia(r.toca)}</span>
}

/** Lo que se limpia y se revisa cada tanto (TPM); `/rutinas/nueva` y `/rutinas/:id` abren su panel. */
export default function Rutinas() {
  const { id } = useParams()
  const navegar = useNavigate()
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const [estado, setEstado] = useState('tocan')
  const [lugar, setLugar] = useState('')
  const [busqueda, setBusqueda] = useState('')
  const [pagina, setPagina] = useState(1)
  const atiende = perfil?.es_admin || perfil?.permisos?.mantenimiento === true
  const filtros = new URLSearchParams({ estado, lugar, q: busqueda.trim(), page: String(pagina) })
  const { datos, error, recargar } = useDatos<Pagina<Rutina>>(
    `/mantenimiento/rutinas/?${filtros}`,
    'No se pudieron cargar las rutinas.',
  )
  const resumen = useDatos<RutinasPorLugar[]>(
    atiende ? '/mantenimiento/rutinas/resumen/' : null,
    'No se pudo cargar cómo va cada lugar.',
  )
  const receso = useDatos<{ inhabil: boolean }>('/mantenimiento/rutinas/receso/', '')
  const lugares = resumen.datos ?? []
  const cerrar = () => void navegar('/rutinas')

  function guardado(texto: string) {
    avisar(texto)
    recargar()
    resumen.recargar()
    cerrar()
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Rutinas</h1>
        {atiende && (
          <Link className="btn" to="/rutinas/nueva">
            Programar una rutina
          </Link>
        )}
      </div>
      <p className="ayuda">
        {atiende
          ? 'Lo que se limpia y se revisa cada tanto, para que no falle (TPM). Lo que sale mal queda reportado solo. «A tiempo» cuenta los últimos 30 días.'
          : 'Lo que te toca limpiar y revisar. Si algo sale mal, aquí mismo queda reportado.'}
      </p>
      {receso.datos?.inhabil && (
        <p className="aviso" role="status">
          Hoy es día inhábil o vacaciones según el calendario interno: las rutinas en receso no se
          cuentan como atrasadas.
        </p>
      )}
      {resumen.error && <p className="error">{resumen.error}</p>}
      {lugares.length > 0 && (
        <table className="tabla-montos">
          <thead>
            <tr>
              <th>Lugar</th>
              <th>Rutinas</th>
              <th>Atrasadas</th>
              <th>A tiempo</th>
            </tr>
          </thead>
          <tbody>
            {lugares.map((l) => (
              <tr key={l.lugar}>
                <td>
                  <button
                    aria-pressed={lugar === l.lugar}
                    onClick={() => {
                      setLugar(lugar === l.lugar ? '' : l.lugar)
                      setPagina(1)
                    }}
                  >
                    {l.lugar}
                  </button>
                </td>
                <td>{l.total}</td>
                <td>{l.atrasadas}</td>
                <td>{l.a_tiempo === null ? '—' : `${l.a_tiempo} %`}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <div className="herramientas">
        <input
          type="search"
          placeholder="Buscar por rutina, lugar, equipo o persona"
          aria-label="Buscar rutinas"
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
            {datos.results.map((r) => (
              <li key={r.id}>
                <Link to={`/rutinas/${r.id}`}>{r.titulo}</Link>
                <span>
                  <Estado de={r} />
                </span>
                <span className="entero">
                  {[r.equipo_nombre, r.lugar, r.cada_texto, r.quien_nombre]
                    .filter(Boolean)
                    .join('. ')}
                </span>
              </li>
            ))}
          </ul>
          {datos.count === 0 && (
            <p className="vacio">
              {busqueda.trim() || lugar || estado === 'pausadas'
                ? 'No hay rutinas que coincidan.'
                : estado === 'tocan'
                  ? 'Hoy no falta ninguna rutina.'
                  : atiende
                    ? 'Todavía no hay rutinas programadas.'
                    : 'No tienes rutinas a tu cargo.'}
            </p>
          )}
          <Paginacion pagina={pagina} total={datos.count} onCambio={setPagina} />
        </>
      )}
      {id === 'nueva' && atiende && (
        <FormRutina rutina={null} onGuardado={guardado} onCancelar={cerrar} />
      )}
      {id && id !== 'nueva' && (
        <Ficha key={id} id={id} atiende={atiende} onGuardado={guardado} onCerrar={cerrar} />
      )}
    </>
  )
}

interface FormRutinaProps {
  rutina: Rutina | null
  onGuardado: (aviso: string) => void
  onCancelar: () => void
}

function FormRutina({ rutina, onGuardado, onCancelar }: FormRutinaProps) {
  // Viene de la ficha de un equipo: ya se sabe cuál es y dónde está.
  const equipo = (useLocation().state as { equipo?: Equipo } | null)?.equipo
  const deEquipo = rutina?.equipo_nombre ?? equipo?.nombre
  const [datos, setDatos] = useState({
    titulo: rutina?.titulo ?? '',
    lugar: rutina?.lugar ?? equipo?.lugar ?? '',
    equipo: rutina?.equipo ?? equipo?.id ?? null,
    categoria: rutina?.categoria ?? (equipo ? 'laboratorio' : ''),
    puntos: rutina?.puntos ?? '',
    cada: String(rutina?.cada ?? 7),
    toca: rutina?.toca ?? comoCampo(),
    quien: rutina?.quien ? String(rutina.quien) : '',
  })
  const personas = useDatos<{ id: number; nombre: string }[]>(
    '/mantenimiento/rutinas/personas/',
    'No se pudo cargar a quién se le puede encargar.',
  )
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)
  const poner = (cambio: Partial<typeof datos>) => setDatos({ ...datos, ...cambio })

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    const cuerpo = { ...datos, quien: datos.quien || null }
    try {
      if (rutina) await api.patch(`/mantenimiento/rutinas/${rutina.id}/`, cuerpo)
      else await api.post('/mantenimiento/rutinas/', cuerpo)
      onGuardado(`Se guardó «${datos.titulo.trim()}».`)
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={rutina ? `Editar ${rutina.titulo}` : 'Programar una rutina'}
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general || personas.error}
    >
      {deEquipo && (
        <p>
          Equipo: <strong>{deEquipo}</strong>
        </p>
      )}
      {!rutina && (
        <Campo etiqueta="Empezar con" ayuda="Trae qué revisar; cámbialo como quieras.">
          <select
            defaultValue=""
            onChange={(e) => {
              const p = PROPUESTAS[Number(e.target.value)]
              poner({
                titulo: p.titulo,
                categoria: p.categoria,
                cada: String(p.cada),
                puntos: p.puntos.join('\n'),
              })
            }}
          >
            <option value="" disabled>
              En blanco
            </option>
            {PROPUESTAS.map((p, i) => (
              <option key={p.titulo} value={i}>
                {p.titulo}
              </option>
            ))}
          </select>
        </Campo>
      )}
      <Campo etiqueta="¿Qué se hace?" error={errores.campos.titulo}>
        <input
          value={datos.titulo}
          maxLength={120}
          onChange={(e) => poner({ titulo: e.target.value })}
          required
        />
      </Campo>
      {!deEquipo && (
        <Campo etiqueta="¿Dónde?" error={errores.campos.lugar}>
          <input
            value={datos.lugar}
            maxLength={120}
            placeholder="Ej. Edificio A, aula 12"
            onChange={(e) => poner({ lugar: e.target.value })}
            required
          />
        </Campo>
      )}
      <Campo etiqueta="Tipo" error={errores.campos.categoria}>
        <select
          value={datos.categoria}
          onChange={(e) => poner({ categoria: e.target.value })}
          required
        >
          <option value="">Elige una opción</option>
          {Object.entries(CATEGORIA_FALLA).map(([clave, texto]) => (
            <option key={clave} value={clave}>
              {texto}
            </option>
          ))}
        </select>
      </Campo>
      <Campo
        etiqueta="Qué se limpia o se revisa"
        ayuda="Uno por renglón: cómo debe quedar. Al hacerla se marca si está bien o mal."
        error={errores.campos.puntos}
      >
        <textarea
          rows={6}
          value={datos.puntos}
          maxLength={2000}
          onChange={(e) => poner({ puntos: e.target.value })}
          required
        />
      </Campo>
      <Campo etiqueta="Cada cuánto" error={errores.campos.cada}>
        <select value={datos.cada} onChange={(e) => poner({ cada: e.target.value })}>
          {Object.entries(CADA).map(([dias, texto]) => (
            <option key={dias} value={dias}>
              {texto}
            </option>
          ))}
        </select>
      </Campo>
      <Campo
        etiqueta={rutina ? 'Cuándo toca' : 'Desde cuándo'}
        ayuda="La siguiente se cuenta desde el día en que se hizo. Si cae en fin de semana, pasa al lunes."
        error={errores.campos.toca}
      >
        <input
          type="date"
          value={datos.toca}
          onChange={(e) => poner({ toca: e.target.value })}
          required
        />
      </Campo>
      <Campo
        etiqueta="Quién la hace"
        ayuda="La ve en su Inicio cuando toca. Sale quien puede entrar a Mantenimiento."
        error={errores.campos.quien}
      >
        <select value={datos.quien} onChange={(e) => poner({ quien: e.target.value })}>
          <option value="">Quien atiende mantenimiento</option>
          {personas.datos?.map((p) => (
            <option key={p.id} value={p.id}>
              {p.nombre}
            </option>
          ))}
        </select>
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

/** La rutina, para hacerla, y cómo ha ido. */
function Ficha({ id, atiende, onGuardado, onCerrar }: FichaProps) {
  const [editando, setEditando] = useState(false)
  const [aviso, setAviso] = useState('')
  const { datos: r, error } = useDatos<RutinaDetalle>(
    `/mantenimiento/rutinas/${id}/`,
    'No se encontró esta rutina.',
  )
  if (r && editando)
    return <FormRutina rutina={r} onGuardado={onGuardado} onCancelar={() => setEditando(false)} />

  async function programar(rutina: Rutina, activa: boolean) {
    try {
      await api.patch(`/mantenimiento/rutinas/${rutina.id}/`, { activa })
      onGuardado(`«${rutina.titulo}» ${activa ? 'vuelve a tocar' : 'quedó en pausa'}.`)
    } catch (e) {
      setAviso(primerMensaje(e))
    }
  }

  return (
    <Panel titulo={r?.titulo ?? 'Rutina'} onCerrar={onCerrar}>
      {error && <p className="error">{error}</p>}
      {r && (
        <>
          <p>
            <Estado de={r} />
          </p>
          <dl className="datos">
            {r.equipo && (
              <>
                <dt>Equipo</dt>
                <dd>
                  <Link to={`/equipos/${r.equipo}`}>{r.equipo_nombre}</Link>
                </dd>
              </>
            )}
            <dt>Lugar</dt>
            <dd>{r.lugar}</dd>
            <dt>Cada cuánto</dt>
            <dd>{r.cada_texto}</dd>
            <dt>La hace</dt>
            <dd>{r.quien_nombre ?? 'Quien atiende mantenimiento'}</dd>
          </dl>
          {r.activa &&
            (r.toca > comoCampo() ? (
              <details className="mes">
                <summary>
                  <strong>Hacerla antes</strong>
                </summary>
                <FormHacer rutina={r} onGuardado={onGuardado} />
              </details>
            ) : (
              <FormHacer rutina={r} onGuardado={onGuardado} />
            ))}
          {r.revisiones.length > 0 && (
            <>
              <h4>Las últimas veces</h4>
              <ul className="renglones">
                {r.revisiones.map((v) => (
                  <li key={v.id}>
                    {soloDia(v.fecha)}, {v.usuario}
                    {comoCampo(v.fecha) > v.tocaba && `. Tocaba el ${soloDia(v.tocaba)}`}
                    <span className="sub">
                      {v.mal ? `Salió mal: ${v.mal.replaceAll('\n', '; ')}.` : 'Todo bien.'}{' '}
                      {v.nota}
                    </span>
                  </li>
                ))}
              </ul>
            </>
          )}
          {aviso && (
            <p className="error" role="alert">
              {aviso}
            </p>
          )}
          <div className="acciones">
            <button
              type="button"
              className="btn secundario"
              onClick={() => {
                setAviso('')
                void abrirArchivo(`/mantenimiento/rutinas/${r.id}/hoja/`).catch((err) =>
                  setAviso(mensajeDePdf(err)),
                )
              }}
            >
              Hoja para taller
            </button>
            {atiende && (
              <>
                <button className="btn secundario" onClick={() => setEditando(true)}>
                  Editar
                </button>
                <button className="btn secundario" onClick={() => void programar(r, !r.activa)}>
                  {r.activa ? 'Pausar' : 'Volver a programarla'}
                </button>
              </>
            )}
          </div>
        </>
      )}
    </Panel>
  )
}

interface FormHacerProps {
  rutina: RutinaDetalle
  onGuardado: (aviso: string) => void
}

/** Punto por punto, bien o mal; de lo que está mal se dice qué tiene, y queda reportado. */
function FormHacer({ rutina, onGuardado }: FormHacerProps) {
  const [puntos, setPuntos] = useState(() =>
    rutina.puntos.split('\n').map((punto) => ({
      punto,
      mal: null as boolean | null,
      falla: '',
      urgente: false,
    })),
  )
  const [nota, setNota] = useState('')
  const [error, setError] = useState('')
  const [guardando, setGuardando] = useState(false)
  const poner = (cual: number, cambio: Partial<(typeof puntos)[number]>) =>
    setPuntos(puntos.map((p, i) => (i === cual ? { ...p, ...cambio } : p)))

  async function guardar() {
    setGuardando(true)
    setError('')
    const mal = puntos
      .filter((p) => p.mal)
      .map(({ punto, falla, urgente }) => ({ punto, falla, urgente }))
    try {
      const { reportadas, toca } = await api.post<Rutina & { reportadas: string[] }>(
        `/mantenimiento/rutinas/${rutina.id}/hacer/`,
        { toca: rutina.toca, mal, nota },
      )
      const avisado = reportadas.length > 0 ? ` Se reportó: ${reportadas.join(', ')}.` : ''
      onGuardado(`Quedó hecha. Vuelve a tocar el ${soloDia(toca)}.${avisado}`)
    } catch (e) {
      setError(primerMensaje(e))
      setGuardando(false)
    }
  }

  return (
    <form
      className="edicion"
      aria-label="Hacerla"
      onSubmit={(e) => {
        e.preventDefault()
        void guardar()
      }}
    >
      <h4>¿Cómo está?</h4>
      <div className="edicion-campos">
        {puntos.map((p, i) => {
          const folio = rutina.fallas.find((f) => f.punto === p.punto)?.folio
          return (
            <div key={p.punto} className="campo" role="radiogroup" aria-label={p.punto}>
              <strong>{p.punto}</strong>
              <div className="bien-o-mal">
                {[false, true].map((mal) => (
                  <label key={String(mal)} className="opcion">
                    <input
                      type="radio"
                      name={`punto-${i}`}
                      checked={p.mal === mal}
                      onChange={() => poner(i, { mal })}
                      required
                    />
                    {mal ? 'Mal' : 'Bien'}
                  </label>
                ))}
              </div>
              {folio && <span className="ayuda">Ya está reportado: {folio}.</span>}
              {p.mal && !folio && (
                <>
                  <Campo etiqueta="¿Qué tiene?">
                    <input
                      value={p.falla}
                      maxLength={120}
                      onChange={(e) => poner(i, { falla: e.target.value })}
                      required
                    />
                  </Campo>
                  <Casilla
                    etiqueta="Es urgente"
                    ayuda="Hay riesgo para las personas o detiene clases."
                    marcada={p.urgente}
                    onCambio={(urgente) => poner(i, { urgente })}
                  />
                </>
              )}
            </div>
          )
        })}
        <Campo etiqueta="Nota (opcional)">
          <textarea
            rows={2}
            value={nota}
            maxLength={2000}
            onChange={(e) => setNota(e.target.value)}
          />
        </Campo>
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="acciones">
        <button className="btn" type="submit" disabled={guardando}>
          {guardando ? 'Guardando…' : 'Quedó hecha'}
        </button>
      </div>
    </form>
  )
}

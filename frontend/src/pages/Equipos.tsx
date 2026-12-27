import { useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import type { Equipo, EquipoDetalle, Pagina, TallerResumen } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import CargarExcel from '../components/CargarExcel'
import EstadoFallaBadge from '../components/EstadoFallaBadge'
import Paginacion from '../components/Paginacion'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, MarcoDeFormulario } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import { soloDia } from '../utils/fecha'
import { pesos } from '../utils/pesos'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }
const FILTROS = [
  ['', 'En uso'],
  ['por_reparar', 'Por reparar'],
  ['sirve', 'Sirven'],
  ['baja', 'De baja'],
] as const

function Estado({ de: e }: { de: Equipo }) {
  if (e.baja) return <span className="etiqueta">De baja</span>
  return e.por_reparar ? (
    <span className="etiqueta pendiente">Por reparar</span>
  ) : (
    <span className="etiqueta pagado">Sirve</span>
  )
}

/** Qué equipo sirve en cada taller (el inventario oficial es de Activo Fijo); `/equipos/nuevo` y `/equipos/:id` abren su panel. */
export default function Equipos() {
  const { id } = useParams()
  const navegar = useNavigate()
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const [params] = useSearchParams()
  const [estado, setEstado] = useState(params.get('estado') ?? '')
  const [lugar, setLugar] = useState('')
  const [busqueda, setBusqueda] = useState('')
  const [pagina, setPagina] = useState(1)
  const atiende = perfil?.es_admin || perfil?.permisos?.mantenimiento === true
  const filtros = new URLSearchParams({ estado, lugar, q: busqueda.trim(), page: String(pagina) })
  const { datos, error, recargar } = useDatos<Pagina<Equipo>>(
    `/mantenimiento/equipos/?${filtros}`,
    'No se pudo cargar el equipo.',
  )
  const resumen = useDatos<TallerResumen[]>(
    atiende ? '/mantenimiento/equipos/resumen/' : null,
    'No se pudo cargar el resumen de los talleres.',
  )
  const talleres = resumen.datos ?? []
  const cerrar = () => void navegar('/equipos')

  function guardado(texto: string) {
    avisar(texto)
    recargar()
    resumen.recargar()
    cerrar()
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Equipo y talleres</h1>
        {atiende && (
          <Link className="btn" to="/equipos/nuevo">
            Agregar equipo
          </Link>
        )}
      </div>
      <p className="ayuda">
        Qué equipo sirve y cuál falta reparar en cada taller. Si algo falla, ábrelo y repórtalo. El
        inventario oficial y sus responsables los lleva Activo Fijo.
      </p>
      {atiende && (
        <CargarExcel<{ nuevos: number; actualizados: number }>
          que="equipos"
          ruta="/mantenimiento/equipos/"
          onCargado={(r) => {
            avisar(`Equipos: ${r.nuevos} nuevos, ${r.actualizados} actualizados.`)
            recargar()
            resumen.recargar()
          }}
        >
          Descarga el machote, llénalo con Nombre y Taller o laboratorio (lo demás es opcional) y
          súbelo. Si el número de inventario ya existe, se actualiza.
        </CargarExcel>
      )}
      {resumen.error && <p className="error">{resumen.error}</p>}
      {talleres.length > 0 && (
        <table className="tabla-montos">
          <thead>
            <tr>
              <th>Taller</th>
              <th>Equipos</th>
              <th>Por reparar</th>
              <th>Gastado</th>
            </tr>
          </thead>
          <tbody>
            {talleres.map((t) => (
              <tr key={t.lugar}>
                <td>
                  <button
                    aria-pressed={lugar === t.lugar}
                    onClick={() => {
                      setLugar(lugar === t.lugar ? '' : t.lugar)
                      setPagina(1)
                    }}
                  >
                    {t.lugar}
                  </button>
                </td>
                <td>{t.total}</td>
                <td>{t.por_reparar}</td>
                <td>{pesos(t.gastado)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <div className="herramientas">
        <input
          type="search"
          placeholder="Buscar por equipo, taller, materia o número"
          aria-label="Buscar equipo"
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
            {datos.results.map((e) => (
              <li key={e.id}>
                <Link to={`/equipos/${e.id}`}>{e.nombre}</Link>
                <span>
                  <Estado de={e} />
                </span>
                <span className="entero">
                  {[e.lugar, e.numero, e.materias].filter(Boolean).join('. ')}
                </span>
              </li>
            ))}
          </ul>
          {datos.count === 0 && (
            <p className="vacio">
              {busqueda.trim() || estado || lugar
                ? 'No hay equipo que coincida.'
                : 'Todavía no hay equipo registrado.'}
            </p>
          )}
          <Paginacion pagina={pagina} total={datos.count} onCambio={setPagina} />
        </>
      )}
      <datalist id="talleres">
        {talleres.map((t) => (
          <option key={t.lugar} value={t.lugar} />
        ))}
      </datalist>
      {id === 'nuevo' && atiende && (
        <FormEquipo equipo={null} onGuardado={guardado} onCancelar={cerrar} />
      )}
      {id && id !== 'nuevo' && (
        <Ficha key={id} id={id} atiende={atiende} onGuardado={guardado} onCerrar={cerrar} />
      )}
    </>
  )
}

interface FormEquipoProps {
  equipo: Equipo | null
  onGuardado: (aviso: string) => void
  onCancelar: () => void
}

function FormEquipo({ equipo, onGuardado, onCancelar }: FormEquipoProps) {
  const [datos, setDatos] = useState({
    nombre: equipo?.nombre ?? '',
    lugar: equipo?.lugar ?? '',
    numero: equipo?.numero ?? '',
    marca: equipo?.marca ?? '',
    materias: equipo?.materias ?? '',
    falla: '',
  })
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)
  const poner = (cambio: Partial<typeof datos>) => setDatos({ ...datos, ...cambio })

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    try {
      if (equipo) await api.patch(`/mantenimiento/equipos/${equipo.id}/`, datos)
      else await api.post('/mantenimiento/equipos/', datos)
      onGuardado(`Se guardó «${datos.nombre.trim()}».`)
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={equipo ? `Editar ${equipo.nombre}` : 'Agregar equipo'}
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general}
    >
      <Campo etiqueta="¿Qué es?" error={errores.campos.nombre}>
        <input
          value={datos.nombre}
          maxLength={120}
          placeholder="Ej. Torno paralelo"
          onChange={(e) => poner({ nombre: e.target.value })}
          required
        />
      </Campo>
      <Campo etiqueta="Taller o laboratorio" error={errores.campos.lugar}>
        <input
          list="talleres"
          value={datos.lugar}
          maxLength={120}
          placeholder="Ej. Taller de máquinas"
          onChange={(e) => poner({ lugar: e.target.value })}
          required
        />
      </Campo>
      <Campo
        etiqueta="Número de inventario (opcional)"
        ayuda="El de Activo Fijo."
        error={errores.campos.numero}
      >
        <input
          value={datos.numero}
          maxLength={60}
          onChange={(e) => poner({ numero: e.target.value })}
        />
      </Campo>
      <Campo etiqueta="Marca, modelo y serie (opcional)" error={errores.campos.marca}>
        <input
          value={datos.marca}
          maxLength={200}
          onChange={(e) => poner({ marca: e.target.value })}
        />
      </Campo>
      <Campo etiqueta="Materias que lo usan (opcional)" error={errores.campos.materias}>
        <input
          value={datos.materias}
          maxLength={200}
          onChange={(e) => poner({ materias: e.target.value })}
        />
      </Campo>
      {!equipo && (
        <Campo
          etiqueta="¿Tiene alguna falla? (opcional)"
          ayuda="Si la escribes, queda reportada y el equipo sale por reparar."
          error={errores.campos.falla}
        >
          <input
            value={datos.falla}
            maxLength={120}
            placeholder="Ej. No prende"
            onChange={(e) => poner({ falla: e.target.value })}
          />
        </Campo>
      )}
    </MarcoDeFormulario>
  )
}

interface FichaProps {
  id: string
  atiende: boolean
  onGuardado: (aviso: string) => void
  onCerrar: () => void
}

/** El equipo con sus fallas; quien atiende lo corrige o lo da de baja. */
function Ficha({ id, atiende, onGuardado, onCerrar }: FichaProps) {
  const [haciendo, setHaciendo] = useState<'editar' | 'baja' | null>(null)
  const [aviso, setAviso] = useState('')
  const { datos: e, error } = useDatos<EquipoDetalle>(
    `/mantenimiento/equipos/${id}/`,
    'No se encontró este equipo.',
  )
  if (e && haciendo === 'editar')
    return <FormEquipo equipo={e} onGuardado={onGuardado} onCancelar={() => setHaciendo(null)} />
  if (e && haciendo === 'baja')
    return <FormBaja equipo={e} onGuardado={onGuardado} onCancelar={() => setHaciendo(null)} />

  async function volverAUsar(equipo: Equipo) {
    try {
      await api.post(`/mantenimiento/equipos/${equipo.id}/alta/`, {})
      onGuardado(`«${equipo.nombre}» vuelve a estar en uso.`)
    } catch (err) {
      setAviso(primerMensaje(err))
    }
  }

  return (
    <Panel titulo={e?.nombre ?? 'Equipo'} onCerrar={onCerrar}>
      {error && <p className="error">{error}</p>}
      {e && (
        <>
          <p>
            <Estado de={e} />
          </p>
          <dl className="datos">
            <dt>Taller</dt>
            <dd>{e.lugar}</dd>
            {(
              [
                ['Inventario', e.numero],
                ['Marca', e.marca],
                ['Materias', e.materias],
                ['Gastado', e.gastado && pesos(e.gastado)],
                ['De baja', e.baja && `${soloDia(e.baja)}. ${e.motivo_baja}`],
              ] as const
            ).map(
              ([titulo, valor]) =>
                valor && (
                  <div key={titulo} className="fila">
                    <dt>{titulo}</dt>
                    <dd>{valor}</dd>
                  </div>
                ),
            )}
          </dl>
          {e.fallas.length > 0 && (
            <>
              <h4>Sus fallas</h4>
              <ul className="derivaciones">
                {e.fallas.map((f) => (
                  <li key={f.id}>
                    <Link to={`/mantenimiento/${f.id}`}>{f.titulo}</Link>
                    <EstadoFallaBadge estado={f.estado} />
                    <span className="entero ayuda">{soloDia(f.fecha)}</span>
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
            {!e.baja && (
              <>
                <Link className="btn" to="/mantenimiento/nueva" state={{ equipo: e }}>
                  Reportar una falla
                </Link>
                <button
                  type="button"
                  className="btn secundario"
                  onClick={() => {
                    setAviso('')
                    void abrirArchivo(`/mantenimiento/equipos/${e.id}/qr/`).catch((err) =>
                      setAviso(mensajeDePdf(err)),
                    )
                  }}
                >
                  QR para reportar
                </button>
              </>
            )}
            {atiende && !e.baja && (
              <>
                <Link className="btn secundario" to="/rutinas/nueva" state={{ equipo: e }}>
                  Programar una rutina
                </Link>
                <button className="btn secundario" onClick={() => setHaciendo('editar')}>
                  Editar
                </button>
                <button className="btn secundario" onClick={() => setHaciendo('baja')}>
                  Dar de baja
                </button>
              </>
            )}
            {atiende && e.baja && (
              <button className="btn secundario" onClick={() => void volverAUsar(e)}>
                Volver a usarlo
              </button>
            )}
          </div>
        </>
      )}
    </Panel>
  )
}

function FormBaja({ equipo, onGuardado, onCancelar }: FormEquipoProps & { equipo: Equipo }) {
  const [motivo, setMotivo] = useState('')
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    try {
      await api.post(`/mantenimiento/equipos/${equipo.id}/baja/`, { motivo })
      onGuardado(`«${equipo.nombre}» quedó de baja.`)
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={`Dar de baja ${equipo.nombre}`}
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general}
    >
      <Campo
        etiqueta="¿Por qué ya no se usa?"
        ayuda="Aquí queda en «De baja» con tu motivo y sus fallas abiertas se descartan. La baja oficial se ve con Activo Fijo."
        error={errores.campos.motivo}
      >
        <input
          value={motivo}
          maxLength={300}
          onChange={(e) => setMotivo(e.target.value)}
          required
        />
      </Campo>
    </MarcoDeFormulario>
  )
}

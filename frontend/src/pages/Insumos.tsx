import { useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { TIPO_DE_MOVIMIENTO } from '../api/types'
import type { Insumo, InsumoDetalle, Pagina, ResumenInsumos } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import CargarExcel from '../components/CargarExcel'
import Paginacion from '../components/Paginacion'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, MarcoDeFormulario } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import { usa } from '../modulos'
import { conHora } from '../utils/fecha'
import { cantidad, cuanto } from '../utils/pesos'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }
const FILTROS = [
  ['', 'Todos'],
  ['por_pedir', 'Por pedir'],
  ['sin_uso', 'Ya no se usan'],
] as const
/** Las que caben en una solicitud de compra. */
const CABEN = 40

const paraPedir = (i: Insumo) => ({
  nombre: i.nombre,
  unidad: i.unidad,
  cantidad: String(Number(i.falta) || ''),
})

function Estado({ de: i }: { de: Insumo }) {
  if (!i.activo) return <span className="etiqueta">Ya no se usa</span>
  if (Number(i.hay) <= 0) return <span className="etiqueta cancelado">Se acabó</span>
  return Number(i.hay) <= Number(i.minimo) ? (
    <span className="etiqueta pendiente">Quedan pocos</span>
  ) : (
    <span className="etiqueta pagado">Hay</span>
  )
}

/** Las existencias, como en Dolibarr; `/insumos/nuevo`, `/inventario` y `/:id` abren su panel. */
export default function Insumos() {
  const { id } = useParams()
  const navegar = useNavigate()
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const [params] = useSearchParams()
  const [estado, setEstado] = useState(params.get('estado') ?? '')
  const [tipo, setTipo] = useState('')
  const [almacen, setAlmacen] = useState('')
  const [busqueda, setBusqueda] = useState('')
  const [pagina, setPagina] = useState(1)
  const filtros = new URLSearchParams({
    estado,
    tipo,
    almacen,
    q: busqueda.trim(),
    page: String(pagina),
  })
  const { datos, error, recargar } = useDatos<Pagina<Insumo>>(
    `/mantenimiento/insumos/?${filtros}`,
    'No se pudieron cargar los insumos.',
  )
  const resumen = useDatos<ResumenInsumos>(
    '/mantenimiento/insumos/resumen/',
    'No se pudo cargar lo que falta pedir.',
  )
  const almacenes = resumen.datos?.almacenes ?? []
  const faltan = resumen.datos?.por_pedir ?? []
  const pide = usa(perfil, 'compras')
  const cerrar = () => void navegar('/insumos')

  function guardado(texto: string) {
    avisar(texto)
    recargar()
    resumen.recargar()
    cerrar()
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Insumos</h1>
        <div className="acciones">
          <Link className="btn" to="/insumos/nuevo">
            Agregar insumo
          </Link>
          {almacenes.length > 0 && (
            <Link className="btn secundario" to="/insumos/inventario">
              Hacer inventario
            </Link>
          )}
        </div>
      </div>
      <p className="ayuda">
        Lo que se gasta en limpieza y mantenimiento: cuánto hay, quién se lo llevó y qué falta
        pedir. Lo que se confirma en Compras entra solo.
      </p>
      <CargarExcel<{ nuevos: number; actualizados: number }>
        que="insumos"
        ruta="/mantenimiento/insumos/"
        onCargado={(r) => {
          avisar(`Insumos: ${r.nuevos} nuevos, ${r.actualizados} actualizados.`)
          recargar()
          resumen.recargar()
        }}
      >
        Descarga el machote, llénalo (Tipo: «limpieza» o «mantenimiento») y súbelo. La existencia
        inicial solo se suma cuando el insumo es nuevo.
      </CargarExcel>
      {(resumen.error || error) && <p className="error">{resumen.error || error}</p>}
      {faltan.length > 0 && (
        <div className="aviso alerta">
          {faltan.length === 1
            ? `Conviene pedir ${faltan[0].nombre}.`
            : `Conviene pedir ${faltan.length} insumos.`}{' '}
          {pide ? (
            <div className="acciones">
              <Link
                className="btn"
                to="/requisiciones/nueva"
                state={{ faltan: faltan.slice(0, CABEN).map(paraPedir) }}
              >
                Pedir lo que falta
              </Link>
            </div>
          ) : (
            'Avísale a quien hace las compras.'
          )}
        </div>
      )}
      <div className="herramientas">
        <input
          type="search"
          placeholder="Buscar por nombre o número de parte"
          aria-label="Buscar insumos"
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
          <option value="">Limpieza y mantenimiento</option>
          <option value="limpieza">Solo limpieza</option>
          <option value="mantenimiento">Solo mantenimiento</option>
        </select>
        {almacenes.length > 1 && (
          <select
            aria-label="Filtrar por almacén"
            value={almacen}
            onChange={(e) => {
              setAlmacen(e.target.value)
              setPagina(1)
            }}
          >
            <option value="">Todos los almacenes</option>
            {almacenes.map((a) => (
              <option key={a}>{a}</option>
            ))}
          </select>
        )}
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
      {datos && (
        <>
          <ul className="derivaciones">
            {datos.results.map((i) => (
              <li key={i.id}>
                <Link to={`/insumos/${i.id}`}>{i.nombre}</Link>
                <span>
                  <Estado de={i} />
                </span>
                <span className="entero">
                  {cuanto(i.hay, i.unidad)}. {i.almacen}.
                  {Number(i.por_llegar) > 0 && ` Vienen ${cantidad(i.por_llegar)} en camino.`}
                  {estado === 'por_pedir' && ` Conviene pedir ${cantidad(i.falta)}.`}
                </span>
              </li>
            ))}
          </ul>
          {datos.count === 0 && (
            <p className="vacio">
              {estado === 'por_pedir'
                ? 'No falta pedir nada.'
                : busqueda.trim() || tipo || almacen || estado
                  ? 'No hay insumos que coincidan.'
                  : 'Todavía no hay insumos. Agrega el primero con lo que hay hoy.'}
            </p>
          )}
          <Paginacion pagina={pagina} total={datos.count} onCambio={setPagina} />
        </>
      )}
      <datalist id="almacenes">
        {almacenes.map((a) => (
          <option key={a} value={a} />
        ))}
      </datalist>
      {id === 'nuevo' && <FormInsumo insumo={null} onGuardado={guardado} onCancelar={cerrar} />}
      {id === 'inventario' && resumen.datos && (
        <Inventario almacenes={almacenes} onGuardado={guardado} onCancelar={cerrar} />
      )}
      {id && id !== 'nuevo' && id !== 'inventario' && (
        <Ficha key={id} id={id} pide={pide} onGuardado={guardado} onCerrar={cerrar} />
      )}
    </>
  )
}

interface CantidadProps {
  valor: string
  onCambio: (valor: string) => void
  requerida?: boolean
}

const Cantidad = ({ valor, onCambio, requerida = true }: CantidadProps) => (
  <input
    type="number"
    min="0"
    max="999999.99"
    step="0.01"
    value={valor}
    onChange={(e) => onCambio(e.target.value)}
    required={requerida}
  />
)

interface FormInsumoProps {
  insumo: Insumo | null
  onGuardado: (aviso: string) => void
  onCancelar: () => void
}

function FormInsumo({ insumo, onGuardado, onCancelar }: FormInsumoProps) {
  const [datos, setDatos] = useState({
    nombre: insumo?.nombre ?? '',
    tipo: insumo?.tipo ?? '',
    unidad: insumo?.unidad ?? '',
    almacen: insumo?.almacen ?? '',
    minimo: insumo ? String(Number(insumo.minimo)) : '',
    deseado: insumo ? String(Number(insumo.deseado)) : '',
    hay: '',
  })
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)
  const poner = (cambio: Partial<typeof datos>) => setDatos({ ...datos, ...cambio })

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    const { nombre, hay, ...demas } = datos
    try {
      if (insumo) await api.patch(`/mantenimiento/insumos/${insumo.id}/`, demas)
      else await api.post('/mantenimiento/insumos/', { nombre, hay, ...demas })
      onGuardado(`Se guardó «${nombre.trim()}».`)
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={insumo ? `Editar ${insumo.nombre}` : 'Agregar insumo'}
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general}
    >
      {!insumo && (
        <Campo
          etiqueta="¿Qué es?"
          ayuda="Con el mismo nombre se pide en Compras."
          error={errores.campos.nombre}
        >
          <input
            value={datos.nombre}
            maxLength={120}
            placeholder="Ej. Cloro"
            onChange={(e) => poner({ nombre: e.target.value })}
            required
          />
        </Campo>
      )}
      <Campo etiqueta="Para qué se usa" error={errores.campos.tipo}>
        <select value={datos.tipo} onChange={(e) => poner({ tipo: e.target.value })} required>
          <option value="">Elige una opción</option>
          <option value="limpieza">Limpieza</option>
          <option value="mantenimiento">Mantenimiento</option>
        </select>
      </Campo>
      <Campo
        etiqueta="Unidad"
        ayuda="En la que se gasta. Si se compra en otra, al llegar se anota cuánto es."
        error={errores.campos.unidad}
      >
        <input
          value={datos.unidad}
          maxLength={20}
          placeholder="Ej. litro"
          onChange={(e) => poner({ unidad: e.target.value })}
          required
        />
      </Campo>
      <Campo
        etiqueta="Almacén"
        ayuda="A dónde entra lo que se compra. Si es nuevo, escríbelo."
        error={errores.campos.almacen}
      >
        <input
          list="almacenes"
          value={datos.almacen}
          maxLength={120}
          placeholder="Ej. Bodega de limpieza"
          onChange={(e) => poner({ almacen: e.target.value })}
          required
        />
      </Campo>
      {!insumo && (
        <Campo etiqueta="Cuánto hay hoy" error={errores.campos.hay}>
          <Cantidad valor={datos.hay} onCambio={(hay) => poner({ hay })} />
        </Campo>
      )}
      <Campo etiqueta="Avisar cuando queden" error={errores.campos.minimo}>
        <Cantidad valor={datos.minimo} onCambio={(minimo) => poner({ minimo })} />
      </Campo>
      <Campo
        etiqueta="Cuánto debe haber"
        ayuda="De aquí sale cuánto conviene pedir."
        error={errores.campos.deseado}
      >
        <Cantidad valor={datos.deseado} onCambio={(deseado) => poner({ deseado })} />
      </Campo>
    </MarcoDeFormulario>
  )
}

interface FichaProps {
  id: string
  pide: boolean
  onGuardado: (aviso: string) => void
  onCerrar: () => void
}

/** Cuánto hay y dónde, para sacar o meter, y sus últimos movimientos. */
function Ficha({ id, pide, onGuardado, onCerrar }: FichaProps) {
  const [editando, setEditando] = useState(false)
  const [aviso, setAviso] = useState('')
  const { datos: i, error } = useDatos<InsumoDetalle>(
    `/mantenimiento/insumos/${id}/`,
    'No se encontró este insumo.',
  )
  if (i && editando)
    return <FormInsumo insumo={i} onGuardado={onGuardado} onCancelar={() => setEditando(false)} />

  async function usar(insumo: Insumo, activo: boolean) {
    try {
      await api.patch(`/mantenimiento/insumos/${insumo.id}/`, { activo })
      onGuardado(`«${insumo.nombre}» ${activo ? 'se vuelve a usar' : 'ya no se usa'}.`)
    } catch (e) {
      setAviso(primerMensaje(e))
    }
  }

  return (
    <Panel titulo={i?.nombre ?? 'Insumo'} onCerrar={onCerrar}>
      {error && <p className="error">{error}</p>}
      {i && (
        <>
          <p>
            <Estado de={i} />
          </p>
          <dl className="datos">
            {i.almacenes.map((a) => (
              <div key={a.almacen} className="fila">
                <dt>{a.almacen}</dt>
                <dd>{cuanto(a.hay, i.unidad)}</dd>
              </div>
            ))}
            {Number(i.por_llegar) > 0 && (
              <>
                <dt>En camino</dt>
                <dd>{cantidad(i.por_llegar)}</dd>
              </>
            )}
            <dt>Se usó en 30 días</dt>
            <dd>{cantidad(i.usado)}</dd>
            <dt>Avisar cuando queden</dt>
            <dd>{cantidad(i.minimo)}</dd>
            <dt>Debe haber</dt>
            <dd>{cantidad(i.deseado)}</dd>
          </dl>
          {i.activo && <FormMover insumo={i} onGuardado={onGuardado} />}
          <h4>Últimos movimientos</h4>
          <ul className="renglones">
            {i.movimientos.map((m) => (
              <li key={m.id}>
                {TIPO_DE_MOVIMIENTO[m.tipo]}: {Number(m.cantidad) > 0 && '+'}
                {cantidad(m.cantidad)}, {m.almacen}
                <span className="sub">
                  {m.nota && `${m.nota}. `}
                  {m.usuario}, {conHora(m.fecha)}
                </span>
              </li>
            ))}
          </ul>
          {aviso && (
            <p className="error" role="alert">
              {aviso}
            </p>
          )}
          <div className="acciones">
            {pide && i.activo && (
              <Link
                className="btn secundario"
                to="/requisiciones/nueva"
                state={{ faltan: [paraPedir(i)] }}
              >
                Pedir más
              </Link>
            )}
            <button className="btn secundario" onClick={() => setEditando(true)}>
              Editar
            </button>
            <button className="btn secundario" onClick={() => void usar(i, !i.activo)}>
              {i.activo ? 'Ya no se usa' : 'Volver a usarlo'}
            </button>
          </div>
        </>
      )}
    </Panel>
  )
}

const QUE_PASO = {
  salida: 'Salió: se va a usar',
  entrada: 'Entró sin pasar por Compras',
  traslado: 'Se cambió de almacén',
  conteo: 'Se contó y se corrige',
}

function FormMover({
  insumo,
  onGuardado,
}: {
  insumo: InsumoDetalle
  onGuardado: (aviso: string) => void
}) {
  const [datos, setDatos] = useState({
    tipo: 'salida' as keyof typeof QUE_PASO,
    cantidad: '',
    // El suyo, o donde sí haya.
    almacen: (insumo.almacenes.find((a) => Number(a.hay) > 0) ?? insumo.almacenes[0]).almacen,
    destino: '',
    nota: '',
  })
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)
  const poner = (cambio: Partial<typeof datos>) => setDatos({ ...datos, ...cambio })
  const sale = datos.tipo === 'salida'

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    try {
      const i = await api.post<InsumoDetalle>(`/mantenimiento/insumos/${insumo.id}/mover/`, datos)
      onGuardado(`${i.nombre}: hay ${cuanto(i.hay, i.unidad)}.`)
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <form
      className="edicion"
      aria-label="Anotar un movimiento"
      onSubmit={(e) => {
        e.preventDefault()
        void guardar()
      }}
    >
      <h4>Anotar un movimiento</h4>
      <div className="edicion-campos">
        <Campo etiqueta="Qué pasó" error={errores.campos.tipo}>
          <select
            value={datos.tipo}
            onChange={(e) => poner({ tipo: e.target.value as typeof datos.tipo })}
          >
            {Object.entries(QUE_PASO).map(([clave, texto]) => (
              <option key={clave} value={clave}>
                {texto}
              </option>
            ))}
          </select>
        </Campo>
        <Campo
          etiqueta={
            datos.tipo === 'conteo' ? `Cuánto hay (${insumo.unidad})` : `Cuánto (${insumo.unidad})`
          }
          error={errores.campos.cantidad}
        >
          <Cantidad valor={datos.cantidad} onCambio={(c) => poner({ cantidad: c })} />
        </Campo>
        {datos.tipo === 'entrada' ? (
          <Campo etiqueta="Almacén" error={errores.campos.almacen}>
            <input
              list="almacenes"
              value={datos.almacen}
              maxLength={120}
              onChange={(e) => poner({ almacen: e.target.value })}
              required
            />
          </Campo>
        ) : (
          insumo.almacenes.length > 1 && (
            <Campo etiqueta="Almacén" error={errores.campos.almacen}>
              <select value={datos.almacen} onChange={(e) => poner({ almacen: e.target.value })}>
                {insumo.almacenes.map((a) => (
                  <option key={a.almacen}>{a.almacen}</option>
                ))}
              </select>
            </Campo>
          )
        )}
        {datos.tipo === 'traslado' && (
          <Campo etiqueta="A qué almacén" error={errores.campos.destino}>
            <input
              list="almacenes"
              value={datos.destino}
              maxLength={120}
              onChange={(e) => poner({ destino: e.target.value })}
              required
            />
          </Campo>
        )}
        <Campo
          etiqueta={sale ? 'Para qué o quién se lo llevó' : 'Nota (opcional)'}
          error={errores.campos.nota}
        >
          <input
            value={datos.nota}
            maxLength={300}
            onChange={(e) => poner({ nota: e.target.value })}
            required={sale}
          />
        </Campo>
      </div>
      {errores.general && (
        <p className="error" role="alert">
          {errores.general}
        </p>
      )}
      <div className="acciones">
        <button className="btn" type="submit" disabled={guardando}>
          {guardando ? 'Guardando…' : 'Guardar movimiento'}
        </button>
      </div>
    </form>
  )
}

interface InventarioProps {
  almacenes: string[]
  onGuardado: (aviso: string) => void
  onCancelar: () => void
}

/** Se cuenta todo un almacén; lo que no se escriba se queda como está. */
function Inventario({ almacenes, onGuardado, onCancelar }: InventarioProps) {
  const [almacen, setAlmacen] = useState(almacenes[0])
  const [contado, setContado] = useState<Record<number, string>>({})
  const [falla, setFalla] = useState('')
  const [guardando, setGuardando] = useState(false)
  const { datos, error } = useDatos<Pick<Insumo, 'id' | 'nombre' | 'unidad' | 'hay'>[]>(
    `/mantenimiento/insumos/inventario/?almacen=${encodeURIComponent(almacen)}`,
    'No se pudo cargar lo que hay en ese almacén.',
  )
  const contados = Object.entries(contado)
    .filter(([, n]) => n !== '')
    .map(([insumo, n]) => ({ insumo: Number(insumo), cantidad: n }))

  async function guardar() {
    setGuardando(true)
    setFalla('')
    try {
      await api.post('/mantenimiento/insumos/inventario/', { almacen, contados })
      onGuardado(`Quedó el inventario de ${almacen}. Se contaron: ${contados.length}.`)
    } catch (e) {
      setFalla(primerMensaje(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo="Hacer inventario"
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={falla || error}
      deshabilitado={contados.length === 0}
    >
      <p className="ayuda">
        Cuenta lo que hay de verdad. Lo que dejes vacío se queda como está, y queda anotado cuánto
        faltaba o sobraba.
      </p>
      <Campo etiqueta="Almacén">
        <select
          value={almacen}
          onChange={(e) => {
            setAlmacen(e.target.value)
            setContado({})
          }}
        >
          {almacenes.map((a) => (
            <option key={a}>{a}</option>
          ))}
        </select>
      </Campo>
      {datos?.map((i) => (
        <Campo
          key={i.id}
          etiqueta={i.nombre}
          ayuda={`Según el sistema hay ${cuanto(i.hay, i.unidad)}.`}
        >
          <Cantidad
            valor={contado[i.id] ?? ''}
            onCambio={(n) => setContado({ ...contado, [i.id]: n })}
            requerida={false}
          />
        </Campo>
      ))}
    </MarcoDeFormulario>
  )
}

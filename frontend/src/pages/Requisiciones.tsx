import { useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import type { Pagina, Producto, Requerido, Requisicion } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import { CircuitoCorto } from '../components/Circuito'
import type { Contacto } from '../components/Circuito'
import ConfirmarRecepcion from '../components/ConfirmarRecepcion'
import Paginacion from '../components/Paginacion'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, MarcoDeFormulario } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import { manejaCompras } from '../modulos'
import { conHora, haceCuanto } from '../utils/fecha'
import { cantidad, cuanto } from '../utils/pesos'
import { sinAcentos } from '../utils/texto'

const FILTROS = [
  ['por_atender', 'Por atender'],
  ['en_compra', 'En compra'],
  ['terminada', 'Terminadas'],
  ['', 'Todas'],
] as const

const EN_QUE_VA: Record<Requisicion['situacion'], [texto: string, color: string]> = {
  por_atender: ['Por atender', 'pendiente'],
  en_compra: ['En compra', 'beca'],
  terminada: ['Terminada', 'pagado'],
  descartada: ['No se compró', 'cancelado'],
}
const CONTACTOS: Record<Requisicion['situacion'], Contacto[]> = {
  por_atender: ['cerrado', 'abierto', 'apagado'],
  en_compra: ['cerrado', 'cerrado', 'apagado'],
  terminada: ['cerrado', 'cerrado', 'cerrado'],
  descartada: ['cerrado', 'fundido', 'apagado'],
}

/** El camino de cada cosa: se pidió, tiene orden, se autorizó, la tiene el proveedor y llegó. */
const CAMINO: Record<Requerido['situacion'], [texto: string, contactos: Contacto[]]> = {
  por_atender: ['Falta hacer su orden', ['cerrado', 'abierto', 'apagado', 'apagado', 'apagado']],
  por_autorizar: ['Falta autorizarla', ['cerrado', 'cerrado', 'abierto', 'apagado', 'apagado']],
  autorizada: ['Autorizada', ['cerrado', 'cerrado', 'cerrado', 'abierto', 'apagado']],
  pedida: ['Ya la tiene el proveedor', ['cerrado', 'cerrado', 'cerrado', 'cerrado', 'apagado']],
  parcial: ['Llegó una parte', ['cerrado', 'cerrado', 'cerrado', 'cerrado', 'apagado']],
  recibida: ['Llegó', ['cerrado', 'cerrado', 'cerrado', 'cerrado', 'cerrado']],
  descartada: ['No se va a comprar', ['cerrado', 'fundido', 'apagado', 'apagado', 'apagado']],
}

/** Lo que cada área necesita; `/requisiciones/nueva` y `/requisiciones/:id` abren su panel. */
export default function Requisiciones() {
  const { id } = useParams()
  const navegar = useNavigate()
  const avisar = useAvisar()
  const { perfil } = useAuth()
  const compra = perfil !== null && manejaCompras(perfil) === true
  const [estado, setEstado] = useState<string>(compra ? 'por_atender' : '')
  const [busqueda, setBusqueda] = useState('')
  const [pagina, setPagina] = useState(1)
  const { datos, error, recargar } = useDatos<Pagina<Requisicion>>(
    `/compras/requisiciones/?estado=${estado}&q=${encodeURIComponent(busqueda.trim())}&page=${pagina}`,
    'No se pudieron cargar las solicitudes de compra.',
    60_000,
  )
  const cerrar = () => void navegar('/requisiciones')

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Solicitudes de compra</h1>
        <Link className="btn" to="/requisiciones/nueva">
          Pedir una compra
        </Link>
      </div>
      <p className="ayuda">
        {compra
          ? 'Lo que necesita cada área. De aquí sale la orden de compra, sin volver a capturar.'
          : 'Di qué necesitas y para qué, y sigue aquí en qué va. Cuando llegue, tú lo confirmas.'}
      </p>
      <div className="herramientas">
        <input
          type="search"
          placeholder="Folio, producto, para qué o quién"
          aria-label="Buscar solicitudes de compra"
          value={busqueda}
          onChange={(e) => {
            setBusqueda(e.target.value)
            setPagina(1)
          }}
        />
        <div className="chips" role="group" aria-label="Filtrar por situación">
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
            {datos.results.map((q) => (
              <li key={q.id}>
                <Link to={`/requisiciones/${q.id}`}>
                  {q.renglones[0].nombre}
                  {q.renglones.length > 1 && ` y ${q.renglones.length - 1} más`}
                </Link>
                <span>{haceCuanto(q.creada)}</span>
                <span className="entero">
                  {compra && `${q.creada_por}: `}
                  {q.motivo}
                </span>
                <CircuitoCorto contactos={CONTACTOS[q.situacion]} />
                <span>
                  <Etiqueta de={q.situacion} />
                </span>
                <span className="ayuda">{q.folio}</span>
              </li>
            ))}
          </ul>
          {datos.results.length === 0 && (
            <p className="vacio">
              {busqueda.trim()
                ? 'Ninguna solicitud coincide. Prueba también en «Todas».'
                : 'No hay solicitudes en esta lista.'}
            </p>
          )}
          <Paginacion pagina={pagina} total={datos.count} onCambio={setPagina} />
        </>
      )}
      {id === 'nueva' && (
        <FormRequisicion
          onGuardada={(q) => {
            avisar(`Quedó pedida: ${q.folio}. Aquí puedes ver en qué va.`)
            recargar()
            void navegar(`/requisiciones/${q.id}`)
          }}
          onCancelar={cerrar}
        />
      )}
      {id && id !== 'nueva' && (
        <Detalle key={id} id={id} compra={compra} onCambio={recargar} onCerrar={cerrar} />
      )}
    </>
  )
}

const Etiqueta = ({ de }: { de: Requisicion['situacion'] }) => (
  <span className={`etiqueta ${EN_QUE_VA[de][1]}`}>{EN_QUE_VA[de][0]}</span>
)

const RENGLON = { nombre: '', cantidad: '1', unidad: '' }

interface FormProps {
  onGuardada: (requisicion: Requisicion) => void
  onCancelar: () => void
}

function FormRequisicion({ onGuardada, onCancelar }: FormProps) {
  const productos = useDatos<Producto[]>(
    '/compras/productos/',
    'No se pudo cargar la lista de productos.',
  )
  // Viene de Insumos: ya se sabe qué falta y cuánto.
  const traidos = (useLocation().state as { faltan?: (typeof RENGLON)[] } | null)?.faltan
  const [motivo, setMotivo] = useState(traidos ? 'Reponer lo que se acaba en el almacén' : '')
  const [renglones, setRenglones] = useState(traidos ?? [RENGLON])
  const [errores, setErrores] = useState<ErroresDeFormulario>({ general: '', campos: {} })
  const [guardando, setGuardando] = useState(false)
  const seCompran = productos.datos?.filter((p) => p.se_compra)
  const poner = (n: number, cambio: Partial<typeof RENGLON>) =>
    setRenglones(renglones.map((r, i) => (i === n ? { ...r, ...cambio } : r)))

  async function guardar() {
    setGuardando(true)
    try {
      onGuardada(await api.post<Requisicion>('/compras/requisiciones/', { motivo, renglones }))
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo="Pedir una compra"
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general || productos.error}
    >
      <Campo
        etiqueta="Para qué se necesita"
        ayuda="Con esto se decide si se autoriza. Ej. prácticas del laboratorio de soldadura."
        error={errores.campos.motivo}
      >
        <input
          value={motivo}
          maxLength={300}
          onChange={(e) => setMotivo(e.target.value)}
          required
        />
      </Campo>
      <datalist id="productos">
        {seCompran?.map((p) => (
          <option key={p.id} value={p.nombre} />
        ))}
      </datalist>
      {renglones.map((r, n) => (
        <div key={n} className="renglon" role="group" aria-label={`Producto ${n + 1}`}>
          <Campo etiqueta="Qué se necesita">
            <input
              value={r.nombre}
              maxLength={120}
              list="productos"
              autoComplete="off"
              onChange={(e) => {
                const nombre = e.target.value
                const p = seCompran?.find((c) => sinAcentos(c.nombre) === sinAcentos(nombre.trim()))
                poner(n, { nombre, ...(p?.unidad && { unidad: p.unidad }) })
              }}
              required
            />
          </Campo>
          <Campo etiqueta="Cantidad">
            <input
              type="number"
              min="0.01"
              max="999999.99"
              step="0.01"
              value={r.cantidad}
              onChange={(e) => poner(n, { cantidad: e.target.value })}
              required
            />
          </Campo>
          <Campo etiqueta="Unidad">
            <input
              value={r.unidad}
              maxLength={20}
              placeholder="Ej. pieza"
              onChange={(e) => poner(n, { unidad: e.target.value })}
            />
          </Campo>
          {renglones.length > 1 && (
            <button
              type="button"
              className="btn pequeno secundario"
              aria-label={`Quitar el producto ${n + 1}`}
              onClick={() => setRenglones(renglones.filter((_, i) => i !== n))}
            >
              Quitar
            </button>
          )}
        </div>
      ))}
      {errores.campos.renglones && (
        <p className="error" role="alert">
          {errores.campos.renglones}
        </p>
      )}
      <div className="renglones-pie">
        <button
          type="button"
          className="btn pequeno secundario"
          onClick={() => setRenglones([...renglones, RENGLON])}
        >
          Agregar otro
        </button>
      </div>
    </MarcoDeFormulario>
  )
}

interface DetalleProps {
  id: string
  /** Hace las órdenes o las autoriza. */
  compra: boolean
  onCambio: () => void
  onCerrar: () => void
}

/** Lo que se pidió, en qué va cada cosa y lo que sigue. */
function Detalle({ id, compra, onCambio, onCerrar }: DetalleProps) {
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const navegar = useNavigate()
  const {
    datos: q,
    error,
    recargar,
  } = useDatos<Requisicion>(`/compras/requisiciones/${id}/`, 'No se encontró esta solicitud.')
  /** «descartar», o la orden de la que se confirma lo que llegó. */
  const [haciendo, setHaciendo] = useState<'descartar' | number | null>(null)
  const [motivo, setMotivo] = useState('')
  const [falla, setFalla] = useState('')
  const [ocupado, setOcupado] = useState(false)

  function listo(texto: string) {
    avisar(texto)
    setHaciendo(null)
    recargar()
    onCambio()
  }

  async function descartar() {
    setOcupado(true)
    setFalla('')
    try {
      await api.post(`/compras/requisiciones/${id}/descartar/`, { motivo })
      listo('Se anotó que ya no se va a comprar.')
    } catch (e) {
      setFalla(primerMensaje(e))
      recargar() // quizá alguien más la movió
    } finally {
      setOcupado(false)
    }
  }

  const pendientes = q?.renglones.filter((r) => r.situacion === 'por_atender') ?? []
  const mia = q?.creada_por === perfil?.username
  const confirma = mia || perfil?.es_admin || perfil?.permisos?.autoriza_compras
  const enCamino =
    q?.renglones.flatMap((r) =>
      confirma && r.comprado && ['pedida', 'parcial'].includes(r.situacion) ? [r.comprado] : [],
    ) ?? []
  const porConfirmar = enCamino.filter(
    (c, i) => enCamino.findIndex((x) => x.orden === c.orden) === i,
  )
  return (
    <Panel titulo={q ? `Solicitud ${q.folio}` : 'Solicitud de compra'} onCerrar={onCerrar}>
      {error && <p className="error">{error}</p>}
      {q && (
        <>
          <p>
            <Etiqueta de={q.situacion} />
          </p>
          <dl className="datos">
            <dt>Para qué</dt>
            <dd>{q.motivo}</dd>
            <dt>Quién pidió</dt>
            <dd>
              {q.creada_por}, {conHora(q.creada)}
            </dd>
          </dl>
          <ul className="caminos" aria-label="Lo que se pidió">
            {q.renglones.map((r) => (
              <Camino key={r.id} de={r} compra={compra} />
            ))}
          </ul>
          <p className="acciones">
            {compra && pendientes.length > 0 && (
              <button
                className="btn"
                onClick={() => void navegar('/compras/nueva', { state: { pedidos: pendientes } })}
              >
                Hacer la orden
              </button>
            )}
            {porConfirmar.map((c) => (
              <button key={c.orden} className="btn" onClick={() => setHaciendo(c.orden)}>
                Confirmar lo que llegó{porConfirmar.length > 1 && ` de ${c.folio}`}
              </button>
            ))}
            {pendientes.length > 0 && (compra || mia) && (
              <button className="btn secundario" onClick={() => setHaciendo('descartar')}>
                {mia ? 'Ya no lo necesito' : 'No se va a comprar'}
              </button>
            )}
          </p>
          {porConfirmar.map(
            (c) =>
              haciendo === c.orden && (
                <ConfirmarRecepcion
                  key={c.orden}
                  folio={c.folio}
                  ruta={`/compras/requisiciones/${q.id}/recibir/`}
                  orden={c.orden}
                  renglones={enCamino.filter((r) => r.orden === c.orden)}
                  onConfirmada={listo}
                  onVolver={() => setHaciendo(null)}
                />
              ),
          )}
          {haciendo === 'descartar' && pendientes.length > 0 && (
            <form
              className="edicion"
              aria-label="Ya no se compra"
              onSubmit={(e) => {
                e.preventDefault()
                void descartar()
              }}
            >
              <Campo
                etiqueta="¿Por qué ya no se compra?"
                ayuda={`Es para lo que todavía no tiene orden: ${pendientes.map((r) => r.nombre).join(', ')}.`}
              >
                <input
                  value={motivo}
                  maxLength={300}
                  onChange={(e) => setMotivo(e.target.value)}
                  autoFocus
                  required
                />
              </Campo>
              <div className="acciones">
                <button className="btn" disabled={ocupado}>
                  Guardar
                </button>
                <button type="button" className="btn secundario" onClick={() => setHaciendo(null)}>
                  Volver
                </button>
              </div>
            </form>
          )}
          {falla && (
            <p className="error" role="alert">
              {falla}
            </p>
          )}
        </>
      )}
    </Panel>
  )
}

function Camino({ de: r, compra }: { de: Requerido; compra: boolean }) {
  const [texto, contactos] = CAMINO[r.situacion]
  const c = r.comprado
  const incompleto = c && r.situacion === 'recibida' && Number(c.recibido) < Number(c.cantidad)
  return (
    <li>
      <strong>{r.nombre}</strong>
      <span className="sub">{cuanto(r.cantidad, r.unidad)}</span>
      <CircuitoCorto contactos={contactos} />
      <span>{incompleto ? 'Se cerró sin que llegara todo' : texto}</span>
      {c && (
        <span className="sub">
          {compra ? <Link to={`/compras/${c.orden}`}>{c.folio}</Link> : c.folio}, {c.proveedor}:{' '}
          {cuanto(c.cantidad, c.unidad)} de {c.nombre}
          {Number(c.recibido) > 0 && `. Llegó ${cantidad(c.recibido)} de ${cantidad(c.cantidad)}`}
        </span>
      )}
      {!c && r.motivo && r.descartado && (
        <span className="sub">
          {r.motivo}. {r.descarto}, {conHora(r.descartado)}
        </span>
      )}
    </li>
  )
}

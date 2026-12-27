import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import { CUENTA_ORDEN, MEDIO_PEDIDO, SITUACION_ORDEN } from '../api/types'
import type {
  Comprado,
  OrdenDeCompra,
  Pagina,
  Producto,
  Proveedor,
  Requerido,
  SituacionOrden,
} from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import { Circuito, CircuitoCorto } from '../components/Circuito'
import type { Contacto, Paso } from '../components/Circuito'
import ConfirmarRecepcion from '../components/ConfirmarRecepcion'
import FacturaYPago from '../components/FacturaYPago'
import { Cara } from '../components/FotosTicket'
import MarcarPedida from '../components/MarcarPedida'
import Paginacion from '../components/Paginacion'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, MarcoDeFormulario } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import { conHora, haceCuanto, soloDia } from '../utils/fecha'
import { cantidad, cuanto, pesos } from '../utils/pesos'
import { sinAcentos } from '../utils/texto'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }
const FILTROS = [
  ['por_autorizar', 'Por autorizar'],
  ['por_pedir', 'Por pedir'],
  ['por_recibir', 'Por recibir'],
  ['sin_factura', 'Sin factura'],
  ['sin_vigencia', 'Sin vigencia'],
  ['por_pagar', 'Por pagar'],
  ['sin_complemento', 'Sin complemento'],
  ['pagada', 'Pagadas'],
  ['cancelada', 'Canceladas'],
  ['', 'Todas'],
] as const

/** Hecha, autorizada, pedida y recibida; la lámpara prende cuando además está pagada. */
const CONTACTOS: Record<SituacionOrden, Contacto[]> = {
  por_autorizar: ['cerrado', 'abierto', 'apagado', 'apagado'],
  autorizada: ['cerrado', 'cerrado', 'abierto', 'apagado'],
  pedida: ['cerrado', 'cerrado', 'cerrado', 'abierto'],
  parcial: ['cerrado', 'cerrado', 'cerrado', 'abierto'],
  recibida: ['cerrado', 'cerrado', 'cerrado', 'cerrado'],
  cancelada: ['cerrado', 'fundido', 'apagado', 'apagado'],
}
const COLOR: Record<SituacionOrden, string> = {
  por_autorizar: 'pendiente',
  autorizada: 'beca',
  pedida: 'beca',
  parcial: 'pendiente',
  recibida: 'pagado',
  cancelada: 'cancelado',
}

/** Cómo va la compra y, cuando ya toca, cómo va su pago. */
const Situacion = ({ de: o }: { de: OrdenDeCompra }) => (
  <>
    <span className={`etiqueta ${COLOR[o.situacion]}`}>{SITUACION_ORDEN[o.situacion]}</span>{' '}
    {(o.recibida || o.cuenta !== 'sin_factura' || Number(o.pagado) > 0) && (
      <span className={`etiqueta ${o.cuenta === 'pagada' ? 'pagado' : 'pendiente'}`}>
        {CUENTA_ORDEN[o.cuenta]}
      </span>
    )}
  </>
)
const sinComplemento = (o: OrdenDeCompra) =>
  o.facturas.some((f) => f.pagos.some((p) => p.espera_complemento))
const sinVigencia = (o: OrdenDeCompra) => o.facturas.some((f) => !f.anulado && !f.verificada)
const terminada = (o: OrdenDeCompra) =>
  o.recibida !== null && o.cuenta === 'pagada' && !sinVigencia(o) && !sinComplemento(o)

function pasosDe(o: OrdenDeCompra): Paso[] {
  const quien = (usuario: string | null, fecha: string) => (
    <p className="ayuda">
      {usuario}, {fecha}
    </p>
  )
  const pasos: Paso[] = [
    {
      contacto: 'cerrado',
      titulo: 'Hecha',
      contenido: (
        <>
          {quien(o.creada_por, conHora(o.creada))}
          {o.cambiada_por && <p className="ayuda">La cambió {o.cambiada_por}</p>}
        </>
      ),
    },
  ]
  if (o.autorizada)
    pasos.push({
      contacto: 'cerrado',
      titulo: 'Autorizada',
      contenido: quien(o.autorizada_por, conHora(o.autorizada)),
    })
  else if (!o.cancelada) pasos.push({ contacto: 'abierto', titulo: 'Falta autorizarla' })
  if (o.situacion === 'autorizada')
    pasos.push({ contacto: 'abierto', titulo: 'Falta pedirla al proveedor' })
  if (o.pedida)
    pasos.push({
      contacto: 'cerrado',
      titulo: 'Pedida al proveedor',
      contenido: (
        <>
          <p>
            {o.medio && MEDIO_PEDIDO[o.medio]}
            {o.pedido_proveedor && `. Su número de pedido: ${o.pedido_proveedor}`}
          </p>
          {quien(o.pedida_por, soloDia(o.pedida))}
        </>
      ),
    })
  if (o.cancelada)
    pasos.push({
      contacto: 'fundido',
      titulo: 'Cancelada',
      contenido: (
        <>
          <p className="texto-libre">{o.motivo}</p>
          {quien(o.cancelada_por, conHora(o.cancelada))}
        </>
      ),
    })
  for (const r of o.recepciones)
    pasos.push({
      contacto: 'cerrado',
      titulo: `Entrega del ${soloDia(r.fecha)}${r.remision && `, remisión ${r.remision}`}`,
      contenido: (
        <>
          {r.recibidos.map((x) => (
            <p key={x.nombre}>
              {cuanto(x.cantidad, x.unidad)} de {x.nombre}
            </p>
          ))}
          {r.notas && <p className="texto-libre">{r.notas}</p>}
          <p className="ayuda">
            Recibió {r.recibio}, {conHora(r.creada)}
          </p>
          {r.fotos.length > 0 && (
            <div className="caras">
              {r.fotos.map((foto, i) => (
                <Cara
                  key={foto}
                  ruta={`/compras/ordenes/${o.id}/fotos/${foto}/`}
                  nombre={`Foto ${i + 1} de la entrega`}
                />
              ))}
            </div>
          )}
        </>
      ),
    })
  if (o.situacion === 'pedida') pasos.push({ contacto: 'abierto', titulo: 'Falta que llegue' })
  if (o.situacion === 'parcial') pasos.push({ contacto: 'abierto', titulo: 'Falta lo demás' })
  const completa = o.renglones.every((r) => Number(r.recibido) === Number(r.cantidad))
  if (o.recibida)
    pasos.push({
      contacto: 'cerrado',
      titulo: completa ? 'Recibida completa' : 'Cerrada: no llegó todo',
    })
  if (o.cuenta !== 'sin_factura') pasos.push({ contacto: 'cerrado', titulo: 'Facturada' })
  else if (Number(o.pagado) > 0)
    pasos.push({ contacto: 'abierto', titulo: 'Ya se pagó y falta su factura' })
  else if (o.recibida) pasos.push({ contacto: 'abierto', titulo: 'Falta su factura' })
  if (sinVigencia(o))
    pasos.push({ contacto: 'abierto', titulo: 'Falta el comprobante de vigencia de la factura' })
  const debe = o.facturas.reduce(
    (van, f) => van + (f.anulado ? 0 : Math.max(Number(f.saldo), 0)),
    0,
  )
  if (debe > 0) pasos.push({ contacto: 'abierto', titulo: `Falta pagar ${pesos(debe)}` })
  if (sinComplemento(o))
    pasos.push({ contacto: 'abierto', titulo: 'Falta el complemento de pago del proveedor' })
  return [...pasos, { contacto: terminada(o) ? 'cerrado' : 'apagado', titulo: 'Recibida y pagada' }]
}

/** Órdenes de compra; `/compras/nueva` y `/compras/:id` abren su panel. */
export default function Compras() {
  const { id } = useParams()
  const navegar = useNavigate()
  const avisar = useAvisar()
  const [params] = useSearchParams()
  const [estado, setEstado] = useState(params.get('estado') ?? 'por_autorizar')
  const [busqueda, setBusqueda] = useState('')
  const [pagina, setPagina] = useState(1)
  const { datos, error, recargar } = useDatos<Pagina<OrdenDeCompra>>(
    `/compras/ordenes/?estado=${estado}&q=${encodeURIComponent(busqueda.trim())}&page=${pagina}`,
    'No se pudieron cargar las órdenes de compra.',
    60_000,
  )
  const cerrar = () => void navegar('/compras')

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Órdenes de compra</h1>
        <Link className="btn" to="/compras/nueva">
          Nueva orden
        </Link>
      </div>
      <p className="ayuda">
        La orden sale de una <Link to="/requisiciones">solicitud de compra</Link> o se hace aquí. La
        autoriza una sola persona, y eso vale para pedirla y para pagarla. Al llegar se confirma
        cuánto se recibió, y se guardan su factura y su pago.
      </p>
      <div className="herramientas">
        <input
          type="search"
          placeholder="Folio, factura, proveedor o producto"
          aria-label="Buscar órdenes"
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
            {datos.results.map((o) => (
              <li key={o.id}>
                <Link to={`/compras/${o.id}`}>{o.proveedor.nombre}</Link>
                <span>{haceCuanto(o.creada)}</span>
                <span className="entero">
                  {o.renglones[0].nombre}
                  {o.renglones.length > 1 && ` y ${o.renglones.length - 1} más`}, {pesos(o.total)}
                </span>
                <CircuitoCorto
                  contactos={[...CONTACTOS[o.situacion], terminada(o) ? 'cerrado' : 'apagado']}
                />
                <span>
                  <Situacion de={o} />
                </span>
                <span className="ayuda">{o.folio}</span>
              </li>
            ))}
          </ul>
          {datos.results.length === 0 && (
            <div className="vacio">
              <p>
                {busqueda.trim()
                  ? 'Ninguna orden coincide. Prueba también en «Todas».'
                  : 'No hay órdenes en esta lista.'}
              </p>
            </div>
          )}
          <Paginacion pagina={pagina} total={datos.count} onCambio={setPagina} />
        </>
      )}
      {id === 'nueva' && (
        <FormOrden
          onGuardada={(o) => {
            avisar(`Quedó hecha la orden ${o.folio}. Falta autorizarla.`)
            recargar()
            void navegar(`/compras/${o.id}`)
          }}
          onCancelar={cerrar}
        />
      )}
      {id && id !== 'nueva' && <Orden key={id} id={id} onCambio={recargar} onCerrar={cerrar} />}
    </>
  )
}

const RENGLON = {
  requerido: null as number | null,
  nombre: '',
  numero: '',
  numero_proveedor: '',
  unidad: '',
  cantidad: '1',
  costo: '',
}
type RenglonEscrito = typeof RENGLON

/** Lo que ya se sabe de algo: del catálogo, y de la última vez que se le compró a ese proveedor. */
function loConocido(nombre: string, catalogo?: Producto[], comprados?: Comprado[] | null) {
  const p = catalogo?.find((c) => sinAcentos(c.nombre) === sinAcentos(nombre.trim()))
  const antes = p && comprados?.find((c) => c.producto === p.id)
  return {
    numero: p?.numero ?? '',
    unidad: p?.unidad ?? '',
    numero_proveedor: antes?.numero_proveedor ?? '',
    costo: antes?.costo ?? '',
  }
}
const LLENADOS = ['numero', 'unidad', 'numero_proveedor', 'costo'] as const

interface FormOrdenProps {
  /** La que se cambia; sin ella, es nueva. */
  orden?: OrdenDeCompra
  onGuardada: (orden: OrdenDeCompra) => void
  onCancelar: () => void
}

function FormOrden({ orden, onGuardada, onCancelar }: FormOrdenProps) {
  const productos = useDatos<Producto[]>(
    '/compras/productos/',
    'No se pudo cargar la lista de productos.',
  )
  // Lo que falta comprar de una solicitud, si la orden se hace desde ella.
  const pedidos = (useLocation().state as { pedidos?: Requerido[] } | null)?.pedidos
  const [proveedor, setProveedor] = useState(orden?.proveedor.nombre ?? '')
  const [renglones, setRenglones] = useState(
    () =>
      (orden?.renglones ?? pedidos)?.map((r): RenglonEscrito => {
        const { nombre, unidad } = r
        const pedido = { ...RENGLON, requerido: r.id, nombre, unidad }
        return { ...('costo' in r ? r : pedido), cantidad: String(Number(r.cantidad)) }
      }) ?? [RENGLON],
  )
  const [iva, setIva] = useState(String(orden?.iva ?? 16))
  const [notas, setNotas] = useState(orden?.notas ?? '')
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)
  const registrados = useDatos<Pagina<Proveedor>>(
    proveedor.trim() ? `/compras/proveedores/?q=${encodeURIComponent(proveedor.trim())}` : null,
    'No se pudieron buscar los proveedores.',
  )
  const escrito = registrados.datos?.results.find(
    (p) => sinAcentos(p.nombre) === sinAcentos(proveedor.trim()),
  )
  const comprados = useDatos<Comprado[]>(
    escrito ? `/compras/proveedores/${escrito.id}/productos/` : null,
    'No se pudo ver lo que ya se le ha comprado.',
  )
  const seCompran = productos.datos?.filter((p) => p.se_compra)
  const suyos = escrito && !comprados.enCurso ? comprados.datos : null
  const subtotal = renglones.reduce((suma, r) => suma + Number(r.cantidad) * Number(r.costo), 0)

  const poner = (n: number, cambio: Partial<RenglonEscrito>) =>
    setRenglones(renglones.map((r, i) => (i === n ? { ...r, ...cambio } : r)))

  // Con otro proveedor cambian su número y su costo, menos lo que ya se escribió a mano.
  const sabido = useRef<Parameters<typeof loConocido>[2]>(null)
  const catalogo = useRef<Producto[]>(undefined)
  useEffect(() => {
    const antes = [catalogo.current, sabido.current] as const
    catalogo.current = productos.datos?.filter((p) => p.se_compra)
    sabido.current = suyos
    setRenglones((todos) =>
      todos.map((r) => {
        const viejo = loConocido(r.nombre, ...antes)
        const nuevo = loConocido(r.nombre, catalogo.current, suyos)
        const cambia = LLENADOS.filter((c) => r[c] === viejo[c] && nuevo[c] !== viejo[c])
        return cambia.reduce((fila, c) => ({ ...fila, [c]: nuevo[c] }), r)
      }),
    )
  }, [productos.datos, suyos])

  /** Al elegir algo conocido se llena lo demás; si deja de serlo, se quita lo que se había llenado. */
  function ponerNombre(n: number, nombre: string) {
    const nuevo = { ...renglones[n], nombre }
    const antes = loConocido(renglones[n].nombre, seCompran, suyos)
    const ahora = loConocido(nombre, seCompran, suyos)
    for (const campo of LLENADOS)
      if (ahora[campo] || nuevo[campo] === antes[campo]) nuevo[campo] = ahora[campo]
    poner(n, nuevo)
  }

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    const cuerpo = {
      proveedor,
      renglones,
      iva: Number(iva),
      notas,
    }
    try {
      onGuardada(
        orden
          ? await api.patch<OrdenDeCompra>(`/compras/ordenes/${orden.id}/`, cuerpo)
          : await api.post<OrdenDeCompra>('/compras/ordenes/', cuerpo),
      )
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={orden ? `Cambiar ${orden.folio}` : 'Nueva orden de compra'}
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general || productos.error}
    >
      <Campo
        etiqueta="Proveedor"
        ayuda="Se registra la primera vez; después, elígelo de la lista."
        error={errores.campos.proveedor}
      >
        <input
          value={proveedor}
          maxLength={200}
          list="proveedores"
          autoComplete="off"
          onChange={(e) => setProveedor(e.target.value)}
          required
        />
      </Campo>
      <datalist id="proveedores">
        {registrados.datos?.results.map((p) => (
          <option key={p.id} value={p.nombre} />
        ))}
      </datalist>
      <datalist id="productos">
        {seCompran?.map((p) => (
          <option key={p.id} value={p.nombre}>
            {p.numero}
          </option>
        ))}
      </datalist>
      {renglones.map((r, n) => (
        <div key={n} className="renglon con-numeros" role="group" aria-label={`Producto ${n + 1}`}>
          <Campo etiqueta="Producto o servicio">
            <input
              value={r.nombre}
              maxLength={120}
              list="productos"
              autoComplete="off"
              onChange={(e) => ponerNombre(n, e.target.value)}
              required
            />
          </Campo>
          <Campo etiqueta="N.º de parte nuestro">
            <input
              value={r.numero}
              maxLength={40}
              placeholder="Opcional"
              autoComplete="off"
              // El del catálogo lo cambia el administrador, en Productos y servicios.
              readOnly={Boolean(loConocido(r.nombre, seCompran).numero)}
              onChange={(e) => poner(n, { numero: e.target.value })}
            />
          </Campo>
          <Campo etiqueta="N.º del proveedor">
            <input
              value={r.numero_proveedor}
              maxLength={40}
              placeholder="Opcional"
              autoComplete="off"
              onChange={(e) => poner(n, { numero_proveedor: e.target.value })}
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
          <Campo etiqueta="Costo sin IVA">
            <input
              type="number"
              min="0.01"
              max="99999999.99"
              step="0.01"
              value={r.costo}
              onChange={(e) => poner(n, { costo: e.target.value })}
              required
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
        <strong aria-live="polite">
          Total con IVA: {pesos(String(subtotal * (1 + Number(iva) / 100)))}
        </strong>
      </div>
      <Campo etiqueta="IVA" error={errores.campos.iva}>
        <select value={iva} onChange={(e) => setIva(e.target.value)}>
          <option value="16">16 %</option>
          <option value="8">8 %</option>
          <option value="0">Sin IVA</option>
        </select>
      </Campo>
      <Campo
        etiqueta="Notas (opcional)"
        ayuda="Salen en la hoja del proveedor: dónde entregar, cuándo hace falta."
        error={errores.campos.notas}
      >
        <input value={notas} maxLength={500} onChange={(e) => setNotas(e.target.value)} />
      </Campo>
    </MarcoDeFormulario>
  )
}

interface OrdenProps {
  id: string
  onCambio: () => void
  onCerrar: () => void
}

/** La orden con su recorrido y lo que sigue. */
function Orden({ id, onCambio, onCerrar }: OrdenProps) {
  const { perfil } = useAuth()
  const autoriza = perfil?.es_admin || perfil?.permisos?.autoriza_compras === true
  const avisar = useAvisar()
  const {
    datos: o,
    error,
    recargar,
  } = useDatos<OrdenDeCompra>(`/compras/ordenes/${id}/`, 'No se encontró esta orden.')
  const [haciendo, setHaciendo] = useState<'cambiar' | 'cancelar' | 'pedir' | 'recibir' | null>(
    null,
  )
  const [motivo, setMotivo] = useState('')
  const [falla, setFalla] = useState('')
  const [ocupado, setOcupado] = useState(false)

  function listo(texto: string) {
    avisar(texto)
    setHaciendo(null)
    recargar()
    onCambio()
  }

  async function mover(accion: string, cuerpo: object, texto: string) {
    setOcupado(true)
    setFalla('')
    try {
      await api.post(`/compras/ordenes/${id}/${accion}/`, cuerpo)
      listo(texto)
    } catch (e) {
      setFalla(primerMensaje(e))
      recargar() // quizá alguien más la movió
    } finally {
      setOcupado(false)
    }
  }

  if (o && haciendo === 'cambiar')
    return (
      <FormOrden
        orden={o}
        onGuardada={({ folio }) => listo(`Se guardaron los cambios de ${folio}.`)}
        onCancelar={() => setHaciendo(null)}
      />
    )
  const pendiente = o?.situacion === 'por_autorizar'
  const sinLlegar = o?.situacion === 'autorizada' || o?.situacion === 'pedida'
  const cancelable =
    pendiente || (sinLlegar && autoriza && o.cuenta === 'sin_factura' && Number(o.pagado) === 0)
  const suya =
    !perfil?.es_admin &&
    (o?.creada_por === perfil?.username ||
      o?.cambiada_por === perfil?.username ||
      o?.renglones.some((r) => r.pedido?.pidio === perfil?.username))
  const faltan = o?.renglones.filter((r) => Number(r.recibido) < Number(r.cantidad)) ?? []
  // Lo que alguien pidió lo confirma esa persona; si no está, quien autoriza.
  const meToca = faltan.filter((r) => autoriza || !r.pedido || r.pedido.pidio === perfil?.username)
  const deOtros = [
    ...new Set(faltan.filter((r) => !meToca.includes(r)).map((r) => r.pedido?.pidio)),
  ]
  const enCamino = o?.situacion === 'pedida' || o?.situacion === 'parcial'
  const porRecibir = enCamino && (meToca.length > 0 || o.situacion === 'parcial')
  return (
    <Panel titulo={o ? `${o.folio} ${o.proveedor.nombre}` : 'Orden de compra'} onCerrar={onCerrar}>
      {error && <p className="error">{error}</p>}
      {o && (
        <>
          <p>
            <Situacion de={o} />
          </p>
          <dl className="datos">
            <dt>Qué se pide</dt>
            <dd>
              <ul className="renglones">
                {o.renglones.map((r) => (
                  <li key={r.id}>
                    {r.nombre}
                    <span className="sub">
                      {cuanto(r.cantidad, r.unidad)} × {pesos(r.costo)} = {pesos(r.importe)}
                    </span>
                    {r.numero && <span className="sub">N.º nuestro: {r.numero}</span>}
                    {r.numero_proveedor && (
                      <span className="sub">N.º del proveedor: {r.numero_proveedor}</span>
                    )}
                    {r.pedido && (
                      <span className="sub">
                        <Link to={`/requisiciones/${r.pedido.id}`}>{r.pedido.folio}</Link>, lo pidió{' '}
                        {r.pedido.pidio}: {r.pedido.motivo}
                      </span>
                    )}
                    {o.recepciones.length > 0 && (
                      <span className="sub">
                        Llegó {cantidad(r.recibido)} de {cantidad(r.cantidad)}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </dd>
            <dt>Subtotal</dt>
            <dd>{pesos(o.subtotal)}</dd>
            <dt>IVA</dt>
            <dd>{o.iva ? `${pesos(o.monto_iva)} (${o.iva} %)` : 'Sin IVA'}</dd>
            <dt>Total</dt>
            <dd>
              <strong>{pesos(o.total)}</strong>
            </dd>
          </dl>
          {o.notas && <p className="texto-libre">{o.notas}</p>}
          <p className="acciones">
            {pendiente && autoriza && !suya && (
              <button
                className="btn"
                disabled={ocupado}
                onClick={() =>
                  void mover(
                    'autorizar',
                    { cambiada: o.cambiada },
                    `Quedó autorizada ${o.folio}. Ya se puede pedir y pagar.`,
                  )
                }
              >
                Autorizar
              </button>
            )}
            {o.situacion === 'autorizada' && (
              <button className="btn" onClick={() => setHaciendo('pedir')}>
                Marcar como pedida
              </button>
            )}
            {porRecibir && (
              <button className="btn" onClick={() => setHaciendo('recibir')}>
                {meToca.length > 0 ? 'Confirmar recepción' : 'No va a llegar lo demás'}
              </button>
            )}
            {o.autorizada && !o.cancelada && (
              <button
                className="btn secundario"
                onClick={() => {
                  setFalla('')
                  abrirArchivo(`/compras/ordenes/${o.id}/pdf/`).catch((e) =>
                    setFalla(mensajeDePdf(e)),
                  )
                }}
              >
                Hoja para el proveedor
              </button>
            )}
            {o.situacion === 'pedida' && (
              <button className="btn secundario" onClick={() => setHaciendo('pedir')}>
                Cambiar datos del pedido
              </button>
            )}
            {pendiente && (
              <button className="btn secundario" onClick={() => setHaciendo('cambiar')}>
                Cambiar
              </button>
            )}
            {cancelable && (
              <button className="btn secundario" onClick={() => setHaciendo('cancelar')}>
                Cancelar la orden
              </button>
            )}
            {o.recepciones.length > 0 && autoriza && (
              <button
                className="btn secundario"
                disabled={ocupado}
                onClick={() => {
                  if (
                    window.confirm(
                      '¿Quitar la última recepción? Sirve si se anotó mal. Sus fotos también se quitan.',
                    )
                  )
                    void mover('deshacer', {}, `Se quitó la última recepción de ${o.folio}.`)
                }}
              >
                Quitar la última recepción
              </button>
            )}
          </p>
          {pendiente && !autoriza && (
            <p className="ayuda">Falta que la autorice alguien con ese permiso.</p>
          )}
          {pendiente && autoriza && !suya && (
            <p className="ayuda">
              Con esto se puede pedir y pagar, hasta {pesos(o.total)}. No se vuelve a autorizar.
            </p>
          )}
          {pendiente && autoriza && suya && (
            <p className="ayuda">
              Tú la hiciste, la cambiaste o la pediste: la autoriza otra persona con ese permiso, o
              el administrador.
            </p>
          )}
          {enCamino && deOtros.length > 0 && (
            <p className="ayuda">
              Lo que se pidió lo confirma quien lo pidió: {deOtros.join(', ')}.
            </p>
          )}
          {haciendo === 'pedir' && sinLlegar && (
            <MarcarPedida orden={o} onGuardada={listo} onVolver={() => setHaciendo(null)} />
          )}
          {haciendo === 'recibir' && porRecibir && (
            <ConfirmarRecepcion
              folio={o.folio}
              ruta={`/compras/ordenes/${o.id}/recibir/`}
              renglones={meToca}
              cierra
              faltaMas={deOtros.length > 0}
              onConfirmada={listo}
              onVolver={() => setHaciendo(null)}
            />
          )}
          {haciendo === 'cancelar' && cancelable && (
            <form
              className="edicion"
              aria-label="Cancelar la orden"
              onSubmit={(e) => {
                e.preventDefault()
                void mover('cancelar', { motivo }, `Se canceló ${o.folio}.`)
              }}
            >
              <Campo etiqueta="¿Por qué se cancela?">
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
                  Cancelar la orden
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
          {o.autorizada && !o.cancelada && (
            <FacturaYPago
              orden={o}
              paga={perfil?.es_admin || perfil?.permisos?.maneja_compras === true}
              onCambio={listo}
            />
          )}
          <Circuito pasos={pasosDe(o)} />
        </>
      )}
    </Panel>
  )
}

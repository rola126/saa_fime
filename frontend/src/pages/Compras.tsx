import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import { SITUACION_ORDEN } from '../api/types'
import type { OrdenDeCompra, Pagina, Producto, Proveedor, SituacionOrden } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import { Circuito, CircuitoCorto } from '../components/Circuito'
import type { Contacto, Paso } from '../components/Circuito'
import Paginacion from '../components/Paginacion'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, MarcoDeFormulario } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import { comoCampo, conHora, haceCuanto, soloDia } from '../utils/fecha'
import { pesos } from '../utils/pesos'
import { sinAcentos } from '../utils/texto'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }
const FILTROS = [
  ['por_autorizar', 'Por autorizar'],
  ['autorizada', 'Por recibir'],
  ['recibida', 'Recibidas'],
  ['cancelada', 'Canceladas'],
  ['', 'Todas'],
] as const

/** Hecha, autorizada y la lámpara, que prende cuando llega lo que se pidió. */
const CONTACTOS: Record<SituacionOrden, Contacto[]> = {
  por_autorizar: ['cerrado', 'abierto', 'apagado'],
  autorizada: ['cerrado', 'cerrado', 'apagado'],
  recibida: ['cerrado', 'cerrado', 'cerrado'],
  cancelada: ['cerrado', 'fundido', 'apagado'],
}
const COLOR: Record<SituacionOrden, string> = {
  por_autorizar: 'pendiente',
  autorizada: 'beca',
  recibida: 'pagado',
  cancelada: 'cancelado',
}

const Situacion = ({ de }: { de: SituacionOrden }) => (
  <span className={`etiqueta ${COLOR[de]}`}>{SITUACION_ORDEN[de]}</span>
)

/** «3» o «2.5», sin los ceros con que lo manda la API. */
const cantidad = (texto: string) => Number(texto).toLocaleString('es-MX')

function pasosDe(o: OrdenDeCompra): Paso[] {
  const quien = (usuario: string | null, fecha: string) => (
    <p className="ayuda">
      {usuario}, {fecha}
    </p>
  )
  const pasos: Paso[] = [
    { contacto: 'cerrado', titulo: 'Hecha', contenido: quien(o.creada_por, conHora(o.creada)) },
  ]
  if (o.autorizada)
    pasos.push({
      contacto: 'cerrado',
      titulo: 'Autorizada',
      contenido: quien(o.autorizada_por, conHora(o.autorizada)),
    })
  else if (!o.cancelada) pasos.push({ contacto: 'abierto', titulo: 'Falta autorizarla' })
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
  return [
    ...pasos,
    {
      contacto: o.recibida ? 'cerrado' : 'apagado',
      titulo: 'Recibida',
      contenido: o.recibida && quien(o.recibida_por, soloDia(o.recibida)),
    },
  ]
}

/** Órdenes de compra; `/compras/nueva` y `/compras/:id` abren su panel. */
export default function Compras() {
  const { id } = useParams()
  const navegar = useNavigate()
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const [estado, setEstado] = useState<string>('por_autorizar')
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
        Se hace la orden, alguien con permiso la autoriza y sale su hoja para el proveedor. Cuando
        llega lo que se pidió, se anota aquí.
      </p>
      <div className="herramientas">
        <input
          type="search"
          placeholder="Folio, proveedor o producto"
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
                <CircuitoCorto contactos={CONTACTOS[o.situacion]} />
                <span>
                  <Situacion de={o.situacion} />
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
      {id && id !== 'nueva' && (
        <Orden
          key={id}
          id={id}
          autoriza={perfil?.es_admin || perfil?.permisos?.autoriza_compras === true}
          onCambio={recargar}
          onCerrar={cerrar}
        />
      )}
    </>
  )
}

const RENGLON = { nombre: '', unidad: '', cantidad: '1', costo: '' }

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
  const [proveedor, setProveedor] = useState(orden?.proveedor.nombre ?? '')
  const [renglones, setRenglones] = useState(
    orden?.renglones.map((r) => ({ ...RENGLON, ...r, cantidad: String(Number(r.cantidad)) })) ?? [
      RENGLON,
    ],
  )
  const [iva, setIva] = useState(String(orden?.iva ?? 16))
  const [notas, setNotas] = useState(orden?.notas ?? '')
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)
  const registrados = useDatos<Pagina<Proveedor>>(
    proveedor.trim() ? `/compras/proveedores/?q=${encodeURIComponent(proveedor.trim())}` : null,
    'No se pudieron buscar los proveedores.',
  )
  const seCompran = productos.datos?.filter((p) => p.se_compra)
  const subtotal = renglones.reduce((suma, r) => suma + Number(r.cantidad) * Number(r.costo), 0)

  const poner = (n: number, cambio: Partial<typeof RENGLON>) =>
    setRenglones(renglones.map((r, i) => (i === n ? { ...r, ...cambio } : r)))

  /** Si ya está en el catálogo, trae su unidad. */
  function ponerNombre(n: number, nombre: string) {
    const conocido = seCompran?.find((p) => sinAcentos(p.nombre) === sinAcentos(nombre.trim()))
    poner(n, { nombre, ...(conocido?.unidad && { unidad: conocido.unidad }) })
  }

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    const cuerpo = {
      proveedor,
      renglones: renglones.map(({ nombre, unidad, cantidad, costo }) => ({
        nombre,
        unidad,
        cantidad,
        costo,
      })),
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
          <option key={p.id} value={p.nombre} />
        ))}
      </datalist>
      {renglones.map((r, n) => (
        <div key={n} className="renglon" role="group" aria-label={`Producto ${n + 1}`}>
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
  autoriza: boolean
  onCambio: () => void
  onCerrar: () => void
}

/** La orden con su recorrido y lo que sigue. */
function Orden({ id, autoriza, onCambio, onCerrar }: OrdenProps) {
  const avisar = useAvisar()
  const {
    datos: o,
    error,
    recargar,
  } = useDatos<OrdenDeCompra>(`/compras/ordenes/${id}/`, 'No se encontró esta orden.')
  const [haciendo, setHaciendo] = useState<'cambiar' | 'cancelar' | 'recibir' | null>(null)
  const [fecha, setFecha] = useState(comoCampo())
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
  const cancelable = pendiente || (o?.situacion === 'autorizada' && autoriza)
  return (
    <Panel titulo={o ? `${o.folio} ${o.proveedor.nombre}` : 'Orden de compra'} onCerrar={onCerrar}>
      {error && <p className="error">{error}</p>}
      {o && (
        <>
          <p>
            <Situacion de={o.situacion} />
          </p>
          <dl className="datos">
            <dt>Qué se pide</dt>
            <dd>
              <ul className="renglones">
                {o.renglones.map((r, n) => (
                  <li key={n}>
                    {r.nombre}
                    <span className="sub">
                      {cantidad(r.cantidad)} {r.unidad} × {pesos(r.costo)} = {pesos(r.importe)}
                    </span>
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
            {pendiente && autoriza && (
              <button
                className="btn"
                disabled={ocupado}
                onClick={() =>
                  void mover(
                    'autorizar',
                    { cambiada: o.cambiada },
                    `Quedó autorizada ${o.folio}. Ya puedes mandar su hoja.`,
                  )
                }
              >
                Autorizar
              </button>
            )}
            {o.situacion === 'autorizada' && (
              <button className="btn" onClick={() => setHaciendo('recibir')}>
                Ya llegó
              </button>
            )}
            {(o.situacion === 'autorizada' || o.situacion === 'recibida') && (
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
          </p>
          {pendiente && !autoriza && (
            <p className="ayuda">Falta que la autorice alguien con ese permiso.</p>
          )}
          {haciendo && (cancelable || o.situacion === 'autorizada') && (
            <form
              className="edicion"
              aria-label={haciendo === 'recibir' ? 'Anotar que llegó' : 'Cancelar la orden'}
              onSubmit={(e) => {
                e.preventDefault()
                void (haciendo === 'recibir'
                  ? mover('recibir', { fecha }, `${o.folio}: anotado que ya llegó.`)
                  : mover('cancelar', { motivo }, `Se canceló ${o.folio}.`))
              }}
            >
              {haciendo === 'recibir' ? (
                <Campo etiqueta="Qué día llegó todo">
                  <input
                    type="date"
                    value={fecha}
                    max={comoCampo()}
                    onChange={(e) => setFecha(e.target.value)}
                    required
                  />
                </Campo>
              ) : (
                <Campo etiqueta="¿Por qué se cancela?">
                  <input
                    value={motivo}
                    maxLength={300}
                    onChange={(e) => setMotivo(e.target.value)}
                    autoFocus
                    required
                  />
                </Campo>
              )}
              <div className="acciones">
                <button className="btn" disabled={ocupado}>
                  {haciendo === 'recibir' ? 'Anotar' : 'Cancelar la orden'}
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
          <Circuito pasos={pasosDe(o)} />
        </>
      )}
    </Panel>
  )
}

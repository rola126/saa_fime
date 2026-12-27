import { useState } from 'react'
import type { ReactNode } from 'react'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { reducirPapel } from '../api/foto'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import { guardarArchivo } from '../api/reportes'
import { MEDIO_PAGO, METODO_PAGO } from '../api/types'
import type { FacturaDeCompra, MedioPago, OrdenDeCompra, PagoAProveedor } from '../api/types'
import { comoCampo, conHora, soloDia } from '../utils/fecha'
import { pesos } from '../utils/pesos'
import { Campo } from './administracion/Formulario'

/** Lo que identifica el pago en el banco, según cómo se hizo. */
const CLAVE: Record<MedioPago, string> = {
  transferencia: 'Clave de rastreo',
  cheque: 'Número de cheque',
  tarjeta: 'Número de autorización',
}
// Con «image/*» el celular ofrece la cámara.
const ARCHIVOS = 'application/pdf,image/*'

interface Props {
  orden: OrdenDeCompra
  /** Quien compra registra los pagos y anula; quien autoriza lo ve. */
  paga: boolean
  onCambio: (aviso: string) => void
}

type Haciendo =
  | { que: 'facturar' }
  | { que: 'verificar'; factura: FacturaDeCompra }
  // Sin factura: se paga antes de que la mande el proveedor.
  | { que: 'pagar'; factura?: FacturaDeCompra }
  | { que: 'complementar'; pago: number }
  | { que: 'anular'; tipo: 'factura' | 'pago'; id: number }

/** Lo que cobró el proveedor y lo que se le ha pagado, con sus papeles. */
export default function FacturaYPago({ orden: o, paga, onCambio }: Props) {
  const ruta = `/compras/ordenes/${o.id}/`
  const [haciendo, setHaciendo] = useState<Haciendo | null>(null)
  const [error, setError] = useState('')
  const volver = () => setHaciendo(null)
  const listo = (aviso: string) => {
    volver()
    onCambio(aviso)
  }
  const ver = (archivo: string) => {
    setError('')
    abrirArchivo(`${ruta}${archivo}/`).catch((e) => setError(mensajeDePdf(e)))
  }
  const bajarXml = (de: string, nombre: string) => {
    setError('')
    api
      .blob(`${ruta}${de}/xml/`)
      .then((xml) => guardarArchivo(xml, `${nombre}.xml`))
      .catch((e) => setError(primerMensaje(e)))
  }
  const anular = (tipo: 'factura' | 'pago', id: number) =>
    haciendo?.que === 'anular' &&
    haciendo.tipo === tipo &&
    haciendo.id === id && (
      <FormAnular
        tipo={tipo}
        guardar={async (motivo) => {
          await api.post(`${ruta}anular_${tipo}/`, { id, motivo })
          listo(tipo === 'factura' ? 'Se anuló la factura.' : 'Se anuló el pago.')
        }}
        onVolver={volver}
      />
    )

  const pago = (p: PagoAProveedor) => (
    <div key={p.id} role="group" aria-label={`Pago de ${pesos(p.monto)}`}>
      <p>
        Pago de {pesos(p.monto)}, {MEDIO_PAGO[p.medio].toLowerCase()} {p.clave}
      </p>
      <Anulado de={p} />
      <p className="ayuda">
        Del {soloDia(p.fecha)}. Lo registró {p.pagado_por}, {conHora(p.registrado)}
      </p>
      {!p.anulado && (
        <p className="ayuda">
          {p.en_banco
            ? `Conciliado: salió del banco el ${soloDia(p.en_banco)}.`
            : 'Sin conciliar: no se ha visto en el banco.'}
        </p>
      )}
      {p.espera_complemento && (
        <p>
          <strong>Falta su complemento de pago.</strong> El proveedor lo manda al recibirlo.
        </p>
      )}
      {p.motivo && <p className="ayuda">Se pagó antes de que llegara: {p.motivo}</p>}
      <div className="acciones">
        <button className="btn pequeno secundario" onClick={() => ver(`pagos/${p.id}`)}>
          Ver el comprobante
        </button>
        {p.espera_complemento && paga && (
          <button
            className="btn pequeno"
            onClick={() => setHaciendo({ que: 'complementar', pago: p.id })}
          >
            Guardar el complemento
          </button>
        )}
        {p.complemento && (
          <>
            <button
              className="btn pequeno secundario"
              onClick={() => ver(`pagos/${p.id}/complemento`)}
            >
              Ver el complemento
            </button>
            <button
              className="btn pequeno secundario"
              onClick={() => bajarXml(`pagos/${p.id}/complemento`, `complemento-${p.id}`)}
            >
              Bajar su XML
            </button>
          </>
        )}
        {paga && !p.anulado && !p.en_banco && (
          <button
            className="btn pequeno secundario"
            onClick={() => setHaciendo({ que: 'anular', tipo: 'pago', id: p.id })}
          >
            Anular el pago
          </button>
        )}
      </div>
      {haciendo?.que === 'complementar' && haciendo.pago === p.id && (
        <FormXml
          titulo="Guardar el complemento de pago"
          ayuda="De ahí se sabe de qué factura es y cuánto se pagó."
          guardar={async (datos) => {
            await api.postForm(`${ruta}complementar/`, datos)
            listo('Quedó guardado el complemento de pago.')
          }}
          onVolver={volver}
        />
      )}
      {anular('pago', p.id)}
    </div>
  )
  const solos = o.pagos_sin_factura
  const porLlegar = solos.some((p) => !p.anulado)

  return (
    <section className="documento-pago" aria-labelledby="titulo-cuenta">
      <h3 id="titulo-cuenta">Factura y pago</h3>
      <dl className="datos">
        <dt>Autorizado</dt>
        <dd>{pesos(o.total)}</dd>
        <dt>Lo que ha llegado vale</dt>
        <dd>{pesos(o.valor_recibido)}</dd>
        <dt>Facturado</dt>
        <dd>{pesos(o.facturado)}</dd>
        <dt>Pagado</dt>
        <dd>
          <strong>{pesos(o.pagado)}</strong>
        </dd>
      </dl>
      <ul className="caminos" aria-label="Facturas">
        {o.facturas.map((f) => (
          <li key={f.id}>
            <strong>
              Factura {f.folio}, {pesos(f.total)}
            </strong>
            <Anulado de={f} />
            <span className="sub">
              Del {soloDia(f.fecha)}. La guardó {f.guardada_por}, {conHora(f.guardada)}
            </span>
            {f.metodo && <span className="sub">{METODO_PAGO[f.metodo]}</span>}
            {f.folio_fiscal && <span className="sub">Folio fiscal {f.folio_fiscal}</span>}
            {f.verificada && (
              <span className="sub">
                Su vigencia la guardó {f.verificada_por}, {conHora(f.verificada)}
              </span>
            )}
            {!f.anulado && Number(f.saldo) > 0 && <span>Faltan por pagar {pesos(f.saldo)}</span>}
            {!f.anulado && !f.verificada && (
              <p>
                <strong>Falta su comprobante de vigencia.</strong> Conviene sacarlo antes de pagar.
              </p>
            )}
            <div className="acciones">
              {paga && !f.anulado && Number(f.saldo) > 0 && (
                <button className="btn" onClick={() => setHaciendo({ que: 'pagar', factura: f })}>
                  Registrar pago
                </button>
              )}
              <button className="btn secundario" onClick={() => ver(`facturas/${f.id}`)}>
                Ver la factura
              </button>
              {f.folio_fiscal && (
                <button
                  className="btn secundario"
                  onClick={() => bajarXml(`facturas/${f.id}`, f.folio)}
                >
                  Bajar el XML
                </button>
              )}
              {f.verificada && (
                <button className="btn secundario" onClick={() => ver(`facturas/${f.id}/vigencia`)}>
                  Ver la vigencia
                </button>
              )}
              {paga && !f.anulado && (
                <button
                  className="btn secundario"
                  onClick={() => setHaciendo({ que: 'verificar', factura: f })}
                >
                  {f.verificada ? 'Volver a verificar' : 'Verificar en el SAT'}
                </button>
              )}
              {paga && !f.anulado && f.pagos.every((p) => p.anulado || !p.complemento) && (
                <button
                  className="btn secundario"
                  onClick={() => setHaciendo({ que: 'anular', tipo: 'factura', id: f.id })}
                >
                  Anular la factura
                </button>
              )}
            </div>
            {anular('factura', f.id)}
            {haciendo?.que === 'verificar' && haciendo.factura.id === f.id && (
              <FormVigencia
                factura={f}
                guardar={async (datos) => {
                  await api.postForm(`${ruta}verificar/`, datos)
                  listo(`Quedó guardada la vigencia de la factura ${f.folio}.`)
                }}
                onVolver={volver}
              />
            )}
            {haciendo?.que === 'pagar' && haciendo.factura?.id === f.id && (
              <FormPago
                orden={o}
                factura={f}
                guardar={async (datos) => {
                  await api.postForm(`${ruta}pagar/`, datos)
                  listo(`Quedó registrado el pago de la factura ${f.folio}.`)
                }}
                onVolver={volver}
              />
            )}
            {f.pagos.map(pago)}
          </li>
        ))}
        {solos.length > 0 && (
          <li>
            <strong>Pagado sin factura</strong>
            {porLlegar && (
              <p>
                <strong>Falta su factura.</strong> Al guardarla se liga sola con lo pagado.
              </p>
            )}
            {solos.map(pago)}
          </li>
        )}
      </ul>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {haciendo?.que === 'facturar' ? (
        <FormXml
          titulo="Guardar la factura del proveedor"
          ayuda="De ahí se toman el folio, la fecha, el total y si es de contado."
          guardar={async (datos) => {
            const { facturas } = await api.postForm<OrdenDeCompra>(`${ruta}facturar/`, datos)
            const { folio, total, pagos } = facturas[facturas.length - 1]
            const sigue = pagos.length ? 'Se ligó con lo que ya se pagó.' : 'Falta su pago.'
            listo(`Quedó guardada la factura ${folio}, de ${pesos(total)}. ${sigue}`)
          }}
          onVolver={volver}
        />
      ) : haciendo?.que === 'pagar' && !haciendo.factura ? (
        <FormPago
          orden={o}
          guardar={async (datos) => {
            await api.postForm(`${ruta}pagar/`, datos)
            listo('Quedó registrado el pago. Falta su factura.')
          }}
          onVolver={volver}
        />
      ) : (
        <div className="acciones">
          <button
            className={o.cuenta === 'sin_factura' ? 'btn' : 'btn secundario'}
            onClick={() => setHaciendo({ que: 'facturar' })}
          >
            {o.facturas.some((f) => !f.anulado) ? 'Guardar otra factura' : 'Guardar la factura'}
          </button>
          {/* Un peso de holgura, como en el servidor. */}
          {paga && Number(o.por_facturar) > 1 && (
            <button className="btn secundario" onClick={() => setHaciendo({ que: 'pagar' })}>
              Pagar antes de la factura
            </button>
          )}
        </div>
      )}
    </section>
  )
}

const Anulado = ({ de }: { de: FacturaDeCompra | PagoAProveedor }) =>
  de.anulado && (
    <p>
      <span className="etiqueta cancelado">Anulado</span> {de.motivo_anulacion}. {de.anulado_por},{' '}
      {conHora(de.anulado)}
    </p>
  )

interface MarcoProps {
  titulo: string
  boton: string
  guardar: () => Promise<void>
  onVolver: () => void
  children: (campos: ErroresDeFormulario['campos']) => ReactNode
}

function Marco({ titulo, boton, guardar, onVolver, children }: MarcoProps) {
  const [errores, setErrores] = useState<ErroresDeFormulario>({ general: '', campos: {} })
  const [guardando, setGuardando] = useState(false)
  return (
    <form
      className="edicion"
      aria-label={titulo}
      onSubmit={(e) => {
        e.preventDefault()
        setGuardando(true)
        guardar().catch((falla) => {
          setErrores(erroresDeFormulario(falla))
          setGuardando(false)
        })
      }}
    >
      <h4>{titulo}</h4>
      <div className="edicion-campos">{children(errores.campos)}</div>
      {errores.general && (
        <p className="error" role="alert">
          {errores.general}
        </p>
      )}
      <div className="acciones">
        <button className="btn" disabled={guardando}>
          {guardando ? 'Guardando…' : boton}
        </button>
        <button type="button" className="btn secundario" onClick={onVolver}>
          Volver
        </button>
      </div>
    </form>
  )
}

async function comoFormulario(datos: Record<string, string>, archivo?: File) {
  const formulario = new FormData()
  for (const [campo, valor] of Object.entries(datos)) formulario.append(campo, valor)
  if (archivo) formulario.append('archivo', await reducirPapel(archivo))
  return formulario
}

interface FormProps {
  orden: OrdenDeCompra
  guardar: (datos: FormData) => Promise<void>
  onVolver: () => void
}

type FormXmlProps = Omit<FormProps, 'orden'> & { titulo: string; ayuda: string }

/** Los datos salen del XML: no hay nada que copiar. */
function FormXml({ titulo, ayuda, guardar, onVolver }: FormXmlProps) {
  const [archivo, setArchivo] = useState<File>()
  const [xml, setXml] = useState<File>()
  return (
    <Marco
      titulo={titulo}
      boton="Guardar"
      guardar={async () => {
        const formulario = await comoFormulario({}, archivo)
        if (xml) formulario.append('xml', xml)
        await guardar(formulario)
      }}
      onVolver={onVolver}
    >
      {(errores) => (
        <>
          <Campo etiqueta="El XML" ayuda={ayuda} error={errores.xml}>
            <input
              type="file"
              accept=".xml,text/xml,application/xml"
              onChange={(e) => setXml(e.target.files?.[0])}
              autoFocus
              required
            />
          </Campo>
          <Campo etiqueta="El PDF" error={errores.archivo}>
            <input
              type="file"
              accept="application/pdf"
              onChange={(e) => setArchivo(e.target.files?.[0])}
              required
            />
          </Campo>
        </>
      )}
    </Marco>
  )
}

type FormVigenciaProps = Omit<FormProps, 'orden'> & { factura: FacturaDeCompra }

/** El SAT pide copiar un código de una imagen: por eso lo hace una persona. */
function FormVigencia({ factura, guardar, onVolver }: FormVigenciaProps) {
  const [archivo, setArchivo] = useState<File>()
  return (
    <Marco
      titulo={`Verificar la factura ${factura.folio} en el SAT`}
      boton="Guardar"
      guardar={async () => guardar(await comoFormulario({ factura: String(factura.id) }, archivo))}
      onVolver={onVolver}
    >
      {(errores) => (
        <>
          <p>
            Abre la página del SAT: ya lleva los datos de la factura. Copia el código que te pide e
            imprime el resultado como PDF. Si dice <strong>Cancelado</strong>, no la pagues: anúlala
            y pide otra al proveedor.
          </p>
          <a
            className="btn secundario"
            href={factura.enlace_sat || 'https://verificacfdi.facturaelectronica.sat.gob.mx/'}
            target="_blank"
            rel="noreferrer"
          >
            Abrir la página del SAT
          </a>
          <Campo
            etiqueta="El comprobante de vigencia"
            ayuda="El PDF, o una foto."
            error={errores.archivo}
          >
            <input
              type="file"
              accept={ARCHIVOS}
              onChange={(e) => setArchivo(e.target.files?.[0])}
              required
            />
          </Campo>
        </>
      )}
    </Marco>
  )
}

function FormPago({
  orden: o,
  factura,
  guardar,
  onVolver,
}: FormProps & { factura?: FacturaDeCompra }) {
  const [datos, setDatos] = useState({
    fecha: comoCampo(),
    monto: factura ? factura.saldo : o.por_facturar,
    medio: 'transferencia' as MedioPago,
    clave: '',
    motivo: '',
  })
  const [archivo, setArchivo] = useState<File>()
  const poner = (cambio: Partial<typeof datos>) => setDatos({ ...datos, ...cambio })
  const llego = Number(o.valor_recibido)
  // Un peso de holgura, por el redondeo del IVA; el servidor usa la misma.
  const seAdelanta = llego < Number(o.total) && Number(o.pagado) + Number(datos.monto) > llego + 1
  return (
    <Marco
      titulo={
        factura
          ? `Registrar el pago de la factura ${factura.folio}`
          : 'Registrar un pago antes de la factura'
      }
      boton="Registrar pago"
      guardar={async () =>
        guardar(
          await comoFormulario(
            factura ? { ...datos, factura: String(factura.id) } : datos,
            archivo,
          ),
        )
      }
      onVolver={onVolver}
    >
      {(errores) => (
        <>
          <Campo etiqueta="Cuánto se pagó" error={errores.monto}>
            <CampoDeMonto valor={datos.monto} onCambio={(monto) => poner({ monto })} />
          </Campo>
          <Campo etiqueta="Qué día se pagó" error={errores.fecha}>
            <CampoDeDia orden={o} valor={datos.fecha} onCambio={(fecha) => poner({ fecha })} />
          </Campo>
          <Campo etiqueta="Cómo se pagó" error={errores.medio}>
            <select
              value={datos.medio}
              onChange={(e) => poner({ medio: e.target.value as MedioPago, clave: '' })}
            >
              {Object.entries(MEDIO_PAGO).map(([clave, texto]) => (
                <option key={clave} value={clave}>
                  {texto}
                </option>
              ))}
            </select>
          </Campo>
          <Campo etiqueta={CLAVE[datos.medio]} error={errores.clave}>
            <input
              value={datos.clave}
              maxLength={40}
              autoComplete="off"
              spellCheck={false}
              onChange={(e) => poner({ clave: e.target.value })}
              required
            />
          </Campo>
          {seAdelanta && (
            <Campo
              etiqueta="¿Por qué se paga antes de que llegue?"
              ayuda={`Lo que ha llegado vale ${pesos(llego)}. Ej. el proveedor pide anticipo.`}
              error={errores.motivo}
            >
              <input
                value={datos.motivo}
                maxLength={300}
                onChange={(e) => poner({ motivo: e.target.value })}
                required
              />
            </Campo>
          )}
          <Campo
            etiqueta="El comprobante"
            ayuda="El PDF, o una foto tomada con el celular."
            error={errores.archivo}
          >
            <input
              type="file"
              accept={ARCHIVOS}
              onChange={(e) => setArchivo(e.target.files?.[0])}
              required
            />
          </Campo>
        </>
      )}
    </Marco>
  )
}

interface FormAnularProps {
  tipo: 'factura' | 'pago'
  guardar: (motivo: string) => Promise<void>
  onVolver: () => void
}

function FormAnular({ tipo, guardar, onVolver }: FormAnularProps) {
  const [motivo, setMotivo] = useState('')
  return (
    <Marco
      titulo={tipo === 'factura' ? 'Anular la factura' : 'Anular el pago'}
      boton="Anular"
      guardar={() => guardar(motivo)}
      onVolver={onVolver}
    >
      {(errores) => (
        <Campo
          etiqueta="¿Por qué se anula?"
          ayuda={
            tipo === 'factura'
              ? 'No se borra: queda anulada con tu motivo. Si ya se pagó algo, espera la otra factura.'
              : 'No se borra: queda anulado con tu motivo.'
          }
          error={errores.motivo}
        >
          <input
            value={motivo}
            maxLength={300}
            onChange={(e) => setMotivo(e.target.value)}
            autoFocus
            required
          />
        </Campo>
      )}
    </Marco>
  )
}

interface CampoProps {
  valor: string
  onCambio: (valor: string) => void
}

const CampoDeMonto = ({ valor, onCambio }: CampoProps) => (
  <input
    type="number"
    min="0.01"
    max="99999999.99"
    step="0.01"
    value={valor}
    onChange={(e) => onCambio(e.target.value)}
    required
  />
)

/** Entre que se autorizó y hoy. */
const CampoDeDia = ({ orden, valor, onCambio }: CampoProps & { orden: OrdenDeCompra }) => (
  <input
    type="date"
    value={valor}
    min={comoCampo(orden.autorizada ?? undefined)}
    max={comoCampo()}
    onChange={(e) => onCambio(e.target.value)}
    required
  />
)

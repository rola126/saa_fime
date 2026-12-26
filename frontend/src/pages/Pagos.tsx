import { useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import { SITUACION_FICHA } from '../api/types'
import type {
  Concepto,
  Documento,
  FichaDePago,
  PagoDeFicha,
  Pagina,
  SituacionFicha,
} from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import { Circuito, CircuitoCorto } from '../components/Circuito'
import type { Contacto, Paso } from '../components/Circuito'
import DocumentoDePago from '../components/DocumentoDePago'
import FotosTicket from '../components/FotosTicket'
import Paginacion from '../components/Paginacion'
import ReciboOficial from '../components/ReciboOficial'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, MarcoDeFormulario } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import { haceCuanto, soloDia } from '../utils/fecha'
import { pesos } from '../utils/pesos'
import { sinAcentos } from '../utils/texto'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }
const FILTROS = [
  ['por_pagar', 'Por pagar'],
  ['por_rastrear', 'Por validar'],
  ['validada', 'Validadas'],
  ['conciliada', 'Conciliadas'],
  ['sin_recibo', 'Sin recibo'],
  ['vencida', 'Vencidas'],
  ['', 'Todas'],
] as const

/** Ficha hecha, pago validado y la lámpara, que prende al conciliarse con el banco. */
const CONTACTOS: Record<SituacionFicha, Contacto[]> = {
  por_pagar: ['cerrado', 'abierto', 'apagado'],
  por_rastrear: ['cerrado', 'abierto', 'apagado'],
  vencida: ['cerrado', 'fundido', 'apagado'],
  pagada: ['cerrado', 'cerrado', 'apagado'],
}
const CONCILIADA: Contacto[] = ['cerrado', 'cerrado', 'cerrado']
const COLOR: Record<SituacionFicha, string> = {
  por_pagar: 'pendiente',
  por_rastrear: 'beca',
  vencida: 'cancelado',
  pagada: 'pendiente',
}

/** Validada y, además, con su depósito en el banco. */
const depositoDe = (f: FichaDePago) => f.pagos.find((p) => !p.anulado)?.deposito ?? null

const conHora = (iso: string) =>
  new Date(iso).toLocaleString('es-MX', { dateStyle: 'medium', timeStyle: 'short' })
/** El mismo día en la forma del campo de fecha: 2026-12-26. */
const comoCampo = (iso: string) => {
  const d = new Date(iso)
  return new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 10)
}

const plazo = (f: FichaDePago) =>
  `${new Date(f.vence) < new Date() ? 'Venció' : 'Vence'} el ${conHora(f.vence)}`

function Situacion({ de }: { de: FichaDePago }) {
  if (depositoDe(de)) return <span className="etiqueta pagado">Conciliada</span>
  return <span className={`etiqueta ${COLOR[de.situacion]}`}>{SITUACION_FICHA[de.situacion]}</span>
}

/** La lámpara: prende cuando su depósito está en el banco. */
function pasoDelBanco(f: FichaDePago): Paso {
  const d = depositoDe(f)
  if (!d)
    return {
      contacto: 'apagado',
      titulo: 'Conciliada con el banco',
      contenido: f.situacion === 'pagada' && (
        <p className="ayuda">Falta: su depósito no está en los movimientos que se han subido.</p>
      ),
    }
  return {
    contacto: 'cerrado',
    titulo: 'Conciliada con el banco',
    contenido: (
      <>
        <p>
          Depósito del {soloDia(d.fecha)}: {d.descripcion}
        </p>
        <p className="ayuda">
          {d.conciliado_por ? `Concilió ${d.conciliado_por}. ` : 'Se concilió por su folio. '}
          Archivo {d.archivo}, lo subió {d.subido_por}, {conHora(d.subido)}
        </p>
      </>
    ),
  }
}

/** Lo que le ha pasado a la ficha, también lo que se anuló. */
function pasosDe(f: FichaDePago): Paso[] {
  const pasos: Paso[] = [
    {
      contacto: 'cerrado',
      titulo: 'Ficha hecha',
      contenido: (
        <p className="ayuda">
          {f.creada_por}, {conHora(f.creada)}
        </p>
      ),
    },
    ...[...f.pagos].reverse().map((p): Paso => ({
      contacto: p.anulado ? 'fundido' : 'cerrado',
      titulo: p.anulado ? 'Validación anulada' : 'Pago validado',
      contenido: (
        <>
          <p>
            {pesos(p.monto)} del {soloDia(p.fecha)}, folio {p.clave}
          </p>
          {p.motivo && <p className="texto-libre">Se aceptó porque: {p.motivo}</p>}
          <p className="ayuda">
            Validó {p.confirmado_por}, {conHora(p.confirmado)}
          </p>
          {p.anulado && (
            <>
              <p className="texto-libre">Se anuló porque: {p.motivo_anulacion}</p>
              {p.recibo && <p>Tenía el recibo oficial {p.recibo.folio}.</p>}
              <p className="ayuda">
                Anuló {p.anulado_por}, {conHora(p.anulado)}
              </p>
            </>
          )}
        </>
      ),
    })),
  ]
  if (f.avisada) {
    const aviso = new Date(f.avisada)
    const antes = f.pagos.filter((p) => new Date(p.confirmado) < aviso).length
    pasos.splice(1 + antes, 0, {
      contacto: 'cerrado',
      titulo: f.fotos.length ? 'Avisó que pagó, con su ticket' : 'Avisó que ya transfirió',
      contenido: <p className="ayuda">{conHora(f.avisada)}</p>,
    })
  }
  if (f.rechazo && f.situacion !== 'pagada')
    pasos.push({
      contacto: 'fundido',
      titulo: 'Se rechazó su aviso',
      contenido: <p className="texto-libre">{f.rechazo}</p>,
    })
  if (f.situacion !== 'pagada')
    pasos.push({
      contacto: CONTACTOS[f.situacion][1],
      titulo: {
        por_pagar: 'Falta validar el pago',
        por_rastrear: 'Falta validar el pago',
        vencida: 'Venció sin pago',
      }[f.situacion],
      contenido: <p className="ayuda">{plazo(f)}</p>,
    })
  return [...pasos, pasoDelBanco(f)]
}

/** Fichas de pago; `/pagos/nueva` y `/pagos/:id` abren su panel. */
export default function Pagos() {
  const { id } = useParams()
  const navegar = useNavigate()
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const [params] = useSearchParams()
  const [estado, setEstado] = useState(params.get('estado') ?? 'por_pagar')
  const [busqueda, setBusqueda] = useState('')
  const [pagina, setPagina] = useState(1)
  const buscando = busqueda.trim()
  const { datos, error, recargar } = useDatos<Pagina<FichaDePago>>(
    `/pagos/fichas/?estado=${estado}&q=${encodeURIComponent(buscando)}&page=${pagina}`,
    'No se pudieron cargar las fichas de pago.',
    60_000,
  )
  const cerrar = () => void navegar('/pagos')

  function guardada(texto: string) {
    avisar(texto)
    recargar()
    cerrar()
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Fichas de pago</h1>
        <Link className="btn" to="/pagos/nueva">
          Nueva ficha
        </Link>
      </div>
      <p className="ayuda">
        Quien paga avisa desde su celular con el código de su ficha: fue por SPEI, o sube su ticket.
        Una persona lo valida aquí y, si espera una constancia, se libera. Se concilia aparte,
        cuando su depósito aparece en el banco.
      </p>
      <div className="herramientas">
        <input
          type="search"
          placeholder="Nombre, matrícula, número de ficha o folio del ticket"
          aria-label="Buscar fichas"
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
            {datos.results.map((f) => (
              <li key={f.id}>
                <Link to={`/pagos/${f.id}`}>{f.alumno.nombre}</Link>
                <span>{haceCuanto(f.creada)}</span>
                <span className="entero">
                  {f.concepto}, {pesos(f.monto)}
                </span>
                <CircuitoCorto contactos={depositoDe(f) ? CONCILIADA : CONTACTOS[f.situacion]} />
                <span>
                  <Situacion de={f} />
                  {f.situacion === 'por_rastrear' && f.avisada
                    ? `Avisó ${haceCuanto(f.avisada)}, ${f.fotos.length ? 'con ticket' : 'por SPEI'}`
                    : f.situacion !== 'pagada' && plazo(f)}
                </span>
                <span className="ayuda">{f.referencia}</span>
              </li>
            ))}
          </ul>
          {datos.results.length === 0 && (
            <div className="vacio">
              <p>
                {buscando
                  ? 'Ninguna ficha coincide. Prueba también en «Todas».'
                  : 'No hay fichas en esta lista.'}
              </p>
            </div>
          )}
          <Paginacion pagina={pagina} total={datos.count} onCambio={setPagina} />
        </>
      )}
      {id === 'nueva' && (
        <FormNueva
          documento={params.get('documento')}
          onHecha={(f) => {
            avisar('La ficha quedó hecha. Imprímela y entrégasela.')
            recargar()
            void navegar(`/pagos/${f.id}`)
          }}
          onCancelar={() => {
            const de = params.get('documento')
            if (de) void navegar(`/documento/${de}`)
            else cerrar()
          }}
        />
      )}
      {id && id !== 'nueva' && (
        <Ficha
          key={id}
          id={id}
          onCambio={recargar}
          confirma={perfil?.es_admin || perfil?.permisos?.confirma_pagos === true}
          onGuardada={guardada}
          onCerrar={cerrar}
        />
      )}
    </>
  )
}

interface FormNuevaProps {
  /** Folio o código, si se viene de un documento de Trámites: ya trae al alumno. */
  documento: string | null
  onHecha: (ficha: FichaDePago) => void
  onCancelar: () => void
}

function FormNueva({ documento, onHecha, onCancelar }: FormNuevaProps) {
  const conceptos = useDatos<Concepto[]>(
    '/pagos/conceptos/',
    'No se pudieron cargar los conceptos.',
  )
  const activos = conceptos.datos?.filter((c) => c.activo)
  const doc = useDatos<Documento>(
    documento ? `/documentos/${encodeURIComponent(documento)}/` : null,
    'No se pudo abrir el documento. Vuelve a Trámites e inténtalo de nuevo.',
  )
  const entrega = doc.datos
  const [escrita, setMatricula] = useState('')
  const [buscada, setBuscada] = useState('')
  const [elegido, setConcepto] = useState('')
  const matricula = entrega?.alumno?.matricula ?? escrita
  // Si se cobra con el mismo nombre que el documento, ya sale elegido.
  const suyo = entrega && activos?.find((c) => sinAcentos(c.nombre) === sinAcentos(entrega.tipo))
  const concepto = elegido || String(suyo?.id ?? '')
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)
  // El nombre sale al terminar de escribir la matrícula, para no hacérsela a otro.
  const alumno = useDatos<FichaDePago['alumno']>(
    buscada ? `/pagos/alumnos/${encodeURIComponent(buscada)}/` : null,
    'No hay ningún alumno con esa matrícula.',
  )
  // Un curso o un servicio también se le cobra a quien no es alumno.
  const [esCliente, setEsCliente] = useState(false)
  const [cliente, setCliente] = useState('')
  const registrados = useDatos<{ id: number; nombre: string }[]>(
    esCliente && cliente.trim() ? `/pagos/terceros/?q=${encodeURIComponent(cliente.trim())}` : null,
    'No se pudieron buscar los clientes.',
  )
  const esLaBuscada = buscada !== '' && matricula.trim() === buscada

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    try {
      onHecha(
        await api.post<FichaDePago>('/pagos/fichas/', {
          ...(esCliente ? { cliente } : { matricula: matricula.trim() }),
          concepto: Number(concepto),
          ...(entrega && { documento: entrega.codigo }),
        }),
      )
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo="Nueva ficha de pago"
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general || conceptos.error || doc.error}
    >
      {entrega && (
        <p>
          Al validar el pago se libera {entrega.tipo}
          {entrega.folio && `, ${entrega.folio}`}.
        </p>
      )}
      {documento === null && (
        <div className="chips" role="group" aria-label="Quién va a pagar">
          {[false, true].map((otro) => (
            <button
              key={String(otro)}
              type="button"
              className={esCliente === otro ? 'chip activo' : 'chip'}
              aria-pressed={esCliente === otro}
              onClick={() => {
                setEsCliente(otro)
                setErrores(SIN_ERRORES)
              }}
            >
              {otro ? 'Cliente que no es alumno' : 'Alumno'}
            </button>
          ))}
        </div>
      )}
      {esCliente ? (
        <Campo
          etiqueta="Nombre de la persona o empresa"
          ayuda="Si ya se registró, elígelo de la lista; si no, se registra con este nombre."
          error={errores.campos.cliente || errores.campos.matricula}
        >
          <input
            value={cliente}
            maxLength={200}
            list="clientes"
            autoComplete="off"
            onChange={(e) => setCliente(e.target.value)}
            required
          />
        </Campo>
      ) : (
        <Campo
          etiqueta="Matrícula"
          ayuda={
            entrega?.alumno?.nombre ??
            (esLaBuscada && alumno.datos?.matricula === buscada ? alumno.datos.nombre : undefined)
          }
          error={errores.campos.matricula || (esLaBuscada ? alumno.error : '')}
        >
          <input
            value={matricula}
            inputMode="numeric"
            maxLength={20}
            onChange={(e) => setMatricula(e.target.value)}
            onBlur={() => setBuscada(escrita.trim())}
            readOnly={documento !== null}
            required
          />
        </Campo>
      )}
      <datalist id="clientes">
        {registrados.datos?.map((t) => (
          <option key={t.id} value={t.nombre} />
        ))}
      </datalist>
      <Campo
        etiqueta="Qué va a pagar"
        error={errores.campos.concepto}
        ayuda={
          activos?.length === 0
            ? 'Todavía no hay nada que cobrar: el administrador lo agrega en Conceptos y precios.'
            : undefined
        }
      >
        <select value={concepto} onChange={(e) => setConcepto(e.target.value)} required>
          <option value="">Elige una opción</option>
          {activos?.map((c) => (
            <option key={c.id} value={c.id}>
              {c.nombre}, {pesos(c.precio)}
            </option>
          ))}
        </select>
      </Campo>
    </MarcoDeFormulario>
  )
}

interface FichaProps {
  id: string
  confirma: boolean
  /** Cambió, pero el panel sigue abierto. */
  onCambio: () => void
  onGuardada: (aviso: string) => void
  onCerrar: () => void
}

/** La ficha con su recorrido y, para quien valida, los datos del pago. */
function Ficha({ id, confirma, onCambio, onGuardada, onCerrar }: FichaProps) {
  const {
    datos: f,
    error,
    recargar,
  } = useDatos<FichaDePago>(`/pagos/fichas/${id}/`, 'No se encontró esta ficha.')
  const [errorAccion, setErrorAccion] = useState('')
  const [anotando, setAnotando] = useState(false)
  const [clave, setClave] = useState('')

  async function anotarAviso(avisada: boolean) {
    setErrorAccion('')
    try {
      await api.post(`/pagos/fichas/${id}/avisar/`, { avisada, ...(clave && { folio: clave }) })
      onGuardada(avisada ? 'Anotado: ya está en «Por validar».' : 'Se quitó el aviso.')
    } catch (e) {
      setErrorAccion(primerMensaje(e))
    }
  }

  function cambio() {
    recargar()
    onCambio()
  }

  const vigente = f?.pagos.find((p) => !p.anulado)
  return (
    <Panel titulo={f ? f.alumno.nombre : 'Ficha de pago'} onCerrar={onCerrar}>
      {error && <p className="error">{error}</p>}
      {f && (
        <>
          <p>
            <Situacion de={f} />
          </p>
          <dl className="datos">
            <dt>{f.tercero ? 'Cliente' : 'Matrícula'}</dt>
            <dd>{f.tercero ? 'No es alumno' : f.alumno.matricula}</dd>
            <dt>Concepto</dt>
            <dd>{f.concepto}</dd>
            <dt>Monto</dt>
            <dd>{pesos(f.monto)}</dd>
            <dt>Número de ficha</dt>
            <dd>{f.referencia}</dd>
          </dl>
          <p>
            <Link
              to={f.tercero ? `/pagos/cliente/${f.tercero}` : `/pagos/alumno/${f.alumno.matricula}`}
            >
              Ver todo lo que ha pagado
            </Link>
          </p>
          <p className="acciones">
            {f.situacion === 'por_pagar' && (
              <button
                className="btn secundario"
                onClick={() => {
                  setErrorAccion('')
                  abrirArchivo(`/pagos/fichas/${f.id}/pdf/`).catch((e) =>
                    setErrorAccion(mensajeDePdf(e)),
                  )
                }}
              >
                Imprimir la ficha
              </button>
            )}
            {f.situacion !== 'pagada' && (
              <button
                className="btn secundario"
                aria-expanded={f.avisada ? undefined : anotando}
                onClick={() => (f.avisada ? void anotarAviso(false) : setAnotando(!anotando))}
              >
                {f.avisada ? 'Quitar el aviso' : 'Avisó que ya transfirió'}
              </button>
            )}
          </p>
          {anotando && !f.avisada && (
            <form
              className="edicion"
              aria-label="Anotar la transferencia"
              onSubmit={(e) => {
                e.preventDefault()
                void anotarAviso(true)
              }}
            >
              <Campo
                etiqueta="Clave de rastreo, si la trae"
                ayuda="Viene en el comprobante de la transferencia. Sirve para no confundir dos pagos iguales."
              >
                <input
                  value={clave}
                  maxLength={40}
                  autoComplete="off"
                  spellCheck={false}
                  onChange={(e) => setClave(e.target.value)}
                  autoFocus
                />
              </Campo>
              <div className="acciones">
                <button className="btn">Anotar el aviso</button>
              </div>
            </form>
          )}
          {errorAccion && (
            <p className="error" role="alert">
              {errorAccion}
            </p>
          )}
          {!f.tercero && <DocumentoDePago ficha={f} onCambio={cambio} />}
          {vigente && (
            <ReciboOficial ficha={f} recibo={vigente.recibo} guarda={confirma} onCambio={cambio} />
          )}
          <FotosTicket ficha={f} onCambio={cambio} />
          <Circuito pasos={pasosDe(f)} />
          {confirma && !vigente && <FormConfirmar ficha={f} onGuardada={onGuardada} />}
          {confirma && f.situacion === 'por_rastrear' && (
            <FormRechazar ficha={f} onGuardada={onGuardada} />
          )}
          {confirma && vigente && <FormAnular ficha={f} pago={vigente} onGuardada={onGuardada} />}
        </>
      )}
    </Panel>
  )
}

interface FormFichaProps {
  ficha: FichaDePago
  onGuardada: (aviso: string) => void
}

function FormConfirmar({ ficha, onGuardada }: FormFichaProps) {
  const [datos, setDatos] = useState({
    clave: ficha.folio_ticket,
    fecha: '',
    monto: '',
    motivo: '',
  })
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)
  const poner = (cambio: Partial<typeof datos>) => setDatos({ ...datos, ...cambio })
  const noCuadra = [
    datos.monto && Number(datos.monto) !== Number(ficha.monto)
      ? `La ficha es de ${pesos(ficha.monto)}.`
      : '',
    datos.fecha > comoCampo(ficha.vence) ? 'Se pagó después del vencimiento.' : '',
  ].filter(Boolean)

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    try {
      await api.post(`/pagos/fichas/${ficha.id}/confirmar/`, datos)
      onGuardada(`Quedó validado el pago de ${ficha.alumno.nombre}.`)
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <form
      className="edicion"
      aria-label="Validar el pago"
      onSubmit={(e) => {
        e.preventDefault()
        void guardar()
      }}
    >
      <h4>Validar el pago</h4>
      <p className="ayuda">
        Copia estos tres datos de su ticket o, si fue por transferencia, de su comprobante.
        {ficha.documento && ' Con esto se libera su documento.'} Todavía no queda conciliado: eso es
        hasta que su depósito aparezca en el banco.
      </p>
      <div className="edicion-campos">
        <Campo
          etiqueta="Folio del ticket o clave de rastreo"
          ayuda={
            ficha.folio_ticket &&
            'Es el que dio al avisar: compáralo con su ticket o su comprobante.'
          }
          error={errores.campos.clave}
        >
          <input
            value={datos.clave}
            maxLength={40}
            onChange={(e) => poner({ clave: e.target.value })}
            required
          />
        </Campo>
        <Campo etiqueta="Fecha del depósito" error={errores.campos.fecha}>
          <input
            type="date"
            value={datos.fecha}
            onChange={(e) => poner({ fecha: e.target.value })}
            required
          />
        </Campo>
        <Campo etiqueta="Monto depositado" error={errores.campos.monto}>
          <input
            type="number"
            min="0.01"
            max="999999.99"
            step="0.01"
            value={datos.monto}
            onChange={(e) => poner({ monto: e.target.value })}
            required
          />
        </Campo>
        {(noCuadra.length > 0 || errores.campos.motivo) && (
          <Campo
            etiqueta="No cuadra. ¿Por qué se acepta?"
            ayuda={noCuadra.join(' ')}
            error={errores.campos.motivo}
          >
            <input
              value={datos.motivo}
              maxLength={300}
              onChange={(e) => poner({ motivo: e.target.value })}
              required
            />
          </Campo>
        )}
      </div>
      {errores.general && (
        <p className="error" role="alert">
          {errores.general}
        </p>
      )}
      <div className="acciones">
        <button className="btn" disabled={guardando}>
          {guardando ? 'Guardando…' : 'Validar pago'}
        </button>
      </div>
    </form>
  )
}

const MOTIVOS = [
  'No encontramos el depósito en el banco.',
  'El monto no es el de la ficha.',
  'La foto del ticket no se lee.',
  'El folio no es el del ticket.',
  'El ticket no lleva tu nombre ni tu firma.',
  'Ese ticket ya se usó para otro pago.',
]

/** No se pudo validar el aviso: el alumno lee el motivo en su página y avisa otra vez. */
function FormRechazar({ ficha, onGuardada }: FormFichaProps) {
  const [abierto, setAbierto] = useState(false)
  const [elegido, setElegido] = useState('')
  const [escrito, setEscrito] = useState('')
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)
  const otro = elegido === 'otro'

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    try {
      await api.post(`/pagos/fichas/${ficha.id}/rechazar/`, { motivo: otro ? escrito : elegido })
      onGuardada('Se rechazó el aviso. Quien pagó ya puede ver el motivo.')
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  if (!abierto)
    return (
      <button className="btn secundario" onClick={() => setAbierto(true)}>
        Rechazar el aviso
      </button>
    )
  return (
    <form
      className="edicion"
      aria-label="Rechazar el aviso"
      onSubmit={(e) => {
        e.preventDefault()
        void guardar()
      }}
    >
      <Campo
        etiqueta="¿Por qué se rechaza?"
        ayuda="Quien pagó lo lee con el código de su ficha y puede avisar otra vez."
        error={otro ? '' : errores.campos.motivo}
      >
        <select value={elegido} onChange={(e) => setElegido(e.target.value)} autoFocus required>
          <option value="">Elige una opción</option>
          {MOTIVOS.map((m) => (
            <option key={m}>{m}</option>
          ))}
          <option value="otro">Otro motivo, lo escribo</option>
        </select>
      </Campo>
      {otro && (
        <Campo etiqueta="Escribe el motivo" error={errores.campos.motivo}>
          <input
            value={escrito}
            maxLength={300}
            onChange={(e) => setEscrito(e.target.value)}
            required
          />
        </Campo>
      )}
      {errores.general && (
        <p className="error" role="alert">
          {errores.general}
        </p>
      )}
      <div className="acciones">
        <button className="btn" disabled={guardando}>
          {guardando ? 'Guardando…' : 'Rechazar y avisarle'}
        </button>
        <button type="button" className="btn secundario" onClick={() => setAbierto(false)}>
          Cancelar
        </button>
      </div>
    </form>
  )
}

function FormAnular({ ficha, pago, onGuardada }: FormFichaProps & { pago: PagoDeFicha }) {
  const [abierto, setAbierto] = useState(false)
  const [motivo, setMotivo] = useState('')
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    try {
      await api.post(`/pagos/fichas/${ficha.id}/anular/`, { pago: pago.id, motivo })
      onGuardada('Se anuló la validación. Su folio ya se puede usar en otra ficha.')
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  if (!abierto)
    return (
      <button className="btn secundario" onClick={() => setAbierto(true)}>
        Anular esta validación
      </button>
    )
  return (
    <form
      className="edicion"
      aria-label="Anular la validación"
      onSubmit={(e) => {
        e.preventDefault()
        void guardar()
      }}
    >
      <Campo
        etiqueta="¿Por qué se anula?"
        ayuda={
          'La ficha vuelve a quedar sin pagar. Lo que pasó queda en su recorrido.' +
          (ficha.documento
            ? ' Si el alumno ya descargó su documento, cancélalo en Trámites.'
            : '') +
          (pago.recibo ? ' Cancela también su recibo oficial en el sistema de la Universidad.' : '')
        }
        error={errores.campos.motivo}
      >
        <input
          value={motivo}
          maxLength={300}
          onChange={(e) => setMotivo(e.target.value)}
          autoFocus
          required
        />
      </Campo>
      {errores.general && (
        <p className="error" role="alert">
          {errores.general}
        </p>
      )}
      <div className="acciones">
        <button className="btn" disabled={guardando}>
          {guardando ? 'Anulando…' : 'Anular'}
        </button>
        <button className="btn secundario" type="button" onClick={() => setAbierto(false)}>
          Cancelar
        </button>
      </div>
    </form>
  )
}

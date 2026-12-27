import { useEffect, useState } from 'react'
import type { ChangeEvent, FormEvent } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { ApiError, api, urlApi } from '../api/client'
import { normalizarCodigo } from '../api/codigo'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { MENSAJE_FOTO_ILEGIBLE, TICKET_LADO_MAX, reducirFoto } from '../api/foto'
import type { AvisoDePago } from '../api/types'
import { Campo } from '../components/administracion/Formulario'
import AvisoBeca from '../components/AvisoBeca'
import AvisoPrivacidad from '../components/AvisoPrivacidad'
import { Circuito } from '../components/Circuito'
import Encabezado from '../components/Encabezado'
import { MarcarTicket } from '../components/FotosTicket'
import { comoCampo } from '../utils/fecha'
import { pesos } from '../utils/pesos'
import { contados } from '../utils/texto'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }
const conHora = (iso: string) =>
  new Date(iso).toLocaleString('es-MX', { dateStyle: 'long', timeStyle: 'short' })

/** Pública: con el código de su ficha, el alumno avisa que ya pagó y ve si ya quedó. */
export default function Avisar() {
  const { codigo = '' } = useParams()
  const navegar = useNavigate()
  const [ficha, setFicha] = useState<AvisoDePago | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!codigo) return
    let vigente = true
    api
      .publico<AvisoDePago>(`/pagos/avisos/${encodeURIComponent(normalizarCodigo(codigo))}/`)
      .then((f) => {
        if (!vigente) return
        setFicha(f)
        setError('')
      })
      .catch((e: unknown) => {
        if (!vigente) return
        setFicha(null)
        setError(
          e instanceof ApiError && e.status === 404
            ? 'No encontramos una ficha con ese código. Revisa que esté completo.'
            : 'No se pudo consultar. Inténtalo más tarde.',
        )
      })
    return () => {
      vigente = false
    }
  }, [codigo])

  function buscar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const limpio = normalizarCodigo(String(new FormData(e.currentTarget).get('codigo') ?? ''))
    if (limpio) void navegar(`/avisar/${limpio}`)
  }

  return (
    <>
      <Encabezado titulo="FIME Unidad Norte" />
      <main className="contenido medio">
        <h1>{ficha ? 'Tu pago' : 'Avisa que ya pagaste'}</h1>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {ficha ? (
          <>
            <p>
              <strong>{ficha.concepto}</strong>, {pesos(ficha.monto)}. Ficha {ficha.referencia}.
            </p>
            {ficha.documento && ficha.situacion === 'por_pagar' && <AvisoBeca />}
            <Avance ficha={ficha} codigo={normalizarCodigo(codigo)} />
            {ficha.situacion === 'por_pagar' && !ficha.avisada && (
              <AvisoPrivacidad antes="Al contestar o avisar aquí, dices que leíste nuestro" />
            )}
            {ficha.situacion === 'por_pagar' && (!ficha.revisada || ficha.objecion) ? (
              <FormRevision ficha={ficha} codigo={normalizarCodigo(codigo)} onRevisada={setFicha} />
            ) : (
              !ficha.avisada &&
              ficha.situacion !== 'pagada' && (
                <>
                  {ficha.cuenta && ficha.situacion === 'por_pagar' && (
                    <DatosTransferencia cuenta={ficha.cuenta} monto={ficha.monto} />
                  )}
                  <FormAviso codigo={normalizarCodigo(codigo)} onAvisado={setFicha} />
                </>
              )
            )}
          </>
        ) : (
          <form key={codigo} onSubmit={buscar} className="buscar">
            <label>
              Código de tu ficha de pago
              <input
                name="codigo"
                defaultValue={codigo}
                placeholder="ABCD-EFGH-JKMN"
                autoComplete="off"
                spellCheck={false}
                required
              />
            </label>
            <button className="btn">Buscar mi ficha</button>
          </form>
        )}
      </main>
    </>
  )
}

/** En qué va: lo que hizo el alumno, lo que revisa la Facultad y la lámpara. */
function Avance({ ficha, codigo }: { ficha: AvisoDePago; codigo: string }) {
  const pagada = ficha.situacion === 'pagada'
  const avisada = pagada || ficha.avisada !== null
  // Si ya pagó sin decirlo, no se le pregunta: el paso no sale.
  const revisa = ficha.revisada !== null || ficha.situacion === 'por_pagar'
  const conforme = ficha.revisada !== null && !ficha.objecion
  return (
    <div aria-live="polite">
      <Circuito
        pasos={[
          ...(revisa
            ? [
                {
                  contacto: conforme
                    ? ('cerrado' as const)
                    : ficha.objecion
                      ? ('fundido' as const)
                      : ('abierto' as const),
                  titulo: conforme
                    ? 'Validaste tu ficha'
                    : ficha.objecion
                      ? 'Nos dijiste que algo está mal'
                      : 'Falta que valides tu ficha',
                  contenido: ficha.objecion && (
                    <>
                      <p className="texto-libre">{ficha.objecion}</p>
                      <p>La Facultad lo va a revisar. Todavía no pagues.</p>
                    </>
                  ),
                },
              ]
            : []),
          ...(ficha.rechazo && !pagada
            ? [
                {
                  contacto: 'fundido' as const,
                  titulo: 'No pudimos validar tu pago',
                  contenido: <p className="texto-libre">{ficha.rechazo}</p>,
                },
              ]
            : []),
          {
            contacto: avisada ? 'cerrado' : revisa && !conforme ? 'apagado' : 'abierto',
            titulo: ficha.avisada
              ? 'Avisaste que ya pagaste'
              : pagada
                ? 'Ya pagaste'
                : ficha.rechazo
                  ? 'Avísanos otra vez'
                  : 'Falta que nos avises',
            contenido: ficha.avisada ? (
              <p className="ayuda">{conHora(ficha.avisada)}</p>
            ) : (
              !pagada && (
                <>
                  <p className="ayuda">Tu ficha vence el {conHora(ficha.vence)}</p>
                  {conforme && ficha.situacion === 'por_pagar' && (
                    <p>
                      <a
                        className="btn secundario"
                        href={urlApi(`/pagos/avisos/${codigo}/ficha/`)}
                        target="_blank"
                        rel="noreferrer"
                      >
                        Ver mi ficha para pagar
                      </a>
                    </p>
                  )}
                </>
              )
            ),
          },
          {
            contacto: pagada ? 'cerrado' : avisada ? 'abierto' : 'apagado',
            titulo: pagada ? 'La Facultad revisó tu pago' : 'La Facultad revisa tu pago',
            contenido: avisada && !pagada && (
              <p>
                En revisión. Lo buscamos en el horario de atención de la Facultad: vuelve a abrir
                esta página para saber si ya quedó. Todavía no es un comprobante de pago.
              </p>
            ),
          },
          {
            contacto: pagada ? 'cerrado' : 'apagado',
            titulo: 'Pago validado',
            contenido: (
              <>
                {ficha.documento &&
                  (ficha.documento.listo ? (
                    <p>
                      <a
                        className="btn"
                        href={urlApi(`/pagos/avisos/${codigo}/documento/`)}
                        download
                      >
                        Descargar {ficha.documento.nombre}
                      </a>
                    </p>
                  ) : (
                    <p className="ayuda">Aquí vas a descargar: {ficha.documento.nombre}.</p>
                  ))}
                {ficha.por_entregar.length > 0 && (
                  <p>
                    Falta entregarte: {contados(ficha.por_entregar)}.{' '}
                    {ficha.documento?.listo
                      ? 'Te lo da la Facultad en ventanilla.'
                      : 'Si es una constancia, vuelve a abrir esta página: aquí la vas a descargar.'}
                  </p>
                )}
                {ficha.recibo && (
                  <p>
                    <a
                      className="btn secundario"
                      href={urlApi(`/pagos/avisos/${codigo}/recibo/`)}
                      download
                    >
                      Descargar tu recibo oficial
                    </a>
                  </p>
                )}
              </>
            ),
          },
        ]}
      />
    </div>
  )
}

interface DatosTransferenciaProps {
  cuenta: NonNullable<AvisoDePago['cuenta']>
  monto: string
}

/** Datos para transferir por SPEI con botones de un toque para copiar. */
function DatosTransferencia({ cuenta, monto }: DatosTransferenciaProps) {
  const [copiado, setCopiado] = useState<'clabe' | 'monto' | ''>('')
  const [error, setError] = useState('')
  const montoExacto = Number(monto).toFixed(2)

  async function copiar(que: 'clabe' | 'monto', valor: string) {
    setError('')
    try {
      await navigator.clipboard.writeText(valor)
      setCopiado(que)
      window.setTimeout(() => setCopiado(''), 2500)
    } catch {
      setError(`Este navegador no deja copiarlo. Escribe: ${valor}`)
    }
  }

  return (
    <section className="datos-spei" aria-labelledby="titulo-spei">
      <h2 id="titulo-spei">Datos para transferir (SPEI)</h2>
      <dl className="datos">
        <dt>Beneficiario</dt>
        <dd>{cuenta.beneficiario}</dd>
        <dt>Cuenta</dt>
        <dd>{cuenta.numero}</dd>
        <dt>CLABE</dt>
        <dd>{cuenta.clabe}</dd>
        <dt>Monto exacto</dt>
        <dd>{pesos(monto)}</dd>
      </dl>
      <div className="acciones">
        <button
          type="button"
          className="btn secundario pequeno"
          onClick={() => void copiar('clabe', cuenta.clabe)}
        >
          {copiado === 'clabe' ? 'CLABE copiada' : 'Copiar CLABE'}
        </button>
        <button
          type="button"
          className="btn secundario pequeno"
          onClick={() => void copiar('monto', montoExacto)}
        >
          {copiado === 'monto' ? 'Monto copiado' : 'Copiar monto exacto'}
        </button>
      </div>
      {error && (
        <p className="ayuda" role="status">
          {error}
        </p>
      )}
    </section>
  )
}

interface FormRevisionProps {
  ficha: AvisoDePago
  codigo: string
  onRevisada: (ficha: AvisoDePago) => void
}

/** La ficha la hizo otra persona: antes de pagar, quien paga dice si está bien. */
function FormRevision({ ficha, codigo, onRevisada }: FormRevisionProps) {
  const [mal, setMal] = useState(false)
  const [objecion, setObjecion] = useState('')
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)

  async function enviar(que: string) {
    setEnviando(true)
    setError('')
    try {
      onRevisada(
        await api.publico<AvisoDePago>(`/pagos/avisos/${codigo}/revision/`, { objecion: que }),
      )
      setMal(false)
    } catch (e) {
      setError(
        e instanceof ApiError
          ? primerMensaje(e)
          : 'No se pudo enviar. Revisa tu conexión e inténtalo de nuevo.',
      )
    }
    setEnviando(false)
  }

  return (
    <section>
      <h2>{ficha.objecion ? '¿Ya quedó aclarado?' : '¿Está bien lo que se te cobra?'}</h2>
      <div className="acciones">
        <button className="btn" disabled={enviando} onClick={() => void enviar('')}>
          Sí, está bien
        </button>
        {!ficha.objecion && (
          <button
            className="btn secundario"
            aria-expanded={mal}
            disabled={enviando}
            onClick={() => setMal(!mal)}
          >
            Algo está mal
          </button>
        )}
      </div>
      {mal && (
        <form
          className="edicion"
          aria-label="Decir qué está mal"
          onSubmit={(e) => {
            e.preventDefault()
            void enviar(objecion)
          }}
        >
          <Campo etiqueta="¿Qué está mal?">
            <textarea
              rows={3}
              maxLength={300}
              value={objecion}
              placeholder="Ej. Yo no pedí esto, o la cantidad no es la correcta"
              onChange={(e) => setObjecion(e.target.value)}
              required
            />
          </Campo>
          <div className="acciones">
            <button className="btn" disabled={enviando}>
              {enviando ? 'Enviando…' : 'Avisar a la Facultad'}
            </button>
          </div>
        </form>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </section>
  )
}

interface FormAvisoProps {
  codigo: string
  onAvisado: (ficha: AvisoDePago) => void
}

function FormAviso({ codigo, onAvisado }: FormAvisoProps) {
  const [forma, setForma] = useState<'' | 'spei' | 'ticket'>('')
  const [folio, setFolio] = useState('')
  const [fecha, setFecha] = useState('')
  const [enfrente, setEnfrente] = useState('')
  const [atras, setAtras] = useState('')
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [enviando, setEnviando] = useState(false)

  async function enviar(cuerpo: object) {
    setEnviando(true)
    setErrores(SIN_ERRORES)
    try {
      onAvisado(await api.publico<AvisoDePago>(`/pagos/avisos/${codigo}/`, cuerpo))
    } catch (e) {
      setErrores(
        e instanceof ApiError
          ? erroresDeFormulario(e)
          : { general: 'No se pudo enviar. Revisa tu conexión e inténtalo de nuevo.', campos: {} },
      )
      setEnviando(false)
    }
  }

  function elegir(nueva: 'spei' | 'ticket') {
    setForma(nueva)
    setFolio('')
    setErrores(SIN_ERRORES)
  }

  const conTicket = forma === 'ticket'
  return (
    <section>
      <h2>¿Cómo pagaste?</h2>
      <p className="ayuda">
        Si prefieres, avisa en la ventanilla de tu secretaria o en la Facultad.
      </p>
      <div className="acciones">
        <button
          className={forma === 'spei' ? 'btn' : 'btn secundario'}
          aria-pressed={forma === 'spei'}
          disabled={enviando}
          onClick={() => elegir('spei')}
        >
          Por SPEI, ya transferí
        </button>
        <button
          className={conTicket ? 'btn' : 'btn secundario'}
          aria-pressed={conTicket}
          disabled={enviando}
          onClick={() => elegir('ticket')}
        >
          En ventanilla o practicaja, subo mi ticket
        </button>
      </div>
      {forma && (
        <form
          className="edicion"
          aria-label="Avisar que ya pagué"
          onSubmit={(e) => {
            e.preventDefault()
            const fotos = [enfrente, atras].filter(Boolean)
            void enviar({ forma, folio, fecha, ...(conTicket && { fotos }) })
          }}
        >
          {conTicket && <MarcarTicket id="marcar" />}
          <div className="edicion-campos">
            {conTicket && (
              <>
                <Cara etiqueta="Foto de enfrente" foto={enfrente} onFoto={setEnfrente} requerida />
                <Cara
                  etiqueta="Foto de atrás, si ahí escribiste tu nombre"
                  foto={atras}
                  onFoto={setAtras}
                />
              </>
            )}
            <Campo
              etiqueta={conTicket ? 'Folio del ticket' : 'Clave de rastreo'}
              ayuda={
                conTicket
                  ? 'Es el número que el banco imprime en tu ticket.'
                  : 'Viene en el comprobante de tu transferencia. Si tu banco también es Banorte, escribe el folio.'
              }
              error={errores.campos.folio}
            >
              <input
                value={folio}
                maxLength={40}
                autoComplete="off"
                spellCheck={false}
                onChange={(e) => setFolio(e.target.value)}
                required
              />
            </Campo>
            <Campo etiqueta="¿Qué día pagaste?" error={errores.campos.fecha}>
              <input
                type="date"
                value={fecha}
                max={comoCampo()}
                onChange={(e) => setFecha(e.target.value)}
                required
              />
            </Campo>
          </div>
          {errores.campos.fotos && (
            <p className="error" role="alert">
              No se pudo usar la foto. Tómala de nuevo, completa y con buena luz.
            </p>
          )}
          <div className="acciones">
            <button className="btn" disabled={enviando}>
              {enviando ? 'Enviando…' : conTicket ? 'Enviar mi ticket' : 'Avisar que ya pagué'}
            </button>
          </div>
        </form>
      )}
      {errores.general && (
        <p className="error" role="alert">
          {errores.general}
        </p>
      )}
    </section>
  )
}

interface CaraProps {
  etiqueta: string
  foto: string
  onFoto: (foto: string) => void
  requerida?: boolean
}

/** Una cara del ticket: en el celular, el mismo botón abre la cámara o la galería. */
function Cara({ etiqueta, foto, onFoto, requerida }: CaraProps) {
  const [error, setError] = useState('')

  async function elegir(e: ChangeEvent<HTMLInputElement>) {
    const archivo = e.target.files?.[0]
    onFoto('')
    setError('')
    if (!archivo) return
    try {
      onFoto(await reducirFoto(archivo, TICKET_LADO_MAX))
    } catch {
      setError(MENSAJE_FOTO_ILEGIBLE)
    }
  }

  return (
    <div>
      <Campo etiqueta={etiqueta} error={error}>
        <input
          type="file"
          accept="image/*"
          aria-describedby="marcar"
          onChange={(e) => void elegir(e)}
          required={requerida}
        />
      </Campo>
      {foto && <img className="vista-ticket" src={foto} alt={`Vista previa: ${etiqueta}`} />}
    </div>
  )
}

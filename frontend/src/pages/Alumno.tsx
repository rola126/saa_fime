import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ApiError, api, urlApi } from '../api/client'
import { valoresIniciales } from '../api/campos'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type {
  AvisoDePago,
  AvisoDePrivacidad,
  EstadoAlumno,
  PaginaDeAlumno,
  SinEntrar,
  SolicitudDeAlumno,
} from '../api/types'
import { Campo } from '../components/administracion/Formulario'
import AvisoBeca from '../components/AvisoBeca'
import AvisoPrivacidad, { TextoDelAviso } from '../components/AvisoPrivacidad'
import CampoDinamico from '../components/CampoDinamico'
import { Circuito, CircuitoCorto } from '../components/Circuito'
import type { Contacto } from '../components/Circuito'
import Encabezado from '../components/Encabezado'
import ListaDeServicios from '../components/ListaDeServicios'
import QueSePaga from '../components/QueSePaga'
import TusDatos from '../components/TusDatos'
import { haceCuanto, soloDia } from '../utils/fecha'
import { pesos } from '../utils/pesos'

type Datos = PaginaDeAlumno | SinEntrar
type Guardar = (datos: PaginaDeAlumno) => void

/** La página de los alumnos: su propia entrada, aparte de la del personal. */
export default function Alumno() {
  const [datos, setDatos] = useState<Datos | null>(null)
  const [aviso, setAviso] = useState('')
  const [vuelta, setVuelta] = useState(0) // al salir se pregunta otra vez cómo se entra

  useEffect(() => {
    api
      .publico<Datos>('/portal/')
      .then(setDatos)
      .catch((e: unknown) =>
        setAviso(
          e instanceof ApiError && e.status === 404
            ? 'La página de alumnos está cerrada por ahora. Pregunta en ventanilla.'
            : 'No se pudo abrir tu página. Revisa tu conexión y vuelve a cargarla.',
        ),
      )
  }, [vuelta])

  /** Terminó su sesión (dura una hora) o eligió salir. */
  async function salir(motivo = '') {
    setAviso(motivo)
    if (!motivo) await api.publico('/portal/salir/', {}).catch(() => null)
    setDatos(null)
    setVuelta((v) => v + 1)
  }

  return (
    <>
      <Encabezado titulo="FIME Unidad Norte" />
      {datos?.alumno ? (
        datos.privacidad?.aviso ? (
          <PorLeer aviso={datos.privacidad.aviso} onCambio={setDatos} onSalir={salir} />
        ) : (
          <MiPagina datos={datos} onCambio={setDatos} onSalir={salir} />
        )
      ) : (
        <main className="contenido portada">
          {datos ? (
            <Entrar
              correo={datos.correo}
              aviso={aviso}
              onEntrar={(d) => {
                setAviso('')
                setDatos(d)
              }}
            />
          ) : (
            <p role="status">{aviso || 'Cargando…'}</p>
          )}
        </main>
      )}
    </>
  )
}

interface EntrarProps {
  /** El sistema puede mandarle su código por correo. */
  correo: boolean
  aviso: string
  onEntrar: Guardar
}

function Entrar({ correo, aviso, onEntrar }: EntrarProps) {
  const [nueva, setNueva] = useState(false) // va a crear su contraseña
  const [datos, setDatos] = useState({ matricula: '', codigo: '', contrasena: '' })
  const [errores, setErrores] = useState({ general: '', campos: {} as Record<string, string> })
  const [enviando, setEnviando] = useState(false)
  const [mandado, setMandado] = useState(false)
  const poner = (cambio: Partial<typeof datos>) => setDatos({ ...datos, ...cambio })

  async function hacer(accion: () => Promise<void>) {
    setEnviando(true)
    setErrores({ general: '', campos: {} })
    try {
      await accion()
    } catch (e) {
      setErrores(
        e instanceof ApiError && e.status === 429
          ? { general: 'Demasiados intentos. Prueba de nuevo más tarde.', campos: {} }
          : erroresDeFormulario(e),
      )
    }
    setEnviando(false)
  }

  function enviar(e: FormEvent) {
    e.preventDefault()
    const { codigo, ...suyos } = datos
    void hacer(async () =>
      onEntrar(
        await api.publico<PaginaDeAlumno>(
          nueva ? '/portal/contrasena/' : '/portal/entrar/',
          nueva ? { ...suyos, codigo } : suyos,
        ),
      ),
    )
  }

  const mandar = () =>
    hacer(async () => {
      await api.publico('/portal/codigo/', { matricula: datos.matricula })
      setMandado(true)
    })

  return (
    <>
      <div>
        <h1>{nueva ? 'Crea tu contraseña' : 'Tu página de alumno'}</h1>
        {aviso && (
          <p className="aviso alerta" role="status">
            {aviso}
          </p>
        )}
        {nueva && (
          <p>
            Usa el código del papel que te dio la Facultad. Si no lo tienes o ya venció, pide otro
            en la ventanilla de tu secretaria, con tu credencial
            {correo && ', o que te llegue al correo que tienes registrado'}.
          </p>
        )}
        <form onSubmit={enviar}>
          <Campo etiqueta="Matrícula" error={errores.campos.matricula}>
            <input
              value={datos.matricula}
              onChange={(e) => poner({ matricula: e.target.value })}
              autoComplete="username"
              inputMode="numeric"
              maxLength={20}
              required
            />
          </Campo>
          {nueva && (
            <>
              {correo && (
                <button
                  className="btn secundario"
                  type="button"
                  disabled={enviando || !datos.matricula.trim()}
                  onClick={() => void mandar()}
                >
                  Mandarme el código por correo
                </button>
              )}
              {mandado && (
                <p role="status">
                  Si tu matrícula tiene un correo registrado, ahí te llega en unos minutos.
                </p>
              )}
              <Campo etiqueta="Código de 8 números" error={errores.campos.codigo}>
                <input
                  value={datos.codigo}
                  onChange={(e) => poner({ codigo: e.target.value.replace(/\D/g, '').slice(0, 8) })}
                  autoComplete="one-time-code"
                  inputMode="numeric"
                  required
                />
              </Campo>
            </>
          )}
          <Campo
            etiqueta={nueva ? 'Tu contraseña nueva' : 'Contraseña'}
            ayuda={nueva ? 'Al menos 8 caracteres, y que no sean solo números.' : undefined}
            error={errores.campos.contrasena}
          >
            <input
              type="password"
              value={datos.contrasena}
              onChange={(e) => poner({ contrasena: e.target.value })}
              autoComplete={nueva ? 'new-password' : 'current-password'}
              maxLength={128}
              required
            />
          </Campo>
          {errores.general && (
            <p className="error" role="alert">
              {errores.general}
            </p>
          )}
          <button className="btn" disabled={enviando}>
            {enviando ? 'Un momento…' : nueva ? 'Guardarla y entrar' : 'Entrar'}
          </button>
        </form>
        <button
          className="btn secundario"
          onClick={() => {
            setNueva(!nueva)
            setErrores({ general: '', campos: {} })
            poner({ contrasena: '' })
          }}
        >
          {nueva ? 'Ya tengo contraseña' : 'Es mi primera vez, o la olvidé'}
        </button>
        <p>
          ¿No eres alumno? <Link to="/servicios">Ver servicios para exalumnos y externos</Link>
        </p>
        <AvisoPrivacidad />
      </div>
      <Circuito
        pasos={[
          {
            contacto: nueva ? 'cerrado' : 'abierto',
            titulo: 'Entras con tu matrícula',
            contenido: <p>La primera vez creas tu contraseña con un código.</p>,
          },
          { contacto: 'apagado', titulo: 'Pides tu constancia' },
          { contacto: 'apagado', titulo: 'La pagas con tu ficha' },
          { contacto: 'apagado', titulo: 'La descargas aquí mismo' },
        ]}
      />
    </>
  )
}

interface MiPaginaProps {
  datos: PaginaDeAlumno
  onCambio: Guardar
  onSalir: (motivo?: string) => Promise<void>
}

/** El aviso de privacidad, antes de seguir: la primera vez y cada que cambia. */
function PorLeer({
  aviso,
  onCambio,
  onSalir,
}: Omit<MiPaginaProps, 'datos'> & { aviso: AvisoDePrivacidad }) {
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)

  async function seguir() {
    setEnviando(true)
    try {
      onCambio(await api.publico<PaginaDeAlumno>('/privacidad/mis-datos/enterado/', {}))
    } catch (e) {
      if (e instanceof ApiError && e.status === 401)
        return void onSalir('Tu sesión terminó. Vuelve a entrar para continuar.')
      setError(primerMensaje(e))
      setEnviando(false)
    }
  }

  return (
    <main className="contenido medio">
      <h1>Aviso de privacidad</h1>
      <TextoDelAviso aviso={aviso} />
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="acciones">
        <button className="btn" disabled={enviando} onClick={() => void seguir()}>
          Ya lo leí, seguir
        </button>
        <button className="btn secundario" onClick={() => void onSalir()}>
          Salir
        </button>
      </div>
    </main>
  )
}

const YA_NO: Partial<Record<EstadoAlumno, string>> = {
  egresado: 'Ya egresaste',
  baja: 'Estás de baja',
}

type PestanaAlumno = 'pagar' | 'tramites' | 'avisos' | 'datos'

const ESTADO_PRESTAMO_ALUMNO: Record<string, string> = {
  prestado: 'En préstamo',
  devuelto: 'Devuelto',
  danado: 'Dañado',
  extraviado: 'Extraviado',
  resuelto: 'Resuelto',
}

function MiPagina({ datos, onCambio, onSalir }: MiPaginaProps) {
  const tienePorPagar = datos.debe.length > 0 || datos.fichas.length > 0
  const [pestana, setPestana] = useState<PestanaAlumno>(tienePorPagar ? 'pagar' : 'tramites')
  const conteoPagar = datos.debe.length + datos.fichas.length
  const avisos = datos.avisos ?? []
  const eventos = datos.eventos ?? []
  const prestamos = datos.prestamos ?? []
  const importantes = avisos.filter((a) => a.prioridad === 'importante')
  const conExtra = avisos.length > 0 || eventos.length > 0 || prestamos.length > 0
  const pestanas: { id: PestanaAlumno; etiqueta: string }[] = [
    { id: 'pagar', etiqueta: conteoPagar ? `Por pagar (${conteoPagar})` : 'Por pagar' },
    {
      id: 'tramites',
      etiqueta: datos.solicitudes.length
        ? `Mis trámites (${datos.solicitudes.length})`
        : 'Mis trámites',
    },
    ...(conExtra ? [{ id: 'avisos' as const, etiqueta: 'Avisos y talleres' }] : []),
    ...(datos.privacidad ? [{ id: 'datos' as const, etiqueta: 'Mis datos' }] : []),
  ]
  const actual = pestanas.some((p) => p.id === pestana) ? pestana : pestanas[0].id

  return (
    <main className="contenido medio">
      <div className="encabezado-seccion">
        <h1>Tu página</h1>
        <button className="btn secundario" onClick={() => void onSalir()}>
          Salir
        </button>
      </div>
      <p>
        {datos.alumno.nombre}, matrícula {datos.alumno.matricula}
      </p>
      {YA_NO[datos.alumno.estado] && (
        <p className="ayuda">
          {YA_NO[datos.alumno.estado]}, y tu cuenta sigue: aquí están tus documentos y tus pagos, y
          lo que todavía se te ofrece.
        </p>
      )}
      {importantes.map((a) => (
        <article key={a.id} className="aviso-oficial importante">
          <h3>
            <span className="etiqueta beca">Importante</span> {a.titulo}
          </h3>
          <p className="texto-libre">{a.cuerpo}</p>
        </article>
      ))}
      <div className="pestanas" role="tablist" aria-label="Secciones de tu página">
        {pestanas.map((p) => (
          <button
            key={p.id}
            type="button"
            role="tab"
            aria-selected={actual === p.id}
            className={actual === p.id ? 'chip activo' : 'chip'}
            onClick={() => setPestana(p.id)}
          >
            {p.etiqueta}
          </button>
        ))}
      </div>
      {actual === 'pagar' && (
        <div role="tabpanel" aria-label="Por pagar">
          {datos.debe.length > 0 && <Debe datos={datos} onCambio={onCambio} onSalir={onSalir} />}
          {datos.al_corriente && <p className="aviso">Vas al corriente: no debes nada.</p>}
          {!datos.debe.length && !datos.al_corriente && !datos.fichas.length && (
            <p className="vacio">No tienes pagos pendientes.</p>
          )}
          {datos.estado_de_cuenta && (
            <p>
              <a
                className="btn secundario"
                href={urlApi('/portal/cuenta/')}
                target="_blank"
                rel="noreferrer"
              >
                Abrir mi estado de cuenta
              </a>
            </p>
          )}
          {datos.fichas.length > 0 && (
            <section>
              <h2>Tus otros pagos</h2>
              <p className="ayuda">
                Te los cargó la Facultad: revisa que estén bien antes de pagar.
              </p>
              <ul className="derivaciones">
                {datos.fichas.map((f) => (
                  <li key={f.codigo}>
                    <Link to={`/avisar/${f.codigo}`}>{f.concepto}</Link>
                    <span>{pesos(f.monto)}</span>
                    <span className="entero">{comoVa(f)}</span>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      )}
      {actual === 'tramites' && (
        <div role="tabpanel" aria-label="Mis trámites">
          <Pedir datos={datos} onCambio={onCambio} onSalir={onSalir} />
          {datos.solicitudes.length > 0 && (
            <section>
              <h2>Lo que has pedido</h2>
              <ul className="derivaciones con-circuito">
                {datos.solicitudes.map((s) => (
                  <Pedido key={s.id} de={s} />
                ))}
              </ul>
            </section>
          )}
          {datos.servicios.length > 0 && (
            <section>
              <h2>Otros servicios</h2>
              <p className="ayuda">Pídelos en la ventanilla de tu secretaria.</p>
              <ListaDeServicios servicios={datos.servicios} />
            </section>
          )}
        </div>
      )}
      {actual === 'avisos' && conExtra && (
        <div role="tabpanel" aria-label="Avisos y talleres">
          {avisos.length > 0 && (
            <section>
              <h2>Avisos vigentes</h2>
              {avisos.map((a) => (
                <article
                  key={a.id}
                  className={
                    a.prioridad === 'importante' ? 'aviso-oficial importante' : 'aviso-oficial'
                  }
                >
                  <h3>{a.titulo}</h3>
                  <p className="texto-libre">{a.cuerpo}</p>
                  <p className="ayuda">Vigente hasta el {soloDia(a.hasta)}</p>
                </article>
              ))}
            </section>
          )}
          {eventos.length > 0 && (
            <section>
              <h2>Próximas fechas</h2>
              <ul className="derivaciones">
                {eventos.map((ev) => (
                  <li key={ev.id}>
                    <strong>{ev.titulo}</strong>
                    <span>
                      {ev.inicio === ev.fin
                        ? soloDia(ev.inicio)
                        : `${soloDia(ev.inicio)} – ${soloDia(ev.fin)}`}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          )}
          {prestamos.length > 0 && (
            <section>
              <h2>Material de laboratorios</h2>
              <ul className="derivaciones">
                {prestamos.map((p) => (
                  <li key={p.id}>
                    <strong>
                      {p.cantidad} × {p.material}
                    </strong>
                    <span>{p.taller}</span>
                    <span className="entero">
                      {ESTADO_PRESTAMO_ALUMNO[p.estado] ?? p.estado}. Límite:{' '}
                      {soloDia(p.fecha_limite)}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      )}
      {actual === 'datos' && datos.privacidad && (
        <div role="tabpanel" aria-label="Mis datos">
          <TusDatos suyos={datos.privacidad} onCambio={onCambio} onSalir={onSalir} />
        </div>
      )}
    </main>
  )
}

/** Lo que debe de cada ciclo: elige qué va a pagar y se hace su ficha. */
function Debe({ datos, onCambio, onSalir }: MiPaginaProps) {
  const navegar = useNavigate()
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)

  async function hacer(elegidos: object) {
    setEnviando(true)
    setError('')
    try {
      const nuevos = await api.publico<PaginaDeAlumno>('/portal/ficha/', elegidos)
      onCambio(nuevos)
      void navegar(`/avisar/${nuevos.fichas[0].codigo}`) // la más nueva va primero
    } catch (err) {
      if (err instanceof ApiError && err.status === 401)
        return void onSalir('Tu sesión terminó. Vuelve a entrar para continuar.')
      setError(primerMensaje(err))
      setEnviando(false)
    }
  }

  return (
    <section>
      <h2>Lo que debes</h2>
      <p className="ayuda">
        Elige qué vas a pagar y haz tu ficha. Si algo está mal, dilo en la ventanilla de tu
        secretaria.
      </p>
      <QueSePaga
        debe={datos.debe.map((d) => ({
          ...d,
          nombre: d.concepto,
          ayuda: datos.cuotas.includes(d.concepto)
            ? 'Ya se venció.'
            : d.limite
              ? `Tienes hasta el ${soloDia(d.limite)} para pagarla.`
              : undefined,
        }))}
        boton="Hacer mi ficha"
        enviando={enviando}
        onHacer={(elegidos) => void hacer(elegidos)}
      >
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
      </QueSePaga>
    </section>
  )
}

/** Lo que le toca hacer a él con esa ficha. */
function comoVa(ficha: AvisoDePago): string {
  if (ficha.situacion === 'por_rastrear') return 'La Facultad está revisando tu pago.'
  if (ficha.situacion === 'pagada') return 'Tu pago ya está validado.'
  if (ficha.situacion === 'vencida') return 'Se venció. Pide otra en ventanilla.'
  if (ficha.rechazo) return 'No se pudo validar tu pago. Ábrela para ver por qué.'
  if (ficha.objecion) return 'Dijiste que algo está mal: la Facultad lo va a revisar.'
  return ficha.revisada
    ? 'Falta que la pagues.'
    : 'Falta que digas si está bien lo que se te cobra.'
}

/** Un documento que pidió: en qué va y qué sigue. */
function Pedido({ de: s }: { de: SolicitudDeAlumno }) {
  const paga: Contacto[] = s.lleva_pago ? ['apagado'] : []
  const contactos: Record<SolicitudDeAlumno['situacion'], Contacto[]> = {
    pedida: ['cerrado', 'abierto', ...paga, 'apagado'],
    por_pagar: ['cerrado', 'cerrado', 'abierto', 'apagado'],
    lista: ['cerrado', 'cerrado', ...paga.map(() => 'cerrado' as const), 'cerrado'],
    rechazada: ['cerrado', 'fundido', ...paga, 'apagado'],
  }
  return (
    <li>
      <strong>{s.tipo}</strong>
      <span>{haceCuanto(s.creada)}</span>
      <CircuitoCorto contactos={contactos[s.situacion]} />
      <span className="entero">
        {s.situacion === 'pedida' && 'Ya lo tiene tu secretaria.'}
        {s.situacion === 'rechazada' && `No se pudo hacer: ${s.rechazo}`}
        {s.situacion === 'por_pagar' &&
          (s.ficha ? comoVa(s.ficha) : 'Ya está hecho. Falta tu ficha: te la hace tu secretaria.')}
      </span>
      {s.situacion === 'lista' && s.documento && (
        <span className="entero">
          <a className="btn" href={urlApi(`/portal/documentos/${s.documento}/`)}>
            Descargarlo
          </a>
        </span>
      )}
      {s.situacion === 'por_pagar' && s.ficha && (
        <span className="entero">
          <Link className="btn secundario" to={`/avisar/${s.ficha.codigo}`}>
            Abrir mi ficha de pago
          </Link>
        </span>
      )}
    </li>
  )
}

function Pedir({ datos, onCambio, onSalir }: MiPaginaProps) {
  const [tipoId, setTipoId] = useState('')
  const [campos, setCampos] = useState<Record<string, string>>({})
  const [errores, setErrores] = useState<Record<string, string>>({})
  const [enviando, setEnviando] = useState(false)
  const [listo, setListo] = useState(false)
  const tipo = datos.tipos.find((t) => String(t.id) === tipoId)

  function elegir(id: string) {
    setTipoId(id)
    setCampos(valoresIniciales(datos.tipos.find((t) => String(t.id) === id)?.campos ?? []))
    setErrores({})
    setListo(false)
  }

  async function pedir(e: FormEvent) {
    e.preventDefault()
    setEnviando(true)
    setErrores({})
    try {
      onCambio(
        await api.publico<PaginaDeAlumno>('/portal/pedir/', { tipo: Number(tipoId), campos }),
      )
      elegir('')
      setListo(true)
    } catch (err) {
      if (err instanceof ApiError && err.status === 401)
        return void onSalir('Tu sesión terminó. Vuelve a entrar para continuar.')
      setErrores(err instanceof ApiError ? err.campos() : { general: 'Revisa tu conexión.' })
    }
    setEnviando(false)
  }

  return (
    <section>
      <h2>Pedir un documento</h2>
      {datos.cuotas.length > 0 ? (
        <p className="aviso alerta">
          Primero paga lo que debes: {datos.cuotas.join('; ')}. Si ya pagaste, espera a que
          validemos tu pago.
        </p>
      ) : datos.tipos.length === 0 ? (
        <p className="vacio">Por ahora no hay documentos para pedir en línea.</p>
      ) : (
        <form className="formulario" onSubmit={(e) => void pedir(e)}>
          <label>
            ¿Qué necesitas?
            <select value={tipoId} required onChange={(e) => elegir(e.target.value)}>
              <option value="">Selecciona…</option>
              {datos.tipos.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.nombre}
                </option>
              ))}
            </select>
            {(errores.tipo || errores.matricula) && (
              <span className="error">{errores.tipo || errores.matricula}</span>
            )}
          </label>
          {tipo?.campos.map((c) => (
            <CampoDinamico
              key={`${tipo.id}-${c.clave}`}
              campo={c}
              valor={campos[c.clave] ?? ''}
              duracion={datos.duracion || undefined}
              error={errores[`campos.${c.clave}`]}
              onChange={(v) => setCampos({ ...campos, [c.clave]: v })}
            />
          ))}
          {tipo && (
            <p className="ayuda">
              Tu nombre, tu carrera y lo demás ya los tenemos.{' '}
              {tipo.lleva_pago ? 'Lo pagas cuando esté hecho.' : 'Este documento no tiene costo.'}
            </p>
          )}
          {tipo?.lleva_pago && <AvisoBeca />}
          {errores.general && (
            <p className="error" role="alert">
              {errores.general}
            </p>
          )}
          {listo && (
            <p className="aviso" role="status">
              Listo, ya lo tiene tu secretaria. Aquí mismo ves en qué va.
            </p>
          )}
          <button className="btn" disabled={enviando}>
            {enviando ? 'Enviando…' : 'Pedirlo'}
          </button>
        </form>
      )}
    </section>
  )
}

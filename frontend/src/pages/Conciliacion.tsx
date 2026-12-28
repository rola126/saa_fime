import { useRef, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario, listaDeErrores, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { alReves, consultaReporte, periodoDe } from '../api/reportes'
import type { Periodo } from '../api/reportes'
import type {
  Apartado,
  CargaDelBanco,
  Conciliacion as Estado,
  DepositoConciliado,
  DepositoLibre,
  DepositoPorDevolver,
  FichaCorta,
} from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import { Cifra, Conciliados, Renglon } from '../components/DelBanco'
import Salidas from '../components/Salidas'
import CamposPeriodo from '../components/administracion/CamposPeriodo'
import { Campo } from '../components/administracion/Formulario'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { usa } from '../modulos'
import { comoCampo, soloDia } from '../utils/fecha'
import { pesos } from '../utils/pesos'

const PORQUE: Record<DepositoLibre['porque'], string> = {
  folio: 'El depósito trae el folio o la clave que dio.',
  referencia: 'El depósito trae su número de ficha.',
  matricula: 'El depósito trae su matrícula.',
  nombre: 'El depósito trae su nombre.',
  validado: 'Ya se validó, con ese día y ese monto.',
  monto: 'Solo coincide el monto: compáralo con su ticket.',
  varias: 'Puede ser de más de uno: búscalo tú.',
  '': 'No se sabe de quién es.',
}
const AJENO = 'ajeno' // lo que se elige si el ingreso no tiene ficha
const esApartado = (elegida: string): elegida is Apartado =>
  elegida === 'sin_identificar' || elegida === 'por_devolver'

/** Los movimientos del banco: lo que entró, con su ficha, y lo que salió, con su factura. */
export default function Conciliacion() {
  const { perfil } = useAuth()
  const [periodo, setPeriodo] = useState(() => periodoDe('mes'))
  const [salio, setSalio] = useState(false)
  const [subidas, setSubidas] = useState(0)
  const avisar = useAvisar()
  const Lado = salio ? Salidas : Entradas
  const ampliarPeriodo = (fecha: string) =>
    setPeriodo((p) => ({
      desde: !p.desde || fecha < p.desde ? fecha : p.desde,
      hasta: !p.hasta || fecha > p.hasta ? fecha : p.hasta,
    }))

  return (
    <>
      <h1>Conciliación</h1>
      <p className="ayuda">
        Un pago se concilia cuando aparece en la cuenta del banco. Puedes subir los movimientos en
        Excel o CSV, o conciliar manualmente movimiento por movimiento. El saldo no se guarda.
      </p>
      <SubirMovimientos
        onSubidos={(r) => {
          const salidas = r.salidas > 0 ? ` Pagos que salieron: ${r.salidas}.` : ''
          avisar(`Depósitos agregados: ${r.nuevos}.${salidas} Ya estaban: ${r.repetidos}.`)
          setPeriodo({ desde: r.desde, hasta: r.hasta })
          setSubidas(subidas + 1)
        }}
      />
      {usa(perfil, 'compras') && (
        <div className="herramientas">
          <div className="chips" role="group" aria-label="Qué movimientos ver">
            {[false, true].map((es) => (
              <button
                key={String(es)}
                className={salio === es ? 'chip activo' : 'chip'}
                aria-pressed={salio === es}
                onClick={() => setSalio(es)}
              >
                {es ? 'Lo que salió' : 'Lo que entró'}
              </button>
            ))}
          </div>
        </div>
      )}
      <CamposPeriodo periodo={periodo} onCambio={setPeriodo} />
      {!alReves(periodo) && (
        <Lado key={subidas} periodo={periodo} onFechaRegistrada={ampliarPeriodo} />
      )}
    </>
  )
}

/** Los ingresos de la cuenta: el sistema propone de quién es cada uno y la persona concilia. */
function Entradas({
  periodo,
  onFechaRegistrada,
}: {
  periodo: Periodo
  onFechaRegistrada?: (fecha: string) => void
}) {
  const consulta = consultaReporte(periodo.desde, periodo.hasta, '')
  const { datos, error, enCurso, recargar } = useDatos<Estado>(
    `/pagos/conciliacion/${consulta}`,
    'No se pudo cargar la conciliación.',
  )
  return (
    <>
      {error && <p className="error">{error}</p>}
      {datos && (
        <div className={enCurso ? 'resultado cargando' : 'resultado'}>
          <h2>Lo que entró a la cuenta</h2>
          <p>
            {datos.ultimo
              ? `El último depósito registrado es del ${soloDia(datos.ultimo)}.`
              : 'Todavía no se registra ningún movimiento del banco.'}
          </p>
          <RegistrarDepositoManual
            onRegistrado={(fecha) => {
              onFechaRegistrada?.(fecha)
              recargar()
            }}
          />
          {datos.ultimo && (
            <>
              <div className="cifras">
                <Cifra de="Ingresos" cobrado={datos.banco} />
                <Cifra de="Conciliado" cobrado={datos.conciliado} />
                <Cifra de="Por conciliar" cobrado={datos.falta} />
                {datos.apartado.pagos > 0 && <Cifra de="Apartado" cobrado={datos.apartado} />}
              </div>
              {datos.por_conciliar.length === 0 ? (
                <p className="vacio">No falta conciliar ninguno en estas fechas.</p>
              ) : (
                <Tabla>
                  {datos.por_conciliar.map((d) => (
                    <Deposito key={d.id} deposito={d} fichas={datos.fichas} onCambio={recargar} />
                  ))}
                </Tabla>
              )}
              {datos.conciliado.pagos > 0 && (
                <Conciliados<DepositoConciliado>
                  key={consulta}
                  ruta="/pagos/depositos/"
                  titulo="Depósito"
                  deQue="De quién es"
                  periodo={periodo}
                  cuantos={datos.conciliado.pagos}
                  nombre={(d) => d.alumno || d.concepto || `Devuelto: ${d.nota}`}
                  enlace={(d) => (d.ficha ? `/pagos/${d.ficha}` : null)}
                  deshecho={(d) =>
                    d.ficha
                      ? 'La ficha sigue validada: si no se pagó, anúlala.'
                      : d.apartado && 'Vuelve a estar por devolver.'
                  }
                  onCambio={recargar}
                />
              )}
              {datos.sin_identificar.length > 0 && (
                <>
                  <h2>Sin identificar</h2>
                  <p className="ayuda">
                    De cualquier fecha. El sistema los sigue comparando: si llega el aviso o la
                    ficha de alguien que coincida, lo propone aquí.
                  </p>
                  <Tabla>
                    {datos.sin_identificar.map((d) => (
                      <Deposito key={d.id} deposito={d} fichas={datos.fichas} onCambio={recargar} />
                    ))}
                  </Tabla>
                </>
              )}
              {datos.por_devolver.length > 0 && (
                <>
                  <h2>Por devolver</h2>
                  <p className="ayuda">
                    De cualquier fecha. El dinero se regresa desde el banco, no desde aquí: cuando
                    registres los movimientos, liga cada uno con su salida.
                  </p>
                  <Tabla>
                    {datos.por_devolver.map((d) => (
                      <PorDevolver key={d.id} deposito={d} onCambio={recargar} />
                    ))}
                  </Tabla>
                </>
              )}
            </>
          )}
          <h2>Solo validados</h2>
          <p className="ayuda">
            Alguien revisó que se pagaron, pero todavía no se ligan con un depósito del banco.
            Puedes subir el archivo o conciliarlos manualmente.
          </p>
          {datos.sin_conciliar.length === 0 ? (
            <p className="vacio">No hay ninguno en estas fechas.</p>
          ) : (
            <>
              <div className="cifras">
                <Cifra de="Sin conciliar" cobrado={datos.validado} />
              </div>
              <table className="tabla-responsiva">
                <thead>
                  <tr>
                    <th>Alumno</th>
                    <th>Concepto</th>
                    <th>Fecha</th>
                    <th>Monto</th>
                    <th>Folio o clave</th>
                    <th>Acción</th>
                  </tr>
                </thead>
                <tbody>
                  {datos.sin_conciliar.map((p) => (
                    <FilaSoloValidado
                      key={p.id}
                      ficha={p}
                      onConciliado={(fecha) => {
                        onFechaRegistrada?.(fecha)
                        recargar()
                      }}
                    />
                  ))}
                </tbody>
              </table>
            </>
          )}
        </div>
      )}
    </>
  )
}

function RegistrarDepositoManual({ onRegistrado }: { onRegistrado: (fecha: string) => void }) {
  const [abierto, setAbierto] = useState(false)
  const [fecha, setFecha] = useState(() => comoCampo())
  const [monto, setMonto] = useState('')
  const [descripcion, setDescripcion] = useState('')
  const [guardando, setGuardando] = useState(false)
  const [error, setError] = useState('')
  const avisar = useAvisar()

  async function guardar(e: FormEvent) {
    e.preventDefault()
    setGuardando(true)
    setError('')
    try {
      await api.post('/pagos/depositos/', { fecha, monto, descripcion: descripcion.trim() })
      avisar('Depósito manual registrado.')
      setMonto('')
      setDescripcion('')
      setAbierto(false)
      onRegistrado(fecha)
    } catch (err) {
      setError(primerMensaje(err))
    } finally {
      setGuardando(false)
    }
  }

  if (!abierto) {
    return (
      <p className="acciones">
        <button className="btn secundario pequeno" type="button" onClick={() => setAbierto(true)}>
          Registrar depósito manual
        </button>
      </p>
    )
  }

  return (
    <form className="edicion edicion-campos" onSubmit={(e) => void guardar(e)}>
      <Campo etiqueta="Fecha en el banco">
        <input
          type="date"
          required
          max={comoCampo()}
          value={fecha}
          onChange={(e) => setFecha(e.target.value)}
        />
      </Campo>
      <Campo etiqueta="Monto">
        <input
          type="number"
          step="0.01"
          min="0.01"
          required
          value={monto}
          onChange={(e) => setMonto(e.target.value)}
        />
      </Campo>
      <Campo etiqueta="Descripción o referencia del banco">
        <input
          type="text"
          required
          maxLength={500}
          value={descripcion}
          onChange={(e) => setDescripcion(e.target.value)}
          placeholder="Ej. SPEI rastreo o depósito en ventanilla"
        />
      </Campo>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="acciones">
        <button className="btn" disabled={guardando}>
          Guardar depósito
        </button>
        <button
          type="button"
          className="btn secundario"
          onClick={() => {
            setAbierto(false)
            setError('')
          }}
        >
          Cancelar
        </button>
      </div>
    </form>
  )
}

function FilaSoloValidado({
  ficha: p,
  onConciliado,
}: {
  ficha: FichaCorta
  onConciliado: (fecha: string) => void
}) {
  const [abierto, setAbierto] = useState(false)
  const [fecha, setFecha] = useState(p.validado ?? comoCampo())
  const [descripcion, setDescripcion] = useState(p.clave)
  const [guardando, setGuardando] = useState(false)
  const [error, setError] = useState('')
  const avisar = useAvisar()

  async function confirmar(e: FormEvent) {
    e.preventDefault()
    setGuardando(true)
    setError('')
    try {
      await api.post('/pagos/depositos/conciliar-manual/', {
        ficha: p.id,
        fecha,
        descripcion: descripcion.trim(),
      })
      avisar('Pago conciliado manualmente.')
      setAbierto(false)
      onConciliado(fecha)
    } catch (err) {
      setError(primerMensaje(err))
    } finally {
      setGuardando(false)
    }
  }

  return (
    <tr>
      <td data-label="Alumno">
        <Link to={`/pagos/${p.id}`}>{p.alumno}</Link>
        <span className="sub">{p.matricula}</span>
      </td>
      <td data-label="Concepto">{p.concepto}</td>
      <td data-label="Fecha">{p.validado && soloDia(p.validado)}</td>
      <td data-label="Monto">{pesos(p.monto)}</td>
      <td data-label="Folio o clave">{p.clave}</td>
      <td data-label="Acción">
        {abierto ? (
          <form className="edicion edicion-campos" onSubmit={(e) => void confirmar(e)}>
            <Campo etiqueta="Fecha en el banco">
              <input
                type="date"
                required
                max={comoCampo()}
                value={fecha}
                onChange={(e) => setFecha(e.target.value)}
              />
            </Campo>
            <Campo etiqueta="Referencia del banco (opcional)">
              <input
                type="text"
                maxLength={500}
                value={descripcion}
                onChange={(e) => setDescripcion(e.target.value)}
              />
            </Campo>
            {error && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
            <div className="acciones">
              <button className="btn pequeno" disabled={guardando}>
                Confirmar
              </button>
              <button
                type="button"
                className="btn secundario pequeno"
                onClick={() => {
                  setAbierto(false)
                  setError('')
                }}
              >
                Cancelar
              </button>
            </div>
          </form>
        ) : (
          <button className="btn secundario pequeno" type="button" onClick={() => setAbierto(true)}>
            Conciliar manual
          </button>
        )}
      </td>
    </tr>
  )
}

function Tabla({ children }: { children: ReactNode }) {
  return (
    <table className="tabla-responsiva en-bloque">
      <thead>
        <tr>
          <th>Depósito</th>
          <th>Monto</th>
          <th>De quién es</th>
        </tr>
      </thead>
      <tbody>{children}</tbody>
    </table>
  )
}

function SubirMovimientos({ onSubidos }: { onSubidos: (r: CargaDelBanco) => void }) {
  const [archivo, setArchivo] = useState<File | null>(null)
  const [subiendo, setSubiendo] = useState(false)
  const [errores, setErrores] = useState<string[]>([])
  const entrada = useRef<HTMLInputElement>(null)

  async function subir(e: FormEvent) {
    e.preventDefault()
    if (!archivo) return
    setSubiendo(true)
    setErrores([])
    try {
      const formulario = new FormData()
      formulario.append('archivo', archivo)
      const r = await api.postForm<CargaDelBanco>('/pagos/conciliacion/', formulario)
      setArchivo(null)
      if (entrada.current) entrada.current.value = ''
      if (r.sin_fecha.length > 0)
        setErrores([
          `No se entendió la fecha de estos renglones y no se guardaron: ${r.sin_fecha.join(', ')}.`,
        ])
      onSubidos(r)
    } catch (err) {
      setErrores(listaDeErrores(err, 'archivo'))
    } finally {
      setSubiendo(false)
    }
  }

  return (
    <>
      <form className="herramientas" onSubmit={subir}>
        <label>
          Movimientos del banco
          <input
            ref={entrada}
            type="file"
            accept=".csv,.txt,.xls,.xlsx"
            onChange={(e) => {
              setArchivo(e.target.files?.[0] ?? null)
              setErrores([])
            }}
          />
        </label>
        <button className="btn" disabled={!archivo || subiendo}>
          {subiendo ? 'Subiendo…' : 'Subir movimientos'}
        </button>
      </form>
      {errores.length > 0 && (
        <ul className="errores-texto" role="alert">
          {errores.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      )}
    </>
  )
}

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }
const enTexto = (f: FichaCorta) =>
  `${f.alumno}${f.matricula && `, ${f.matricula}`}: ${f.concepto}, ${pesos(f.monto)}${f.validado ? `, validado el ${soloDia(f.validado)}` : ''}`

interface DepositoProps {
  deposito: DepositoLibre
  fichas: FichaCorta[]
  onCambio: () => void
}

/** Un depósito: de quién parece ser, con su botón; o se busca, o se escribe qué fue. */
function Deposito({ deposito: d, fichas, onCambio }: DepositoProps) {
  const [buscando, setBuscando] = useState(false)
  const [elegida, setElegida] = useState('')
  const [motivo, setMotivo] = useState('')
  const [concepto, setConcepto] = useState('')
  const [nota, setNota] = useState(d.nota)
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)
  const avisar = useAvisar()
  const porValidar = fichas.filter((f) => !f.validado)
  // Lo ya validado solo puede ser este depósito si es del mismo monto.
  const validadas = fichas.filter((f) => f.validado && f.monto === d.monto)
  const propuesta = fichas.find((f) => f.id === d.propuesta)

  async function apartar(como: Apartado) {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    try {
      await api.post(`/pagos/depositos/${d.id}/apartar/`, { como, nota })
      avisar(como === 'por_devolver' ? 'Quedó por devolver.' : 'Quedó sin identificar.')
      onCambio()
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  async function conciliar(cuerpo: { ficha: number; motivo: string } | { concepto: string }) {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    try {
      await api.post(`/pagos/depositos/${d.id}/conciliar/`, cuerpo)
      avisar('Quedó conciliado.')
      onCambio()
    } catch (e) {
      const nuevos = erroresDeFormulario(e)
      setErrores(nuevos)
      // No cuadra con la propuesta: se abre el formulario para escribir por qué se acepta.
      if (nuevos.campos.motivo && 'ficha' in cuerpo) {
        setElegida(String(cuerpo.ficha))
        setBuscando(true)
      }
      setGuardando(false)
    }
  }

  async function eliminar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    try {
      await api.delete(`/pagos/depositos/${d.id}/`)
      avisar('Depósito manual eliminado.')
      onCambio()
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <tr>
      <Renglon titulo="Depósito" de={d} />
      <td data-label="De quién es">
        {d.nota && <div>{d.nota}</div>}
        {propuesta && !buscando && <strong>{enTexto(propuesta)}</strong>}
        {!buscando && d.alumno && (
          <span className="sub">
            Trae la matrícula de {d.alumno.nombre}, {d.alumno.matricula}, pero no hay una ficha suya
            por ese monto: búscala por su nombre o pide que se la hagan.
          </span>
        )}
        {!buscando && !d.alumno && (
          <span className="sub">
            {PORQUE[propuesta || !d.propuesta ? d.porque : '']}
            {propuesta && !propuesta.validado && ' Falta validarlo: al conciliarlo queda validado.'}
          </span>
        )}
        {buscando ? (
          <form
            className="edicion edicion-campos"
            aria-label="Conciliar el depósito"
            onSubmit={(e) => {
              e.preventDefault()
              if (esApartado(elegida)) return void apartar(elegida)
              void conciliar(elegida === AJENO ? { concepto } : { ficha: Number(elegida), motivo })
            }}
          >
            <Campo etiqueta="Ficha de pago" error={errores.campos.ficha}>
              <select
                value={elegida}
                onChange={(e) => {
                  setElegida(e.target.value)
                  setMotivo('')
                  setErrores(SIN_ERRORES)
                }}
                required
                autoFocus
              >
                <option value="">Elige la ficha</option>
                <option value={AJENO}>No tiene ficha</option>
                <option value="sin_identificar">Ya busqué y no se sabe de quién es</option>
                <option value="por_devolver">Hay que devolverlo</option>
                <Opciones titulo="Ya validados" fichas={validadas} />
                <Opciones titulo="Por validar" fichas={porValidar} />
              </select>
            </Campo>
            {elegida === AJENO && (
              <Campo etiqueta="¿Qué fue?" error={errores.campos.concepto}>
                <input
                  value={concepto}
                  maxLength={200}
                  onChange={(e) => setConcepto(e.target.value)}
                  required
                />
              </Campo>
            )}
            {esApartado(elegida) && (
              <Campo
                etiqueta={
                  elegida === 'por_devolver' ? '¿A quién y por qué?' : '¿Qué se sabe? (opcional)'
                }
                error={errores.campos.nota}
              >
                <input
                  value={nota}
                  maxLength={300}
                  onChange={(e) => setNota(e.target.value)}
                  required={elegida === 'por_devolver'}
                />
              </Campo>
            )}
            {(errores.campos.motivo || motivo) && (
              <Campo etiqueta="¿Por qué se acepta?" error={errores.campos.motivo}>
                <input
                  value={motivo}
                  maxLength={300}
                  onChange={(e) => setMotivo(e.target.value)}
                  required
                />
              </Campo>
            )}
            <div className="acciones">
              <button className="btn" disabled={guardando}>
                {esApartado(elegida) ? 'Apartar' : 'Conciliar'}
              </button>
              <button
                type="button"
                className="btn secundario"
                onClick={() => {
                  setBuscando(false)
                  setErrores(SIN_ERRORES)
                  setMotivo('')
                }}
              >
                Cancelar
              </button>
            </div>
          </form>
        ) : (
          <p className="acciones">
            {propuesta && (
              <button
                className="btn pequeno"
                disabled={guardando}
                onClick={() => void conciliar({ ficha: propuesta.id, motivo })}
              >
                Sí, es suyo
              </button>
            )}
            <button className="btn secundario pequeno" onClick={() => setBuscando(true)}>
              {propuesta ? 'Es de otro' : 'Buscar de quién es'}
            </button>
            {d.manual === true && (
              <button
                className="btn secundario pequeno"
                type="button"
                disabled={guardando}
                onClick={() => void eliminar()}
              >
                Eliminar
              </button>
            )}
          </p>
        )}
        {(errores.general || errores.campos.clave) && (
          <p className="error" role="alert">
            {errores.general || errores.campos.clave}
          </p>
        )}
      </td>
    </tr>
  )
}

/** Un depósito que hay que regresar: se cierra con la salida del banco que lo comprueba. */
function PorDevolver({
  deposito: d,
  onCambio,
}: {
  deposito: DepositoPorDevolver
  onCambio: () => void
}) {
  const [guardando, setGuardando] = useState(false)
  const avisar = useAvisar()

  async function hacer(que: string, cuerpo: object, listo: string) {
    setGuardando(true)
    try {
      await api.post(`/pagos/depositos/${d.id}/${que}/`, cuerpo)
      avisar(listo)
      onCambio()
    } catch (e) {
      avisar(primerMensaje(e), 'error')
      setGuardando(false)
    }
  }

  return (
    <tr>
      <Renglon titulo="Depósito" de={d} />
      <td data-label="De quién es">
        <strong>{d.nota}</strong>
        {d.salidas.length === 0 && (
          <span className="sub">
            Todavía no hay una salida del banco de ese monto en los movimientos que se han subido.
          </span>
        )}
        {d.salidas.map((s) => (
          <p className="acciones" key={s.id}>
            <span>
              Salió el {soloDia(s.fecha)}: {s.descripcion}
            </span>
            <button
              className="btn pequeno"
              disabled={guardando}
              onClick={() => void hacer('devolver', { salida: s.id }, 'Quedó como devuelto.')}
            >
              Sí, con esa se devolvió
            </button>
          </p>
        ))}
        <p className="acciones">
          <button
            className="btn secundario pequeno"
            disabled={guardando}
            onClick={() =>
              void hacer(
                'apartar',
                { como: 'sin_identificar', nota: d.nota },
                'Ya no se devuelve: quedó sin identificar.',
              )
            }
          >
            Ya no se devuelve
          </button>
        </p>
      </td>
    </tr>
  )
}

function Opciones({ titulo, fichas }: { titulo: string; fichas: FichaCorta[] }) {
  if (fichas.length === 0) return null
  return (
    <optgroup label={titulo}>
      {fichas.map((f) => (
        <option key={f.id} value={f.id}>
          {enTexto(f)}
        </option>
      ))}
    </optgroup>
  )
}

import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario, listaDeErrores, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { alReves, consultaReporte, periodoDe } from '../api/reportes'
import type { Periodo } from '../api/reportes'
import type {
  CargaDelBanco,
  Cobrado,
  Conciliacion as Estado,
  DepositoConciliado,
  DepositoLibre,
  FichaCorta,
  Pagina,
} from '../api/types'
import { useDatos } from '../api/useDatos'
import Paginacion from '../components/Paginacion'
import CamposPeriodo from '../components/administracion/CamposPeriodo'
import { Campo } from '../components/administracion/Formulario'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { soloDia } from '../utils/fecha'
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

/** Los ingresos de la cuenta: el sistema propone de quién es cada uno y la persona concilia. */
export default function Conciliacion() {
  const [periodo, setPeriodo] = useState(() => periodoDe('mes'))
  const { datos, error, enCurso, recargar } = useDatos<Estado>(
    alReves(periodo)
      ? null
      : `/pagos/conciliacion/${consultaReporte(periodo.desde, periodo.hasta, '')}`,
    'No se pudo cargar la conciliación.',
  )
  const avisar = useAvisar()

  return (
    <>
      <h1>Conciliación</h1>
      <p className="ayuda">
        Un pago se concilia cuando su depósito aparece en la cuenta del banco; mientras tanto, solo
        está validado. Baja del banco los movimientos en Excel y súbelos aquí: el sistema dice de
        quién parece ser cada ingreso y tú confirmas. Los retiros y el saldo no se guardan.
      </p>
      <SubirMovimientos
        onSubidos={(r) => {
          avisar(`Depósitos agregados: ${r.nuevos}. Ya estaban: ${r.repetidos}.`)
          setPeriodo({ desde: r.desde, hasta: r.hasta })
          recargar()
        }}
      />
      <CamposPeriodo periodo={periodo} onCambio={setPeriodo} />
      {error && <p className="error">{error}</p>}
      {datos && !alReves(periodo) && (
        <div className={enCurso ? 'resultado cargando' : 'resultado'}>
          <h2>En la cuenta del banco</h2>
          <p>
            {datos.ultimo
              ? `El último depósito subido es del ${soloDia(datos.ultimo)}.`
              : 'Todavía no se sube ningún movimiento del banco.'}
          </p>
          {datos.ultimo && (
            <>
              <div className="cifras">
                <Cifra de="Ingresos" cobrado={datos.banco} />
                <Cifra de="Conciliado" cobrado={datos.conciliado} />
                <Cifra de="Por conciliar" cobrado={datos.falta} />
              </div>
              {datos.por_conciliar.length === 0 ? (
                <p className="vacio">No falta conciliar ninguno en estas fechas.</p>
              ) : (
                <table className="tabla-responsiva en-bloque">
                  <thead>
                    <tr>
                      <th>Depósito</th>
                      <th>Monto</th>
                      <th>De quién es</th>
                    </tr>
                  </thead>
                  <tbody>
                    {datos.por_conciliar.map((d) => (
                      <Deposito key={d.id} deposito={d} fichas={datos.fichas} onCambio={recargar} />
                    ))}
                  </tbody>
                </table>
              )}
              {datos.conciliado.pagos > 0 && (
                <Conciliados
                  key={consultaReporte(periodo.desde, periodo.hasta, '')}
                  periodo={periodo}
                  cuantos={datos.conciliado.pagos}
                  onCambio={recargar}
                />
              )}
            </>
          )}
          <h2>Solo validados</h2>
          <p className="ayuda">
            Alguien revisó que se pagaron, pero su depósito no está en los movimientos que se han
            subido: no están conciliados.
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
                  </tr>
                </thead>
                <tbody>
                  {datos.sin_conciliar.map((p) => (
                    <tr key={p.id}>
                      <td data-label="Alumno">
                        <Link to={`/pagos/${p.id}`}>{p.alumno}</Link>
                        <span className="sub">{p.matricula}</span>
                      </td>
                      <td data-label="Concepto">{p.concepto}</td>
                      <td data-label="Fecha">{p.validado && soloDia(p.validado)}</td>
                      <td data-label="Monto">{pesos(p.monto)}</td>
                      <td data-label="Folio o clave">{p.clave}</td>
                    </tr>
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

function Cifra({ de, cobrado }: { de: string; cobrado: Cobrado }) {
  return (
    <div className="cifra">
      <strong>{pesos(cobrado.total)}</strong>
      <span>
        {de}: {cobrado.pagos}
      </span>
    </div>
  )
}

interface ConciliadosProps {
  periodo: Periodo
  cuantos: number
  onCambio: () => void
}

/** Lo ya conciliado en el periodo; se pide al abrirlo. */
function Conciliados({ periodo, cuantos, onCambio }: ConciliadosProps) {
  const [abierto, setAbierto] = useState(false)
  const [pagina, setPagina] = useState(1)
  const consulta = consultaReporte(periodo.desde, periodo.hasta, '')
  // `cuantos` no lo usa el servidor: al conciliar otro, cambia y se vuelve a pedir.
  const { datos, error } = useDatos<Pagina<DepositoConciliado>>(
    abierto
      ? `/pagos/depositos/${consulta}${consulta ? '&' : '?'}page=${pagina}&de=${cuantos}`
      : null,
    'No se pudo cargar lo conciliado.',
  )
  const avisar = useAvisar()

  async function deshacer(d: DepositoConciliado) {
    try {
      await api.post(`/pagos/depositos/${d.id}/deshacer/`, {})
      avisar(
        d.ficha
          ? 'Ya no está conciliado. La ficha sigue validada: si no se pagó, anúlala.'
          : 'Ya no está conciliado.',
      )
      setPagina(1)
      onCambio()
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  return (
    <details className="mes ancho" onToggle={(e) => setAbierto(e.currentTarget.open)}>
      <summary>
        <strong>Ver lo ya conciliado</strong>
      </summary>
      {error && <p className="error">{error}</p>}
      {datos && (
        <>
          <table className="tabla-responsiva en-bloque">
            <thead>
              <tr>
                <th>Depósito</th>
                <th>Monto</th>
                <th>De quién es</th>
              </tr>
            </thead>
            <tbody>
              {datos.results.map((d) => (
                <tr key={d.id}>
                  <td data-label="Depósito">
                    {soloDia(d.fecha)}
                    <span className="sub">{d.descripcion}</span>
                  </td>
                  <td data-label="Monto">{pesos(d.monto)}</td>
                  <td data-label="De quién es">
                    {d.ficha ? <Link to={`/pagos/${d.ficha}`}>{d.alumno}</Link> : d.concepto}
                    <span className="sub">
                      {d.conciliado_por
                        ? `Concilió ${d.conciliado_por}`
                        : 'Se concilió por su folio'}
                    </span>
                    <p className="acciones">
                      <button
                        className="btn secundario pequeno"
                        aria-label={`Deshacer la conciliación de ${d.alumno || d.concepto}`}
                        onClick={() => void deshacer(d)}
                      >
                        Deshacer
                      </button>
                    </p>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Paginacion pagina={pagina} total={datos.count} onCambio={setPagina} />
        </>
      )}
    </details>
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
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)
  const avisar = useAvisar()
  const porValidar = fichas.filter((f) => !f.validado)
  // Lo ya validado solo puede ser este depósito si es del mismo monto.
  const validadas = fichas.filter((f) => f.validado && f.monto === d.monto)
  const propuesta = fichas.find((f) => f.id === d.propuesta)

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

  return (
    <tr>
      <td data-label="Depósito">
        {soloDia(d.fecha)}
        <span className="sub">{d.descripcion}</span>
      </td>
      <td data-label="Monto">{pesos(d.monto)}</td>
      <td data-label="De quién es">
        {propuesta && !buscando && <strong>{enTexto(propuesta)}</strong>}
        {!buscando && (
          <span className="sub">
            {PORQUE[propuesta || !d.propuesta ? d.porque : '']}
            {propuesta && !propuesta.validado && ' Falta validarlo: al conciliarlo queda validado.'}
          </span>
        )}
        {buscando ? (
          <form
            className="edicion"
            aria-label="Conciliar el depósito"
            onSubmit={(e) => {
              e.preventDefault()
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
                Conciliar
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

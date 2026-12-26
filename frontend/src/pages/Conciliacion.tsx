import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario, listaDeErrores } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { alReves, consultaReporte, periodoDe } from '../api/reportes'
import type { CargaDelBanco, Conciliacion as Estado, DepositoLibre, FichaCorta } from '../api/types'
import { useDatos } from '../api/useDatos'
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
  a_mano: 'Ya se confirmó a mano, con ese día y ese monto.',
  monto: 'Solo coincide el monto: compáralo con su ticket.',
  varias: 'Puede ser de más de uno: búscalo tú.',
  '': 'No se sabe de quién es.',
}
const cuantos = (n: number) => `${n} ${n === 1 ? 'depósito' : 'depósitos'}`

/** Los depósitos que dio el banco contra los pagos: el sistema propone y la persona confirma. */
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
        Baja los movimientos de la cuenta en el banco, en Excel, y súbelos aquí. El sistema dice de
        quién parece ser cada depósito y tú confirmas; el renglón del banco queda guardado como
        evidencia de ese pago. Los retiros y el saldo no se guardan.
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
          <p>
            {datos.ultimo
              ? `El último depósito subido es del ${soloDia(datos.ultimo)}.`
              : 'Todavía no se sube ningún movimiento del banco.'}
          </p>
          {datos.ultimo && (
            <>
              <div className="cifras">
                <Cifra de="En el banco" {...datos.banco} />
                <Cifra de="Ya conciliado" {...datos.conciliado} />
                <Cifra de="Falta decir de quién es" {...datos.sin_dueno} />
              </div>
              <h2>Depósitos por conciliar</h2>
              {datos.libres.length === 0 ? (
                <p className="vacio">No falta ninguno en estas fechas.</p>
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
                    {datos.libres.map((d) => (
                      <Deposito key={d.id} deposito={d} estado={datos} onCambio={recargar} />
                    ))}
                  </tbody>
                </table>
              )}
              <h2>Pagos confirmados que no están en el banco</h2>
              {datos.sin_deposito.length === 0 ? (
                <p className="vacio">Todos tienen su depósito.</p>
              ) : (
                <>
                  <p className="ayuda">
                    Se confirmaron a mano y ningún depósito subido los comprueba. Revisa su folio y
                    su fecha; si fue un error, anúlalo en su ficha.
                  </p>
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
                      {datos.sin_deposito.map((p) => (
                        <tr key={p.id}>
                          <td data-label="Alumno">
                            <Link to={`/pagos/${p.id}`}>{p.alumno}</Link>
                            <span className="sub">{p.matricula}</span>
                          </td>
                          <td data-label="Concepto">{p.concepto}</td>
                          <td data-label="Fecha">{soloDia(p.fecha)}</td>
                          <td data-label="Monto">{pesos(p.monto)}</td>
                          <td data-label="Folio o clave">{p.clave}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </>
              )}
            </>
          )}
        </div>
      )}
    </>
  )
}

function Cifra({ de, pagos, total }: { de: string; pagos: number; total: string }) {
  return (
    <div className="cifra">
      <strong>{pesos(total)}</strong>
      <span>
        {de}: {cuantos(pagos)}
      </span>
    </div>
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
const enTexto = (f: FichaCorta) => `${f.alumno}, ${f.matricula}: ${f.concepto}, ${pesos(f.monto)}`

interface DepositoProps {
  deposito: DepositoLibre
  estado: Estado
  onCambio: () => void
}

/** Un depósito: de quién parece ser, con su botón; o se busca en la lista. */
function Deposito({ deposito: d, estado, onCambio }: DepositoProps) {
  const [buscando, setBuscando] = useState(false)
  const [elegida, setElegida] = useState('')
  const [motivo, setMotivo] = useState('')
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)
  const avisar = useAvisar()
  // Lo confirmado a mano solo puede ser este depósito si es del mismo día y monto.
  const confirmadas = estado.sin_deposito.filter((p) => p.fecha === d.fecha && p.monto === d.monto)
  const propuesta = [...estado.por_pagar, ...confirmadas].find((f) => f.id === d.propuesta)

  async function confirmar(ficha: number) {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    try {
      await api.post(`/pagos/depositos/${d.id}/`, { ficha, motivo })
      avisar('Depósito conciliado: esa ficha quedó pagada.')
      onCambio()
    } catch (e) {
      const nuevos = erroresDeFormulario(e)
      setErrores(nuevos)
      // No cuadra con la propuesta: se abre el formulario para escribir por qué se acepta.
      if (nuevos.campos.motivo) {
        setElegida(String(ficha))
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
          <span className="sub">{PORQUE[propuesta || !d.propuesta ? d.porque : '']}</span>
        )}
        {buscando ? (
          <form
            className="edicion"
            aria-label="De quién es el depósito"
            onSubmit={(e) => {
              e.preventDefault()
              void confirmar(Number(elegida))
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
                <option value="">Elige al alumno</option>
                <Opciones titulo="Por pagar" fichas={estado.por_pagar} />
                <Opciones titulo="Ya confirmadas a mano" fichas={confirmadas} />
              </select>
            </Campo>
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
                Es de este alumno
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
                onClick={() => void confirmar(propuesta.id)}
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

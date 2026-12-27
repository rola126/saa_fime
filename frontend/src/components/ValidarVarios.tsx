import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, api } from '../api/client'
import { primerMensaje } from '../api/errores'
import type { FichaDePago } from '../api/types'
import { comoCampo, haceCuanto } from '../utils/fecha'
import { pesos } from '../utils/pesos'
import { Cara } from './FotosTicket'
import { Campo, Casilla } from './administracion/Formulario'

interface Props {
  fichas: FichaDePago[]
  /** Se validaron esas; las demás siguen en la lista. */
  onValidadas: (cuantas: number) => void
}

interface Resultado {
  validadas: number[]
  /** Por ficha, por qué no se pudo. */
  errores: Record<string, Record<string, unknown>>
}

/** Los avisos de una página, juntos: se compara cada uno y se validan los que cuadran. */
export default function ValidarVarios({ fichas, onValidadas }: Props) {
  // Solo lo que cambió la persona: lo demás es lo que escribió quien pagó.
  const [escrito, setEscrito] = useState<Record<number, { clave?: string; fecha?: string }>>({})
  const [marcadas, setMarcadas] = useState<number[]>([])
  const [errores, setErrores] = useState<Record<string, string>>({})
  const [general, setGeneral] = useState('')
  const [enviando, setEnviando] = useState(false)

  const datosDe = (f: FichaDePago) => ({
    clave: f.folio_ticket,
    fecha: f.fecha_ticket ?? '',
    ...escrito[f.id],
  })
  const listas = fichas.filter((f) => marcadas.includes(f.id))
  const total = listas.reduce((suma, f) => suma + Number(f.monto), 0)

  async function validar() {
    setEnviando(true)
    setGeneral('')
    try {
      const r = await api.post<Resultado>('/pagos/fichas/varios/', {
        pagos: listas.map((f) => ({ ficha: f.id, ...datosDe(f) })),
      })
      setErrores(
        Object.fromEntries(
          Object.entries(r.errores).map(([id, e]) => [id, primerMensaje(new ApiError(400, e))]),
        ),
      )
      setMarcadas([])
      onValidadas(r.validadas.length)
    } catch (e) {
      setGeneral(primerMensaje(e))
    }
    setEnviando(false)
  }

  return (
    <form
      aria-label="Validar varios pagos"
      onSubmit={(e) => {
        e.preventDefault()
        void validar()
      }}
    >
      <p>
        Compara cada uno con su ticket o con el comprobante de su transferencia, y marca los que
        cuadran. Los demás se quedan aquí: ábrelos para rechazarlos o decir por qué se aceptan.
      </p>
      <ul className="derivaciones con-circuito">
        {fichas.map((f) => {
          const { clave, fecha } = datosDe(f)
          const poner = (cambio: { clave?: string; fecha?: string }) => {
            setEscrito({ ...escrito, [f.id]: { ...escrito[f.id], ...cambio } })
            // Si cambia un dato, se vuelve a comparar.
            setMarcadas(marcadas.filter((id) => id !== f.id))
          }
          return (
            <li key={f.id} aria-label={f.alumno.nombre}>
              <Link to={`/pagos/${f.id}`}>{f.alumno.nombre}</Link>
              <strong>{pesos(f.monto)}</strong>
              <span className="entero">
                {f.concepto}. {f.avisada && `Avisó ${haceCuanto(f.avisada)}, `}
                {f.fotos.length ? 'con ticket' : 'por SPEI'}
              </span>
              <div className="entero por-comparar">
                {f.fotos.length > 0 && (
                  <div className="caras">
                    {f.fotos.map((foto, i) => (
                      <Cara
                        key={foto}
                        ruta={`/pagos/fichas/${f.id}/fotos/${foto}/`}
                        nombre={`Foto ${i + 1} del ticket`}
                      />
                    ))}
                  </div>
                )}
                <div>
                  <Campo etiqueta="Folio o clave de rastreo">
                    <input
                      value={clave}
                      maxLength={40}
                      autoComplete="off"
                      spellCheck={false}
                      onChange={(e) => poner({ clave: e.target.value })}
                    />
                  </Campo>
                  <Campo etiqueta="Fecha del depósito">
                    <input
                      type="date"
                      value={fecha}
                      max={comoCampo()}
                      onChange={(e) => poner({ fecha: e.target.value })}
                    />
                  </Campo>
                  <Casilla
                    etiqueta={`Cuadra: folio, fecha y ${pesos(f.monto)}`}
                    marcada={marcadas.includes(f.id)}
                    deshabilitada={!clave.trim() || !fecha}
                    error={errores[f.id]}
                    onCambio={(si) =>
                      setMarcadas(si ? [...marcadas, f.id] : marcadas.filter((id) => id !== f.id))
                    }
                  />
                </div>
              </div>
            </li>
          )
        })}
      </ul>
      {general && (
        <p className="error" role="alert">
          {general}
        </p>
      )}
      <button className="btn" disabled={enviando || listas.length === 0}>
        {enviando
          ? 'Validando…'
          : listas.length === 0
            ? 'Marca los que cuadran'
            : `Validar ${listas.length} ${listas.length === 1 ? 'pago' : 'pagos'}, ${pesos(total)}`}
      </button>
    </form>
  )
}

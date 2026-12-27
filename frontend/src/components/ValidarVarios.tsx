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
  /** Se rechazó una ficha sin salir del modo en lote. */
  onRechazada?: () => void
}

interface Resultado {
  validadas: number[]
  /** Por ficha, por qué no se pudo. */
  errores: Record<string, Record<string, unknown>>
}

const MOTIVOS_COMUNES = [
  'La foto está borrosa o no se alcanza a leer.',
  'Falta el nombre, la matrícula o la firma en el ticket.',
  'El folio o la clave de rastreo no coincide.',
  'El monto no coincide con el de la ficha.',
]

type Filtro = 'todos' | 'spei' | 'ticket'

/** Los avisos de una página, juntos: se compara cada uno y se validan o rechazan aquí mismo. */
export default function ValidarVarios({ fichas, onValidadas, onRechazada }: Props) {
  // Solo lo que cambió la persona: lo demás es lo que escribió quien pagó.
  const [escrito, setEscrito] = useState<Record<number, { clave?: string; fecha?: string }>>({})
  const [marcadas, setMarcadas] = useState<number[]>([])
  const [filtro, setFiltro] = useState<Filtro>('todos')
  const [rechazando, setRechazando] = useState<number | null>(null)
  const [motivo, setMotivo] = useState('')
  const [errores, setErrores] = useState<Record<string, string>>({})
  const [general, setGeneral] = useState('')
  const [enviando, setEnviando] = useState(false)

  const visibles = fichas.filter((f) => {
    if (filtro === 'spei') return f.fotos.length === 0
    if (filtro === 'ticket') return f.fotos.length > 0
    return true
  })

  const datosDe = (f: FichaDePago) => ({
    clave: f.folio_ticket,
    fecha: f.fecha_ticket ?? '',
    ...escrito[f.id],
  })
  const listas = visibles.filter((f) => marcadas.includes(f.id))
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

  async function rechazar(id: number) {
    if (!motivo.trim()) {
      setErrores({ ...errores, [id]: 'Escribe o elige un motivo.' })
      return
    }
    setEnviando(true)
    setGeneral('')
    try {
      await api.post(`/pagos/fichas/${id}/rechazar/`, { motivo: motivo.trim() })
      setRechazando(null)
      setMotivo('')
      setMarcadas(marcadas.filter((m) => m !== id))
      onRechazada?.()
    } catch (e) {
      setErrores({ ...errores, [id]: primerMensaje(e) })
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
        Compara cada uno con su ticket o con el comprobante de su transferencia, marca los que
        cuadran o rechaza los que tengan un problema.
      </p>
      <div className="chips" role="group" aria-label="Filtrar avisos">
        {(
          [
            ['todos', 'Todos'],
            ['spei', 'Solo SPEI'],
            ['ticket', 'Solo ticket'],
          ] as const
        ).map(([clave, texto]) => (
          <button
            key={clave}
            type="button"
            className={filtro === clave ? 'chip activo' : 'chip'}
            aria-pressed={filtro === clave}
            onClick={() => setFiltro(clave)}
          >
            {texto}
          </button>
        ))}
      </div>
      <ul className="derivaciones con-circuito">
        {visibles.map((f) => {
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
                  <div className="acciones">
                    <button
                      type="button"
                      className="btn secundario pequeno"
                      onClick={() => {
                        setRechazando(rechazando === f.id ? null : f.id)
                        setMotivo('')
                      }}
                    >
                      {rechazando === f.id ? 'Cancelar rechazo' : 'Rechazar'}
                    </button>
                  </div>
                  {rechazando === f.id && (
                    <div className="rechazo-inline">
                      <div className="chips" role="group" aria-label="Motivos comunes">
                        {MOTIVOS_COMUNES.map((m) => (
                          <button
                            key={m}
                            type="button"
                            className="chip"
                            onClick={() => setMotivo(m)}
                          >
                            {m}
                          </button>
                        ))}
                      </div>
                      <Campo etiqueta="Motivo del rechazo">
                        <input
                          value={motivo}
                          maxLength={300}
                          onChange={(e) => setMotivo(e.target.value)}
                          placeholder="Escribe por qué se rechaza"
                        />
                      </Campo>
                      <button
                        type="button"
                        className="btn peligro pequeno"
                        disabled={enviando || !motivo.trim()}
                        onClick={() => void rechazar(f.id)}
                      >
                        Confirmar rechazo
                      </button>
                    </div>
                  )}
                </div>
              </div>
            </li>
          )
        })}
      </ul>
      {visibles.length === 0 && <p className="vacio">No hay avisos de este tipo en esta página.</p>}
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

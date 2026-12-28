import { useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../../api/client'
import { primerMensaje } from '../../api/errores'
import { abrirArchivo, mensajeDePdf } from '../../api/pdf'
import type { Acuerdo, MinutaDetalle, OpcionesOficios } from '../../api/types'
import { comoCampo, cuandoEs, soloDia } from '../../utils/fecha'
import { Campo } from '../administracion/Formulario'
import Panel from '../administracion/Panel'
import { CLASE_ESTADO, ETIQUETA_ESTADO, ETIQUETA_TIPO, comoVa } from './minutas'

interface Props {
  minuta: MinutaDetalle
  gestiona: boolean
  personas: OpcionesOficios['personas']
  onEditar: () => void
  /** Algo cambió: se vuelve a pedir. */
  onCambio: () => void
  onCerrar: () => void
}

const dijo = (va: boolean | null) =>
  va === null ? ' (no ha contestado)' : va ? ' (sí va)' : ' (no puede)'

/** Una junta: quiénes, qué se dijo de cada punto, sus acuerdos y lo pendiente de antes. */
export default function VerMinuta(props: Props) {
  const { minuta: m, gestiona, personas, onEditar, onCambio, onCerrar } = props
  const [error, setError] = useState('')
  /** Dónde se agrega un acuerdo: un punto, la junta en general (nulo) o en ninguno. */
  const [agregando, setAgregando] = useState<number | null | undefined>(undefined)

  async function hacer(accion: () => Promise<unknown>) {
    setError('')
    try {
      await accion()
      onCambio()
    } catch (e) {
      setError(primerMensaje(e))
    }
  }

  const pasar = (que: 'levantar' | 'aprobar' | 'cancelar', pregunta?: string) => {
    if (pregunta && !window.confirm(pregunta)) return
    void hacer(() => api.post(`/oficios/minutas/${m.id}/${que}/`, {}))
  }

  const convocada = m.estado === 'convocada'
  const escribe = gestiona && m.estado === 'borrador'
  const cuando =
    m.hora_inicio && m.hora_fin
      ? cuandoEs({
          fecha: m.fecha,
          desde: m.hora_inicio.slice(0, 5),
          hasta: m.hora_fin.slice(0, 5),
        })
      : soloDia(m.fecha)
  const mensaje = [
    `Junta: ${m.titulo}`,
    cuando,
    `Lugar: ${m.lugar}`,
    m.asunto && `Asunto: ${m.asunto}`,
    ...m.puntos.map((p, i) => `${i + 1}. ${p.titulo}`),
    m.comentarios && `Comentarios: ${m.comentarios}`,
    m.continua_de_texto && `Es continuación de: ${m.continua_de_texto}`,
  ]
    .filter(Boolean)
    .join('\n')

  const acuerdosDe = (punto: number | null) => {
    const suyos = m.acuerdos.filter((ac) => ac.punto === punto)
    return (
      <>
        {suyos.length > 0 && (
          <ul className="derivaciones">
            {suyos.map((ac) => (
              <Renglon key={ac.id} acuerdo={ac}>
                {escribe && (
                  <button
                    type="button"
                    className="btn secundario pequeno"
                    aria-label={`Quitar el acuerdo ${ac.descripcion}`}
                    onClick={() => {
                      if (window.confirm('¿Quitar este acuerdo?'))
                        void hacer(() => api.delete(`/oficios/acuerdos/${ac.id}/`))
                    }}
                  >
                    Quitar
                  </button>
                )}
              </Renglon>
            ))}
          </ul>
        )}
        {escribe &&
          (agregando === punto ? (
            <FormAcuerdo
              minuta={m.id}
              punto={punto}
              personas={personas}
              onListo={() => {
                setAgregando(undefined)
                onCambio()
              }}
              onCancelar={() => setAgregando(undefined)}
            />
          ) : (
            <button
              type="button"
              className="btn secundario pequeno"
              onClick={() => setAgregando(punto)}
            >
              {punto === null ? 'Agregar acuerdo general' : 'Agregar acuerdo'}
            </button>
          ))}
      </>
    )
  }

  const presentes = m.asistentes.filter((a) => convocada || a.fue)
  const faltaron = m.asistentes.filter((a) => !convocada && !a.fue)

  return (
    <Panel titulo={m.folio} ancho onCerrar={onCerrar}>
      <p>
        <span className={CLASE_ESTADO[m.estado]}>{ETIQUETA_ESTADO[m.estado]}</span>{' '}
        <strong>{m.titulo}</strong>
      </p>
      <p className="ayuda">
        {ETIQUETA_TIPO[m.tipo]} · {cuando}
        {m.lugar && ` · ${m.lugar}`}
      </p>
      {m.asunto && <p>Asunto: {m.asunto}</p>}
      {m.continua_de_texto && <p>Es continuación de: {m.continua_de_texto}</p>}
      {m.comentarios && <p className="texto-libre">Comentarios: {m.comentarios}</p>}
      {m.estado === 'aprobada' && (
        <p className="ayuda">Ya está aprobada: solo se mueve el avance de sus acuerdos.</p>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="acciones">
        {gestiona && convocada && m.fecha <= comoCampo() && (
          <button type="button" className="btn" onClick={() => pasar('levantar')}>
            Empezar la minuta
          </button>
        )}
        {gestiona && (convocada || escribe) && (
          <button type="button" className={escribe ? 'btn' : 'btn secundario'} onClick={onEditar}>
            {convocada ? 'Cambiar' : 'Escribir o corregir'}
          </button>
        )}
        {gestiona && convocada && (
          <a
            className="btn secundario"
            href={`https://wa.me/?text=${encodeURIComponent(mensaje)}`}
            target="_blank"
            rel="noreferrer"
          >
            Avisar por WhatsApp
          </a>
        )}
        <button
          type="button"
          className="btn secundario"
          onClick={() =>
            void abrirArchivo(`/oficios/minutas/${m.id}/pdf/`).catch((e) =>
              setError(mensajeDePdf(e)),
            )
          }
        >
          {convocada ? 'Convocatoria en PDF' : 'Abrir minuta PDF'}
        </button>
        {escribe && (
          <button
            type="button"
            className="btn secundario"
            onClick={() => pasar('aprobar', 'Ya aprobada no se puede corregir. ¿Aprobarla?')}
          >
            Aprobar
          </button>
        )}
        {gestiona && m.estado !== 'cancelada' && (
          <button
            type="button"
            className="btn peligro"
            onClick={() =>
              pasar(
                'cancelar',
                `¿Cancelar ${m.folio}? Queda guardada con su número y sus acuerdos abiertos ya no se piden.`,
              )
            }
          >
            Cancelar {convocada ? 'la junta' : 'la minuta'}
          </button>
        )}
      </div>

      {m.pendientes.length > 0 && (
        <section className="bloque">
          <h3>Pendientes de juntas anteriores ({m.pendientes.length})</h3>
          <ul className="derivaciones">
            {m.pendientes.map((ac) => (
              <Renglon key={ac.id} acuerdo={ac} conFolio>
                <button
                  type="button"
                  className="btn secundario pequeno"
                  aria-label={`Ya se cumplió: ${ac.descripcion}`}
                  onClick={() =>
                    void hacer(() =>
                      api.patch(`/oficios/acuerdos/${ac.id}/`, { estado: 'cumplido' }),
                    )
                  }
                >
                  Ya se cumplió
                </button>
              </Renglon>
            ))}
          </ul>
        </section>
      )}

      {presentes.length > 0 && (
        <section className="bloque">
          <h3>
            {convocada ? 'Convocados' : 'Asistentes'} ({presentes.length})
          </h3>
          <ul>
            {presentes.map((a, i) => (
              <li key={i}>
                {a.nombre}
                {convocada && (a.empleado === null ? ' (invitado)' : dijo(a.va))}
              </li>
            ))}
          </ul>
        </section>
      )}
      {faltaron.length > 0 && (
        <p className="ayuda">No asistieron: {faltaron.map((a) => a.nombre).join(', ')}.</p>
      )}

      <section className="bloque">
        <h3>Orden del día</h3>
        {m.puntos.length === 0 && <p className="vacio">Todavía no tiene puntos.</p>}
        {m.puntos.map((p, i) => (
          <div key={p.id} className="punto-de-junta">
            <h4>
              {i + 1}. {p.titulo}
            </h4>
            {p.desarrollo && <p className="texto-libre">{p.desarrollo}</p>}
            {acuerdosDe(p.id)}
          </div>
        ))}
      </section>
      {m.resumen && (
        <section className="bloque">
          <h3>Otras notas</h3>
          <p className="texto-libre">{m.resumen}</p>
        </section>
      )}
      {(escribe || m.acuerdos.some((ac) => ac.punto === null)) && (
        <section className="bloque">
          <h3>Acuerdos generales</h3>
          {acuerdosDe(null)}
        </section>
      )}
    </Panel>
  )
}

function Renglon({
  acuerdo: ac,
  conFolio,
  children,
}: {
  acuerdo: Acuerdo
  conFolio?: boolean
  children?: React.ReactNode
}) {
  const va = comoVa(ac)
  return (
    <li>
      <strong>{ac.descripcion}</strong>
      <span className={va.clase}>{va.texto}</span>
      <span className="entero ayuda">
        {conFolio && `${ac.minuta_folio} · `}
        {ac.responsable_etiqueta || 'Sin responsable'}
        {ac.fecha_limite && ` · Límite: ${soloDia(ac.fecha_limite)}`}
      </span>
      {children && <span className="entero">{children}</span>}
    </li>
  )
}

function FormAcuerdo({
  minuta,
  punto,
  personas,
  onListo,
  onCancelar,
}: {
  minuta: number
  punto: number | null
  personas: Props['personas']
  onListo: () => void
  onCancelar: () => void
}) {
  const [descripcion, setDescripcion] = useState('')
  const [responsable, setResponsable] = useState('')
  const [nombre, setNombre] = useState('')
  const [limite, setLimite] = useState('')
  const [error, setError] = useState('')
  const [guardando, setGuardando] = useState(false)

  async function guardar(e: FormEvent) {
    e.preventDefault()
    setGuardando(true)
    try {
      await api.post('/oficios/acuerdos/', {
        minuta,
        punto,
        descripcion,
        responsable: responsable ? Number(responsable) : null,
        responsable_nombre: responsable ? '' : nombre,
        fecha_limite: limite || null,
      })
      onListo()
    } catch (err) {
      setError(primerMensaje(err))
      setGuardando(false)
    }
  }

  return (
    <form onSubmit={guardar} className="edicion-campos" aria-label="Nuevo acuerdo">
      <Campo etiqueta="Qué se acordó">
        <textarea
          rows={2}
          value={descripcion}
          onChange={(e) => setDescripcion(e.target.value)}
          required
        />
      </Campo>
      <Campo etiqueta="Responsable">
        <select value={responsable} onChange={(e) => setResponsable(e.target.value)}>
          <option value="">Alguien sin usuario</option>
          {personas.map((p) => (
            <option key={p.id} value={p.id}>
              {p.nombre}
            </option>
          ))}
        </select>
      </Campo>
      {!responsable && (
        <Campo etiqueta="Nombre del responsable">
          <input value={nombre} maxLength={160} onChange={(e) => setNombre(e.target.value)} />
        </Campo>
      )}
      <Campo etiqueta="Fecha límite (opcional)">
        <input type="date" value={limite} onChange={(e) => setLimite(e.target.value)} />
      </Campo>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="acciones">
        <button type="submit" className="btn pequeno" disabled={guardando}>
          {guardando ? 'Guardando…' : 'Guardar acuerdo'}
        </button>
        <button type="button" className="btn secundario pequeno" onClick={onCancelar}>
          Cancelar
        </button>
      </div>
    </form>
  )
}

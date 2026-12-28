import { useState } from 'react'
import { api } from '../../api/client'
import { erroresDeFormulario } from '../../api/errores'
import type { ErroresDeFormulario } from '../../api/errores'
import type {
  AsistenteMinuta,
  MinutaDetalle,
  OpcionesOficios,
  PuntoMinuta,
  TipoMinuta,
} from '../../api/types'
import { comoCampo } from '../../utils/fecha'
import { contiene } from '../../utils/texto'
import { Campo } from '../administracion/Formulario'
import Panel from '../administracion/Panel'
import { ETIQUETA_TIPO } from './minutas'

interface Props {
  /** Nula: se hace una nueva. */
  minuta: MinutaDetalle | null
  /** Solo para una nueva: la junta todavía no pasa. */
  convocar: boolean
  empleados: OpcionesOficios['empleados']
  juntas: OpcionesOficios['juntas']
  onGuardada: (minuta: MinutaDetalle) => void
  onCancelar: () => void
}

type Punto = Omit<PuntoMinuta, 'id'> & { id?: number; clave: string }

const CUANTOS = 8
let nuevos = 0
const nuevoPunto = (): Punto => ({ clave: `nuevo-${++nuevos}`, titulo: '', desarrollo: '' })
const alMinuto = (hora: string | null | undefined) => hora?.slice(0, 5) ?? ''

/** Convocar una junta, escribir su minuta o corregirla: quiénes, qué puntos y qué se dijo. */
export default function EditorMinuta(props: Props) {
  const { minuta, empleados, juntas, onGuardada, onCancelar } = props
  const convocada = minuta ? minuta.estado === 'convocada' : props.convocar
  const [campos, setCampos] = useState({
    titulo: minuta?.titulo ?? '',
    tipo: minuta?.tipo ?? ('direccion' as TipoMinuta),
    fecha: minuta?.fecha ?? comoCampo(),
    hora_inicio: alMinuto(minuta?.hora_inicio),
    hora_fin: alMinuto(minuta?.hora_fin),
    lugar: minuta?.lugar ?? '',
    convoco: minuta?.convoco ?? '',
    asunto: minuta?.asunto ?? '',
    comentarios: minuta?.comentarios ?? '',
    continua_de: String(minuta?.continua_de ?? ''),
    resumen: minuta?.resumen ?? '',
  })
  const [gente, setGente] = useState<AsistenteMinuta[]>(minuta?.asistentes ?? [])
  const [puntos, setPuntos] = useState<Punto[]>(() =>
    minuta?.puntos.length
      ? minuta.puntos.map((p) => ({ ...p, clave: String(p.id) }))
      : [nuevoPunto()],
  )
  const [busqueda, setBusqueda] = useState('')
  const [tocado, setTocado] = useState(false)
  const [guardando, setGuardando] = useState(false)
  const [errores, setErrores] = useState<ErroresDeFormulario>({ general: '', campos: {} })

  const titulo = minuta
    ? `${convocada ? 'Cambiar la junta' : 'Escribir la minuta'} ${minuta.folio}`
    : convocada
      ? 'Convocar a una junta'
      : 'Nueva minuta'
  const encontrados = busqueda.trim()
    ? empleados
        .filter((e) => contiene(e.nombre, busqueda) && !gente.some((g) => g.empleado === e.id))
        .slice(0, CUANTOS)
    : []

  // Lo escrito en una junta no se pierde por tocar fuera del panel.
  function cerrar() {
    if (tocado && !window.confirm('Lo que escribiste no se ha guardado. ¿Salir sin guardar?'))
      return
    onCancelar()
  }

  function agregar(empleado: number | null, nombre: string) {
    setGente([...gente, { empleado, nombre, va: null, fue: !convocada }])
    setBusqueda('')
    setTocado(true)
  }

  function cambiarPunto(clave: string, cambio: Partial<Punto>) {
    setPuntos(puntos.map((p) => (p.clave === clave ? { ...p, ...cambio } : p)))
  }

  function mover(i: number, pasos: number) {
    const otros = puntos.filter((_, j) => j !== i)
    otros.splice(i + pasos, 0, puntos[i])
    setPuntos(otros)
    setTocado(true)
  }

  async function guardar() {
    setGuardando(true)
    setErrores({ general: '', campos: {} })
    const escrito = {
      resumen: campos.resumen,
      puntos: puntos
        .filter((p) => p.titulo.trim() || p.desarrollo.trim() || p.id)
        .map(({ id, titulo, desarrollo }) => ({ id, titulo, desarrollo })),
    }
    const cuerpo = minuta?.de_academia
      ? escrito
      : {
          ...campos,
          ...escrito,
          continua_de: campos.continua_de || null,
          hora_inicio: campos.hora_inicio || null,
          hora_fin: campos.hora_fin || null,
          asistentes: gente.map(({ empleado, nombre, fue }) => ({ empleado, nombre, fue })),
          convocar: convocada,
        }
    try {
      onGuardada(
        minuta
          ? await api.patch<MinutaDetalle>(`/oficios/minutas/${minuta.id}/`, cuerpo)
          : await api.post<MinutaDetalle>('/oficios/minutas/', cuerpo),
      )
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  const de = (campo: Exclude<keyof typeof campos, 'tipo'>) => ({
    value: campos[campo],
    onChange: (e: { target: { value: string } }) =>
      setCampos({ ...campos, [campo]: e.target.value }),
  })
  const invitado = busqueda.trim()

  return (
    <Panel titulo={titulo} ancho onCerrar={cerrar}>
      <form
        className="edicion"
        aria-label={titulo}
        onChange={() => setTocado(true)}
        onSubmit={(e) => {
          e.preventDefault()
          void guardar()
        }}
      >
        {minuta?.de_academia ? (
          <p className="ayuda">
            Esta minuta es de una academia: quiénes fueron, el día y el lugar se cambian en
            Academias.
          </p>
        ) : (
          <>
            <div className="edicion-campos">
              <Campo etiqueta="Título de la junta" error={errores.campos.titulo}>
                <input {...de('titulo')} maxLength={200} required />
              </Campo>
              <Campo etiqueta="Tipo" ayuda="Trae lo pendiente de las juntas del mismo tipo.">
                <select
                  value={campos.tipo}
                  onChange={(e) => setCampos({ ...campos, tipo: e.target.value as TipoMinuta })}
                >
                  {Object.entries(ETIQUETA_TIPO).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </Campo>
              <Campo
                etiqueta="Día"
                ayuda={
                  minuta && convocada
                    ? 'Si cambias el día o la hora, todos vuelven a contestar.'
                    : undefined
                }
                error={errores.campos.fecha}
              >
                <input type="date" {...de('fecha')} required />
              </Campo>
              <Campo etiqueta="Empieza" error={errores.campos.hora_inicio}>
                <input type="time" {...de('hora_inicio')} required={convocada} />
              </Campo>
              <Campo etiqueta="Termina" error={errores.campos.hora_fin}>
                <input type="time" {...de('hora_fin')} required={convocada} />
              </Campo>
              <Campo etiqueta="Lugar" error={errores.campos.lugar}>
                <input {...de('lugar')} maxLength={200} required={convocada} />
              </Campo>
              <Campo etiqueta="Convoca" error={errores.campos.convoco}>
                <input {...de('convoco')} maxLength={180} />
              </Campo>
              <Campo etiqueta="Asunto" error={errores.campos.asunto}>
                <input {...de('asunto')} maxLength={300} />
              </Campo>
              <Campo
                etiqueta="Es continuación de (opcional)"
                ayuda="Trae lo que quedó pendiente de esa junta."
                error={errores.campos.continua_de}
              >
                <select {...de('continua_de')}>
                  <option value="">Ninguna</option>
                  {minuta?.continua_de && !juntas.some((j) => j.id === minuta.continua_de) && (
                    <option value={minuta.continua_de}>{minuta.continua_de_texto}</option>
                  )}
                  {juntas
                    .filter((j) => j.id !== minuta?.id)
                    .map((j) => (
                      <option key={j.id} value={j.id}>
                        {j.nombre}
                      </option>
                    ))}
                </select>
              </Campo>
              <Campo
                etiqueta="Comentarios (opcional)"
                ayuda="Qué deben llevar o preparar."
                error={errores.campos.comentarios}
              >
                <textarea rows={2} {...de('comentarios')} />
              </Campo>
            </div>

            <fieldset>
              <legend>
                {convocada ? 'A quién se convoca' : 'Quiénes fueron'} (
                {convocada
                  ? gente.length
                  : `${gente.filter((g) => g.fue).length} de ${gente.length}`}
                )
              </legend>
              {!convocada && gente.length > 0 && (
                <p className="ayuda">Desmarca a quien no fue: sale en la hoja como ausente.</p>
              )}
              <ul className="gente-de-junta">
                {gente.map((g, i) => (
                  <li key={g.empleado ?? `invitado-${i}`} className="persona-de-junta">
                    {convocada ? (
                      <span>
                        {g.nombre}
                        {g.empleado === null && ' (invitado)'}
                      </span>
                    ) : (
                      <label className="casilla-linea materia-por-elegir">
                        <input
                          type="checkbox"
                          checked={g.fue}
                          onChange={(e) =>
                            setGente(
                              gente.map((x) => (x === g ? { ...g, fue: e.target.checked } : x)),
                            )
                          }
                        />
                        {g.nombre}
                        {g.empleado === null && ' (invitado)'}
                      </label>
                    )}
                    <button
                      type="button"
                      className="btn secundario pequeno"
                      aria-label={`Quitar a ${g.nombre}`}
                      onClick={() => {
                        setGente(gente.filter((x) => x !== g))
                        setTocado(true)
                      }}
                    >
                      Quitar
                    </button>
                  </li>
                ))}
              </ul>
              <input
                type="search"
                placeholder="Escribe un nombre para agregarlo"
                aria-label="Agregar a una persona"
                value={busqueda}
                maxLength={200}
                onChange={(e) => setBusqueda(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key !== 'Enter') return
                  e.preventDefault() // sin esto se guardaría la minuta
                  if (encontrados[0]) agregar(encontrados[0].id, encontrados[0].nombre)
                }}
              />
              {invitado && (
                <div className="chips">
                  {encontrados.map((e) => (
                    <button
                      key={e.id}
                      type="button"
                      className="chip"
                      onClick={() => agregar(e.id, e.nombre)}
                    >
                      {e.nombre}
                    </button>
                  ))}
                  <button type="button" className="chip" onClick={() => agregar(null, invitado)}>
                    Agregar «{invitado}» como invitado
                  </button>
                </div>
              )}
              {errores.campos.asistentes && (
                <p className="error" role="alert">
                  {errores.campos.asistentes}
                </p>
              )}
            </fieldset>
          </>
        )}

        <fieldset>
          <legend>Orden del día</legend>
          {puntos.map((p, i) => (
            <div key={p.clave} className="punto-de-junta">
              <Campo etiqueta={`Punto ${i + 1}`}>
                <input
                  value={p.titulo}
                  maxLength={2000}
                  required={Boolean(p.id || p.desarrollo.trim())}
                  onChange={(e) => cambiarPunto(p.clave, { titulo: e.target.value })}
                />
              </Campo>
              {!convocada && (
                <Campo etiqueta={`Qué se dijo del punto ${i + 1}`}>
                  <textarea
                    rows={3}
                    value={p.desarrollo}
                    onChange={(e) => cambiarPunto(p.clave, { desarrollo: e.target.value })}
                  />
                </Campo>
              )}
              <div className="acciones">
                <button
                  type="button"
                  className="btn secundario pequeno"
                  aria-label={`Subir el punto ${i + 1}`}
                  disabled={i === 0}
                  onClick={() => mover(i, -1)}
                >
                  Subir
                </button>
                <button
                  type="button"
                  className="btn secundario pequeno"
                  aria-label={`Quitar el punto ${i + 1}`}
                  onClick={() => {
                    setPuntos(puntos.filter((x) => x !== p))
                    setTocado(true)
                  }}
                >
                  Quitar
                </button>
              </div>
            </div>
          ))}
          <div className="acciones">
            <button
              type="button"
              className="btn secundario"
              onClick={() => setPuntos([...puntos, nuevoPunto()])}
            >
              Agregar punto
            </button>
          </div>
          {errores.campos.puntos && (
            <p className="error" role="alert">
              {errores.campos.puntos}
            </p>
          )}
        </fieldset>

        {!convocada && (
          <Campo etiqueta="Otras notas de la junta (opcional)">
            <textarea rows={3} {...de('resumen')} />
          </Campo>
        )}
        {errores.general && (
          <p className="error" role="alert">
            {errores.general}
          </p>
        )}
        <div className="acciones">
          <button type="submit" className="btn" disabled={guardando}>
            {guardando ? 'Guardando…' : !minuta && convocada ? 'Convocar' : 'Guardar'}
          </button>
          <button type="button" className="btn secundario" onClick={cerrar}>
            Cancelar
          </button>
        </div>
      </form>
    </Panel>
  )
}

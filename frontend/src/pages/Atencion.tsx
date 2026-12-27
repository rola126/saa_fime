import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import type { CasoAtencion, CasoAtencionDetalle, Pagina, ResumenAtencion } from '../api/types'
import {
  ETIQUETA_CATEGORIA_ATENCION,
  ETIQUETA_ESTADO_ATENCION,
  ETIQUETA_TIPO_ATENCION,
} from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import Paginacion from '../components/Paginacion'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import { conHora, soloDia } from '../utils/fecha'

const FILTROS = [
  ['abiertos', 'Abiertos'],
  ['vencidos', 'Vencidos'],
  ['respondida', 'Respondidos'],
  ['cerrada', 'Cerrados'],
  ['todos', 'Todos'],
] as const

/** Bandeja del personal para atender dudas, quejas y sugerencias con folio. */
export default function Atencion() {
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const [params, setParams] = useSearchParams()
  const [estado, setEstado] = useState('abiertos')
  const [categoria, setCategoria] = useState('')
  const [busqueda, setBusqueda] = useState('')
  const [pagina, setPagina] = useState(1)
  const atiende = Boolean(perfil?.es_admin || perfil?.permisos?.atiende_atencion)
  const seleccionado = params.get('caso')

  const filtros = new URLSearchParams({
    estado,
    categoria,
    q: busqueda.trim(),
    page: String(pagina),
  })
  const { datos, error, recargar } = useDatos<Pagina<CasoAtencion>>(
    `/atencion/casos/?${filtros}`,
    'No se pudieron cargar los casos de atención.',
  )
  const resumen = useDatos<ResumenAtencion>(
    '/atencion/casos/resumen/',
    'No se pudo cargar el resumen de atención.',
  )

  function abrir(id: number | null) {
    const sig = new URLSearchParams(params)
    if (id) sig.set('caso', String(id))
    else sig.delete('caso')
    setParams(sig, { replace: true })
  }

  function refrescar(msg: string) {
    avisar(msg)
    recargar()
    resumen.recargar()
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Atención a alumnos</h1>
      </div>
      <p className="aviso alerta" role="note">
        Las denuncias por acoso, violencia o discriminación no se atienden por este medio: deben
        canalizarse a la Defensoría o al Protocolo de la UAdeC.
      </p>
      {resumen.datos && (
        <div className="cifras">
          <div className="cifra">
            <strong>{resumen.datos.abiertos}</strong>
            <span>abiertos</span>
          </div>
          <div className="cifra">
            <strong>{resumen.datos.vencidos}</strong>
            <span>vencidos</span>
          </div>
          <div className="cifra">
            <strong>{resumen.datos.respondidos}</strong>
            <span>respondidos</span>
          </div>
          <div className="cifra">
            <strong>
              {resumen.datos.dias_promedio !== null ? `${resumen.datos.dias_promedio} d` : '—'}
            </strong>
            <span>respuesta promedio</span>
          </div>
        </div>
      )}
      <div className="herramientas">
        <input
          type="search"
          placeholder="Buscar por folio, asunto, matrícula o nombre"
          aria-label="Buscar casos"
          value={busqueda}
          onChange={(e) => {
            setBusqueda(e.target.value)
            setPagina(1)
          }}
        />
        <select
          aria-label="Filtrar por tema"
          value={categoria}
          onChange={(e) => {
            setCategoria(e.target.value)
            setPagina(1)
          }}
        >
          <option value="">Todos los temas</option>
          {Object.entries(ETIQUETA_CATEGORIA_ATENCION).map(([clave, texto]) => (
            <option key={clave} value={clave}>
              {texto}
            </option>
          ))}
        </select>
        <div className="chips" role="group" aria-label="Filtrar por estado">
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
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Folio</th>
                <th>Asunto</th>
                <th>Alumno</th>
                <th>Tema</th>
                <th>Límite</th>
                <th>Estado</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {datos.results.map((c) => (
                <tr key={c.id}>
                  <td data-label="Folio">
                    <strong>{c.folio}</strong>
                  </td>
                  <td data-label="Asunto">
                    {c.asunto}
                    <span className="sub">{ETIQUETA_TIPO_ATENCION[c.tipo]}</span>
                  </td>
                  <td data-label="Alumno">
                    {c.alumno_nombre}
                    <span className="sub">{c.alumno_matricula}</span>
                  </td>
                  <td data-label="Tema">{ETIQUETA_CATEGORIA_ATENCION[c.categoria]}</td>
                  <td data-label="Límite">{soloDia(c.limite)}</td>
                  <td data-label="Estado">
                    <span
                      className={
                        c.vencido
                          ? 'etiqueta cancelado'
                          : c.estado === 'cerrada' || c.estado === 'respondida'
                            ? 'etiqueta pagado'
                            : 'etiqueta pendiente'
                      }
                    >
                      {c.vencido ? 'Vencido' : ETIQUETA_ESTADO_ATENCION[c.estado]}
                    </span>
                  </td>
                  <td>
                    <button className="btn secundario pequeno" onClick={() => abrir(c.id)}>
                      Ver
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {datos.results.length === 0 && <p className="vacio">No hay casos en este filtro.</p>}
          <Paginacion pagina={pagina} total={datos.count} onCambio={setPagina} />
        </>
      )}
      {seleccionado && (
        <DetalleCaso
          id={seleccionado}
          atiende={atiende}
          onCerrar={() => abrir(null)}
          onCambio={refrescar}
        />
      )}
    </>
  )
}

function DetalleCaso({
  id,
  atiende,
  onCerrar,
  onCambio,
}: {
  id: string
  atiende: boolean
  onCerrar: () => void
  onCambio: (msg: string) => void
}) {
  const {
    datos: caso,
    error,
    recargar,
  } = useDatos<CasoAtencionDetalle>(`/atencion/casos/${id}/`, 'No se pudo abrir el caso.')
  const personas = useDatos<{ id: number; nombre: string }[]>(
    atiende ? '/atencion/casos/personas/' : null,
    'No se pudo cargar la lista de responsables.',
  )
  const [respuesta, setRespuesta] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [err, setErr] = useState('')

  async function asignar(valor: string) {
    setOcupado(true)
    setErr('')
    try {
      await api.post(`/atencion/casos/${id}/atender/`, {
        asignado_a: valor ? Number(valor) : null,
      })
      recargar()
      onCambio('Responsable actualizado.')
    } catch (e) {
      setErr(primerMensaje(e))
    } finally {
      setOcupado(false)
    }
  }

  async function enviarRespuesta() {
    if (!respuesta.trim()) return
    setOcupado(true)
    setErr('')
    try {
      await api.post(`/atencion/casos/${id}/responder/`, { mensaje: respuesta.trim() })
      setRespuesta('')
      recargar()
      onCambio('Respuesta enviada al alumno.')
    } catch (e) {
      setErr(primerMensaje(e))
    } finally {
      setOcupado(false)
    }
  }

  async function cerrar() {
    if (!window.confirm('¿Dar por cerrado este caso?')) return
    setOcupado(true)
    setErr('')
    try {
      await api.post(`/atencion/casos/${id}/cerrar/`, {})
      recargar()
      onCambio('Caso cerrado.')
    } catch (e) {
      setErr(primerMensaje(e))
    } finally {
      setOcupado(false)
    }
  }

  return (
    <Panel
      titulo={caso ? `${caso.folio} — ${caso.asunto}` : 'Caso de atención'}
      onCerrar={onCerrar}
    >
      {error && <p className="error">{error}</p>}
      {caso && (
        <>
          <dl className="datos">
            <dt>Alumno</dt>
            <dd>
              <Link to={`/expediente/${caso.alumno_matricula}`}>
                {caso.alumno_nombre} ({caso.alumno_matricula})
              </Link>
            </dd>
            <dt>Tipo / tema</dt>
            <dd>
              {ETIQUETA_TIPO_ATENCION[caso.tipo]} · {ETIQUETA_CATEGORIA_ATENCION[caso.categoria]}
            </dd>
            <dt>Estado</dt>
            <dd>{ETIQUETA_ESTADO_ATENCION[caso.estado]}</dd>
            <dt>Fecha límite</dt>
            <dd>{soloDia(caso.limite)}</dd>
            <dt>Recibido</dt>
            <dd>{conHora(caso.creado)}</dd>
          </dl>
          <p className="texto-libre">{caso.mensaje}</p>
          {atiende && caso.estado !== 'cerrada' && personas.datos && (
            <Campo etiqueta="Asignado a">
              <select
                value={caso.asignado_a ?? ''}
                disabled={ocupado}
                onChange={(e) => void asignar(e.target.value)}
              >
                <option value="">Sin asignar</option>
                {personas.datos.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.nombre}
                  </option>
                ))}
              </select>
            </Campo>
          )}
          <h3>Seguimiento</h3>
          {caso.respuestas.length === 0 ? (
            <p className="ayuda">Todavía no hay respuestas en este caso.</p>
          ) : (
            <ul className="lista">
              {caso.respuestas.map((r) => (
                <li key={r.id}>
                  <strong>{r.autor}</strong> <span className="ayuda">{conHora(r.creado)}</span>
                  <p className="texto-libre">{r.mensaje}</p>
                </li>
              ))}
            </ul>
          )}
          {err && (
            <p className="error" role="alert">
              {err}
            </p>
          )}
          {atiende && caso.estado !== 'cerrada' && (
            <>
              <Campo etiqueta="Responder al alumno">
                <textarea
                  rows={3}
                  maxLength={2000}
                  value={respuesta}
                  onChange={(e) => setRespuesta(e.target.value)}
                />
              </Campo>
              <div className="acciones">
                <button
                  className="btn"
                  disabled={ocupado || !respuesta.trim()}
                  onClick={() => void enviarRespuesta()}
                >
                  Enviar respuesta
                </button>
                {caso.respondido && (
                  <button
                    className="btn secundario"
                    disabled={ocupado}
                    onClick={() => void cerrar()}
                  >
                    Cerrar caso
                  </button>
                )}
              </div>
              {!caso.respondido && (
                <p className="ayuda">Se puede cerrar cuando ya se le haya contestado.</p>
              )}
            </>
          )}
        </>
      )}
    </Panel>
  )
}

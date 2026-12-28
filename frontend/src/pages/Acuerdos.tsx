import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import { guardarArchivo } from '../api/reportes'
import type { Acuerdo, EstadoAcuerdo, Pagina } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Campo } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import Paginacion from '../components/Paginacion'
import { manejaOficios } from '../modulos'
import { soloDia } from '../utils/fecha'

const ETIQUETA_ESTADO: Record<EstadoAcuerdo, string> = {
  pendiente: 'Pendiente',
  en_proceso: 'En proceso',
  cumplido: 'Cumplido',
  cancelado: 'Cancelado',
}

const CLASE_ESTADO: Record<EstadoAcuerdo, string> = {
  pendiente: 'etiqueta pendiente',
  en_proceso: 'etiqueta pendiente',
  cumplido: 'etiqueta pagado',
  cancelado: 'etiqueta cancelado',
}

const FILTROS: [string, string][] = [
  ['abiertos', 'Abiertos'],
  ['vencidos', 'Vencidos'],
  ['mios', 'Míos'],
  ['cumplido', 'Cumplidos'],
  ['todos', 'Todos'],
]

export default function Acuerdos() {
  const { perfil } = useAuth()
  const gestiona = Boolean(perfil && manejaOficios(perfil))
  const [filtro, setFiltro] = useState('abiertos')
  const [q, setQ] = useState('')
  const [pagina, setPagina] = useState(1)
  const [lista, setLista] = useState<Pagina<Acuerdo> | null>(null)
  const [actual, setActual] = useState<Acuerdo | null>(null)
  const [estadoEdit, setEstadoEdit] = useState<EstadoAcuerdo>('pendiente')
  const [notaEdit, setNotaEdit] = useState('')
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')

  const cargar = useCallback(async () => {
    const qs = new URLSearchParams({ page: String(pagina) })
    if (filtro === 'mios') {
      qs.set('estado', 'abiertos')
      qs.set('mios', '1')
    } else {
      qs.set('estado', filtro)
    }
    if (q.trim()) qs.set('q', q.trim())
    try {
      setLista(await api.get<Pagina<Acuerdo>>(`/oficios/acuerdos/?${qs}`))
    } catch (e) {
      setError(primerMensaje(e))
    }
  }, [filtro, q, pagina])

  useEffect(() => {
    void cargar()
  }, [cargar])

  function abrir(ac: Acuerdo) {
    setActual(ac)
    setEstadoEdit(ac.estado)
    setNotaEdit(ac.nota_avance)
    setError('')
    setAviso('')
  }

  async function guardar(e: FormEvent) {
    e.preventDefault()
    if (!actual) return
    setError('')
    try {
      await api.patch(`/oficios/acuerdos/${actual.id}/`, {
        estado: estadoEdit,
        nota_avance: notaEdit.trim(),
      })
      setAviso('Acuerdo actualizado.')
      setActual(null)
      await cargar()
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function descargarExcel() {
    const qs = new URLSearchParams({
      estado: filtro === 'mios' ? 'abiertos' : filtro,
    })
    if (filtro === 'mios') qs.set('mios', '1')
    if (q.trim()) qs.set('q', q.trim())
    try {
      guardarArchivo(await api.blob(`/oficios/acuerdos/excel/?${qs}`), 'acuerdos.xlsx')
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Acuerdos de juntas</h1>
        {gestiona && (
          <button type="button" className="btn secundario" onClick={() => void descargarExcel()}>
            Descargar Excel
          </button>
        )}
      </div>

      <p className="ayuda">
        Seguimiento de compromisos de todas las minutas. Cada responsable puede actualizar el avance
        de sus acuerdos.
      </p>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {aviso && (
        <p className="aviso" role="status">
          {aviso}
        </p>
      )}

      <div className="herramientas">
        <input
          type="search"
          placeholder="Buscar por acuerdo, minuta o responsable"
          aria-label="Buscar acuerdos"
          value={q}
          onChange={(e) => {
            setQ(e.target.value)
            setPagina(1)
          }}
        />
        <div className="chips" role="group" aria-label="Filtrar acuerdos">
          {FILTROS.map(([clave, texto]) => (
            <button
              key={clave}
              type="button"
              className={filtro === clave ? 'chip activo' : 'chip'}
              aria-pressed={filtro === clave}
              onClick={() => {
                setFiltro(clave)
                setPagina(1)
              }}
            >
              {texto}
            </button>
          ))}
        </div>
      </div>

      {!lista ? (
        <p role="status">Cargando acuerdos…</p>
      ) : lista.results.length === 0 ? (
        <p className="vacio">No hay acuerdos en esta vista.</p>
      ) : (
        <>
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Acuerdo</th>
                <th>Minuta</th>
                <th>Responsable</th>
                <th>Límite</th>
                <th>Estado</th>
              </tr>
            </thead>
            <tbody>
              {lista.results.map((ac) => (
                <tr key={ac.id}>
                  <td data-label="Acuerdo">
                    <button type="button" className="como-enlace" onClick={() => abrir(ac)}>
                      {ac.descripcion}
                    </button>
                  </td>
                  <td data-label="Minuta">{ac.minuta_folio}</td>
                  <td data-label="Responsable">{ac.responsable_etiqueta || '—'}</td>
                  <td data-label="Límite">{ac.fecha_limite ? soloDia(ac.fecha_limite) : '—'}</td>
                  <td data-label="Estado">
                    <span className={ac.vencido ? 'etiqueta cancelado' : CLASE_ESTADO[ac.estado]}>
                      {ac.vencido ? 'Vencido' : ETIQUETA_ESTADO[ac.estado]}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Paginacion pagina={pagina} total={lista.count} onCambio={setPagina} />
        </>
      )}

      {actual && (
        <Panel titulo={`Acuerdo · ${actual.minuta_folio}`} onCerrar={() => setActual(null)}>
          <p>
            <strong>{actual.descripcion}</strong>
          </p>
          <p className="ayuda">
            Minuta: {actual.minuta_titulo} · Responsable: {actual.responsable_etiqueta || '—'}
            {actual.fecha_limite ? ` · Límite: ${soloDia(actual.fecha_limite)}` : ''}
          </p>
          <form onSubmit={guardar} className="edicion-campos">
            <Campo etiqueta="Estado">
              <select
                value={estadoEdit}
                onChange={(e) => setEstadoEdit(e.target.value as EstadoAcuerdo)}
              >
                <option value="pendiente">Pendiente</option>
                <option value="en_proceso">En proceso</option>
                <option value="cumplido">Cumplido</option>
                {gestiona && <option value="cancelado">Cancelado</option>}
              </select>
            </Campo>
            <Campo etiqueta="Nota de avance">
              <textarea rows={4} value={notaEdit} onChange={(e) => setNotaEdit(e.target.value)} />
            </Campo>
            <div className="acciones">
              <button type="submit" className="btn">
                Guardar avance
              </button>
              <button type="button" className="btn secundario" onClick={() => setActual(null)}>
                Cancelar
              </button>
            </div>
          </form>
        </Panel>
      )}
    </>
  )
}

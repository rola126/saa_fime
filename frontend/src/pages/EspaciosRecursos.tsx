import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import type { OpcionesReservas, RecursoReserva, TipoRecurso } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Campo } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import { manejaReservas } from '../modulos'

const FILTROS_TIPO: [string, string][] = [
  ['', 'Todos'],
  ['espacio', 'Espacios'],
  ['equipo', 'Equipo / recursos'],
]

const FORM_VACIO = {
  nombre: '',
  tipo: 'espacio' as TipoRecurso,
  ubicacion: '',
  capacidad: '',
  salon: '',
  equipo: '',
  responsable: '',
  requiere_autorizacion: true,
  notas: '',
  activo: true,
}

export default function EspaciosRecursos() {
  const { perfil } = useAuth()
  const gestiona = Boolean(perfil && manejaReservas(perfil))

  const [recursos, setRecursos] = useState<RecursoReserva[]>([])
  const [opciones, setOpciones] = useState<OpcionesReservas | null>(null)
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')

  const [filtroTipo, setFiltroTipo] = useState('')
  const [soloActivos, setSoloActivos] = useState(true)
  const [filtroQ, setFiltroQ] = useState('')

  const [abierto, setAbierto] = useState(false)
  const [editandoId, setEditandoId] = useState<number | null>(null)
  const [form, setForm] = useState(FORM_VACIO)

  const cargar = useCallback(async () => {
    try {
      const q = new URLSearchParams()
      if (filtroTipo) q.set('tipo', filtroTipo)
      if (soloActivos) q.set('activo', '1')
      if (filtroQ.trim()) q.set('q', filtroQ.trim())
      const data = await api.get<RecursoReserva[]>(`/reservas/recursos/?${q}`)
      setRecursos(data)
      setError('')
    } catch (e) {
      setError(primerMensaje(e))
    }
  }, [filtroTipo, soloActivos, filtroQ])

  useEffect(() => {
    void cargar()
  }, [cargar])

  useEffect(() => {
    if (!gestiona) return
    api
      .get<OpcionesReservas>('/reservas/opciones/')
      .then(setOpciones)
      .catch(() => {})
  }, [gestiona])

  function abrirNuevo() {
    setEditandoId(null)
    setForm(FORM_VACIO)
    setAbierto(true)
  }

  function abrirEdicion(r: RecursoReserva) {
    setEditandoId(r.id)
    setForm({
      nombre: r.nombre,
      tipo: r.tipo,
      ubicacion: r.ubicacion,
      capacidad: r.capacidad !== null ? String(r.capacidad) : '',
      salon: r.salon !== null ? String(r.salon) : '',
      equipo: r.equipo !== null ? String(r.equipo) : '',
      responsable: r.responsable !== null ? String(r.responsable) : '',
      requiere_autorizacion: r.requiere_autorizacion,
      notas: r.notas,
      activo: r.activo,
    })
    setAbierto(true)
  }

  async function guardar(ev: FormEvent) {
    ev.preventDefault()
    setError('')
    setAviso('')
    const cuerpo = {
      nombre: form.nombre.trim(),
      tipo: form.tipo,
      ubicacion: form.ubicacion.trim(),
      capacidad: form.capacidad ? Number(form.capacidad) : null,
      salon: form.salon ? Number(form.salon) : null,
      equipo: form.equipo ? Number(form.equipo) : null,
      responsable: form.responsable ? Number(form.responsable) : null,
      requiere_autorizacion: form.requiere_autorizacion,
      notas: form.notas.trim(),
      activo: form.activo,
    }
    try {
      if (editandoId) {
        await api.patch(`/reservas/recursos/${editandoId}/`, cuerpo)
        setAviso('Espacio o recurso actualizado.')
      } else {
        await api.post('/reservas/recursos/', cuerpo)
        setAviso('Espacio o recurso agregado.')
      }
      setAbierto(false)
      await cargar()
    } catch (e) {
      setError(primerMensaje(e))
    }
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Espacios y recursos</h1>
        {gestiona && (
          <button type="button" className="btn" onClick={abrirNuevo}>
            Agregar espacio o recurso
          </button>
        )}
      </div>

      {error && <p className="error">{error}</p>}
      {aviso && <p className="exito">{aviso}</p>}

      <div className="herramientas">
        <div className="chips" role="group" aria-label="Filtrar por tipo">
          {FILTROS_TIPO.map(([clave, texto]) => (
            <button
              key={clave}
              type="button"
              className={filtroTipo === clave ? 'chip activo' : 'chip'}
              onClick={() => setFiltroTipo(clave)}
            >
              {texto}
            </button>
          ))}
        </div>
        <label className="casilla">
          <input
            type="checkbox"
            checked={soloActivos}
            onChange={(e) => setSoloActivos(e.target.checked)}
          />{' '}
          Solo activos
        </label>
        <input
          type="search"
          aria-label="Buscar espacio o recurso"
          placeholder="Buscar nombre o ubicación…"
          value={filtroQ}
          onChange={(e) => setFiltroQ(e.target.value)}
        />
      </div>

      {recursos.length === 0 && (
        <p className="vacio">No hay espacios ni recursos que coincidan con el filtro.</p>
      )}

      {recursos.length > 0 && (
        <table className="tabla-responsiva">
          <thead>
            <tr>
              <th>Nombre</th>
              <th>Tipo</th>
              <th>Ubicación</th>
              <th>Capacidad / vínculo</th>
              <th>Autorización</th>
              <th>Estado actual</th>
            </tr>
          </thead>
          <tbody>
            {recursos.map((r) => (
              <tr key={r.id}>
                <td data-label="Nombre">
                  {gestiona ? (
                    <button type="button" className="como-enlace" onClick={() => abrirEdicion(r)}>
                      {r.nombre}
                    </button>
                  ) : (
                    r.nombre
                  )}
                </td>
                <td data-label="Tipo">{r.tipo === 'espacio' ? 'Espacio' : 'Equipo / recurso'}</td>
                <td data-label="Ubicación">{r.ubicacion || '—'}</td>
                <td data-label="Capacidad / vínculo">
                  {r.capacidad ? `${r.capacidad} personas` : '—'}
                  {r.salon_nombre && (
                    <div className="ayuda">Salón: {r.salon_nombre} (valida choques con clases)</div>
                  )}
                  {r.equipo_nombre && <div className="ayuda">Equipo: {r.equipo_nombre}</div>}
                </td>
                <td data-label="Autorización">
                  {r.requiere_autorizacion ? 'Requiere autorización' : 'Directa'}
                </td>
                <td data-label="Estado actual">
                  {!r.activo ? (
                    <span className="etiqueta cancelado">Inactivo</span>
                  ) : r.en_uso_ahora ? (
                    <>
                      <span
                        className={
                          r.en_uso_ahora.retrasada ? 'etiqueta cancelado' : 'etiqueta pendiente'
                        }
                      >
                        {r.en_uso_ahora.retrasada ? 'Retrasado' : 'En uso'}
                      </span>{' '}
                      <div className="ayuda">
                        {r.en_uso_ahora.quien} ({r.en_uso_ahora.folio} hasta{' '}
                        {r.en_uso_ahora.hora_fin})
                      </div>
                    </>
                  ) : (
                    <span className="etiqueta pagado">Disponible</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {abierto && (
        <Panel
          titulo={editandoId ? 'Editar espacio o recurso' : 'Agregar espacio o recurso'}
          ancho
          onCerrar={() => setAbierto(false)}
        >
          <form className="edicion-campos" onSubmit={(e) => void guardar(e)}>
            <Campo etiqueta="Nombre">
              <input
                type="text"
                required
                maxLength={120}
                value={form.nombre}
                onChange={(e) => setForm({ ...form, nombre: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Tipo">
              <select
                value={form.tipo}
                onChange={(e) => setForm({ ...form, tipo: e.target.value as TipoRecurso })}
              >
                <option value="espacio">Espacio</option>
                <option value="equipo">Equipo / recurso</option>
              </select>
            </Campo>
            <Campo etiqueta="Ubicación">
              <input
                type="text"
                maxLength={150}
                value={form.ubicacion}
                onChange={(e) => setForm({ ...form, ubicacion: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Capacidad (personas, opcional)">
              <input
                type="number"
                min={1}
                value={form.capacidad}
                onChange={(e) => setForm({ ...form, capacidad: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Salón de Horarios vinculado (evita choques con clases)">
              <select
                value={form.salon}
                onChange={(e) => setForm({ ...form, salon: e.target.value })}
              >
                <option value="">Ninguno</option>
                {opciones?.salones.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.nombre}
                    {s.lugares ? ` (${s.lugares} lugares)` : ''}
                  </option>
                ))}
              </select>
            </Campo>
            <Campo etiqueta="Equipo de Mantenimiento vinculado (opcional)">
              <select
                value={form.equipo}
                onChange={(e) => setForm({ ...form, equipo: e.target.value })}
              >
                <option value="">Ninguno</option>
                {opciones?.equipos.map((eq) => (
                  <option key={eq.id} value={eq.id}>
                    {eq.nombre} ({eq.lugar})
                  </option>
                ))}
              </select>
            </Campo>
            <Campo etiqueta="Responsable (opcional)">
              <select
                value={form.responsable}
                onChange={(e) => setForm({ ...form, responsable: e.target.value })}
              >
                <option value="">Sin asignar</option>
                {opciones?.usuarios.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.nombre} ({u.username})
                  </option>
                ))}
              </select>
            </Campo>
            <label className="casilla">
              <input
                type="checkbox"
                checked={form.requiere_autorizacion}
                onChange={(e) => setForm({ ...form, requiere_autorizacion: e.target.checked })}
              />{' '}
              Requiere autorización para reservarse
            </label>
            <label className="casilla">
              <input
                type="checkbox"
                checked={form.activo}
                onChange={(e) => setForm({ ...form, activo: e.target.checked })}
              />{' '}
              Activo para reservas
            </label>
            <Campo etiqueta="Notas (opcional)">
              <textarea
                rows={3}
                maxLength={300}
                value={form.notas}
                onChange={(e) => setForm({ ...form, notas: e.target.value })}
              />
            </Campo>
            <div className="acciones">
              <button type="submit" className="btn">
                Guardar
              </button>
              <button type="button" className="btn secundario" onClick={() => setAbierto(false)}>
                Cancelar
              </button>
            </div>
          </form>
        </Panel>
      )}
    </>
  )
}

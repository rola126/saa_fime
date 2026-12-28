import { useCallback, useEffect, useState } from 'react'
import type { ChangeEvent, FormEvent } from 'react'
import { api, urlApi } from '../api/client'
import { primerMensaje } from '../api/errores'
import type { Insignia, OpcionesBadges, Pagina, ResumenBadges, TipoInsignia } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Campo } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import Paginacion from '../components/Paginacion'
import { manejaBadges } from '../modulos'

interface FormInsignia {
  id: number | null
  clave: string
  nombre: string
  tipo: TipoInsignia
  descripcion: string
  criterios: string
  etiquetas: string
  vigencia_dias: string
  color_acento: string
  actividad_ae: string
  activa: boolean
}

const VACIO: FormInsignia = {
  id: null,
  clave: '',
  nombre: '',
  tipo: 'MicroCredential',
  descripcion: '',
  criterios: '',
  etiquetas: '',
  vigencia_dias: '',
  color_acento: '#d9b44f',
  actividad_ae: '',
  activa: true,
}

export default function CatalogoBadges() {
  const { perfil } = useAuth()
  const gestiona = Boolean(perfil && manejaBadges(perfil))
  const [pagina, setPagina] = useState(1)
  const [busqueda, setBusqueda] = useState('')
  const [filtroActiva, setFiltroActiva] = useState('')
  const [lista, setLista] = useState<Pagina<Insignia> | null>(null)
  const [resumen, setResumen] = useState<ResumenBadges | null>(null)
  const [opciones, setOpciones] = useState<OpcionesBadges | null>(null)
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')
  const [form, setForm] = useState<FormInsignia | null>(null)
  const [guardando, setGuardando] = useState(false)
  const [errForm, setErrForm] = useState('')
  const [subiendo, setSubiendo] = useState(false)

  const cargar = useCallback(async () => {
    const q = new URLSearchParams({ page: String(pagina) })
    if (busqueda.trim()) q.set('q', busqueda.trim())
    if (filtroActiva) q.set('activa', filtroActiva)
    try {
      const [l, r, o] = await Promise.all([
        api.get<Pagina<Insignia>>(`/badges/insignias/?${q}`),
        api.get<ResumenBadges>('/badges/resumen/'),
        api.get<OpcionesBadges>('/badges/opciones/'),
      ])
      setLista(l)
      setResumen(r)
      setOpciones(o)
      setError('')
    } catch (e) {
      setError(primerMensaje(e))
    }
  }, [pagina, busqueda, filtroActiva])

  useEffect(() => {
    void cargar()
  }, [cargar])

  function abrirEditar(ins: Insignia) {
    setErrForm('')
    setForm({
      id: ins.id,
      clave: ins.clave,
      nombre: ins.nombre,
      tipo: ins.tipo,
      descripcion: ins.descripcion,
      criterios: ins.criterios,
      etiquetas: ins.etiquetas,
      vigencia_dias: ins.vigencia_dias ? String(ins.vigencia_dias) : '',
      color_acento: ins.color_acento,
      actividad_ae: ins.actividad_ae ? String(ins.actividad_ae) : '',
      activa: ins.activa,
    })
  }

  async function guardar(e: FormEvent) {
    e.preventDefault()
    if (!form) return
    setGuardando(true)
    setErrForm('')
    const cuerpo = {
      clave: form.clave.trim(),
      nombre: form.nombre.trim(),
      tipo: form.tipo,
      descripcion: form.descripcion.trim(),
      criterios: form.criterios.trim(),
      etiquetas: form.etiquetas.trim(),
      vigencia_dias: form.vigencia_dias.trim() ? Number(form.vigencia_dias) : null,
      color_acento: form.color_acento,
      actividad_ae: form.actividad_ae ? Number(form.actividad_ae) : null,
      activa: form.activa,
    }
    try {
      if (form.id) {
        await api.patch<Insignia>(`/badges/insignias/${form.id}/`, cuerpo)
        setAviso('Insignia actualizada.')
      } else {
        await api.post<Insignia>('/badges/insignias/', cuerpo)
        setAviso('Insignia creada en el catálogo.')
      }
      setForm(null)
      await cargar()
    } catch (err) {
      setErrForm(primerMensaje(err))
    } finally {
      setGuardando(false)
    }
  }

  async function subirImagen(insId: number, e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (!file) return
    setSubiendo(true)
    setErrForm('')
    try {
      const fd = new FormData()
      fd.append('imagen', file)
      await api.postForm<Insignia>(`/badges/insignias/${insId}/imagen/`, fd)
      setAviso('Imagen PNG personalizada guardada.')
      await cargar()
    } catch (err) {
      setErrForm(primerMensaje(err))
    } finally {
      setSubiendo(false)
      e.target.value = ''
    }
  }

  async function quitarImagen(insId: number) {
    setSubiendo(true)
    setErrForm('')
    try {
      await api.delete(`/badges/insignias/${insId}/imagen/`)
      setAviso('Imagen personalizada eliminada. Se usa el emblema FIME automático.')
      await cargar()
    } catch (err) {
      setErrForm(primerMensaje(err))
    } finally {
      setSubiendo(false)
    }
  }

  const insigniaActual = form?.id ? (lista?.results.find((i) => i.id === form.id) ?? null) : null

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Catálogo de insignias</h1>
        {gestiona && (
          <button
            className="btn"
            onClick={() => {
              setErrForm('')
              setForm({ ...VACIO })
            }}
          >
            Nueva insignia
          </button>
        )}
      </div>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {aviso && <p className="aviso">{aviso}</p>}

      {resumen && (
        <section className="bloque">
          <h2>Identidad Open Badges 3.0</h2>
          <p className="ayuda">
            Emisor DID: <strong>{resumen.did}</strong> ·{' '}
            <a href="/.well-known/did.json" target="_blank" rel="noreferrer">
              did.json
            </a>{' '}
            ·{' '}
            <a href={urlApi('/badges/publico/emisor/')} target="_blank" rel="noreferrer">
              Perfil del emisor
            </a>{' '}
            ·{' '}
            <a href={urlApi('/badges/publico/revocaciones/')} target="_blank" rel="noreferrer">
              Lista de revocaciones
            </a>
          </p>
          {!resumen.llave_propia && (
            <p className="ayuda">
              Aviso: aún se usa una llave Ed25519 derivada de <code>SECRET_KEY</code>. Antes de
              emitir insignias públicamente en producción, ejecuta{' '}
              <code>python manage.py generar_llave_badges</code> y configura{' '}
              <code>BADGES_LLAVE_PRIVADA</code>.
            </p>
          )}
        </section>
      )}

      <div className="herramientas">
        <input
          type="search"
          placeholder="Buscar por nombre, clave o habilidad…"
          value={busqueda}
          onChange={(e) => {
            setBusqueda(e.target.value)
            setPagina(1)
          }}
        />
        <div className="chips" role="group" aria-label="Estado">
          {[
            ['', 'Todas'],
            ['true', 'Activas'],
            ['false', 'Inactivas'],
          ].map(([valor, etiqueta]) => (
            <button
              key={valor}
              type="button"
              className={filtroActiva === valor ? 'chip activo' : 'chip'}
              onClick={() => {
                setFiltroActiva(valor)
                setPagina(1)
              }}
            >
              {etiqueta}
            </button>
          ))}
        </div>
      </div>

      {lista && lista.results.length === 0 ? (
        <div className="bloque">
          <p className="vacio">
            El catálogo inicia limpio. Cuando definas tu estrategia de insignias, crea la primera
            aquí (por ejemplo, «Programador Jr. en Python»).
          </p>
          {gestiona && (
            <button
              className="btn"
              onClick={() => {
                setErrForm('')
                setForm({ ...VACIO })
              }}
            >
              Crear primera insignia
            </button>
          )}
        </div>
      ) : (
        <table className="tabla-responsiva">
          <thead>
            <tr>
              <th>Emblema</th>
              <th>Insignia</th>
              <th>Tipo</th>
              <th>Emitidas</th>
              <th>Estado</th>
              {gestiona && <th>Acciones</th>}
            </tr>
          </thead>
          <tbody>
            {lista?.results.map((ins) => (
              <tr key={ins.id}>
                <td data-label="Emblema">
                  <img
                    className="badge-emblema-mini"
                    src={urlApi(`/badges/publico/insignias/${ins.clave}/imagen.png`)}
                    alt={ins.nombre}
                  />
                </td>
                <td data-label="Insignia">
                  <strong>{ins.nombre}</strong>
                  <br />
                  <span className="ayuda">
                    Clave: <code>{ins.clave}</code>
                    {ins.lista_etiquetas.length > 0 ? ` · ${ins.lista_etiquetas.join(', ')}` : ''}
                  </span>
                </td>
                <td data-label="Tipo">{ins.tipo_texto}</td>
                <td data-label="Emitidas">
                  {ins.vigentes} vigentes ({ins.total_emitidas} total)
                </td>
                <td data-label="Estado">
                  <span className={`etiqueta ${ins.activa ? 'pagado' : 'cancelado'}`}>
                    {ins.activa ? 'Activa' : 'Inactiva'}
                  </span>
                </td>
                {gestiona && (
                  <td data-label="Acciones">
                    <button type="button" className="como-enlace" onClick={() => abrirEditar(ins)}>
                      Editar
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {lista && <Paginacion pagina={pagina} total={lista.count} onCambio={setPagina} />}

      {form && (
        <Panel
          titulo={form.id ? `Editar: ${form.nombre}` : 'Nueva insignia (Open Badges 3.0)'}
          onCerrar={() => setForm(null)}
        >
          <form onSubmit={(e) => void guardar(e)}>
            <Campo etiqueta="Nombre">
              <input
                required
                value={form.nombre}
                placeholder="Ej. Programador Jr. en Python"
                onChange={(e) => setForm({ ...form, nombre: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Clave URL (opcional, se genera sola)">
              <input
                value={form.clave}
                placeholder="ej. programador-jr-en-python"
                onChange={(e) => setForm({ ...form, clave: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Tipo de logro (OB 3.0)">
              <select
                value={form.tipo}
                onChange={(e) => setForm({ ...form, tipo: e.target.value as TipoInsignia })}
              >
                {(opciones?.tipos ?? []).map((t) => (
                  <option key={t.valor} value={t.valor}>
                    {t.etiqueta}
                  </option>
                ))}
              </select>
            </Campo>
            <Campo etiqueta="Descripción">
              <textarea
                required
                rows={3}
                placeholder="Qué acredita esta insignia…"
                value={form.descripcion}
                onChange={(e) => setForm({ ...form, descripcion: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Criterios de obtención">
              <textarea
                required
                rows={3}
                placeholder="Requisitos, proyecto o evaluación aprobada…"
                value={form.criterios}
                onChange={(e) => setForm({ ...form, criterios: e.target.value })}
              />
            </Campo>
            <Campo etiqueta="Habilidades / etiquetas (separadas por coma)">
              <input
                value={form.etiquetas}
                placeholder="Python, Programación, Backend"
                onChange={(e) => setForm({ ...form, etiquetas: e.target.value })}
              />
            </Campo>
            <div className="edicion-campos">
              <Campo etiqueta="Vigencia en días (vacío = permanente)">
                <input
                  type="number"
                  min={1}
                  value={form.vigencia_dias}
                  onChange={(e) => setForm({ ...form, vigencia_dias: e.target.value })}
                />
              </Campo>
              <Campo etiqueta="Color de acento del emblema">
                <input
                  type="color"
                  value={form.color_acento}
                  onChange={(e) => setForm({ ...form, color_acento: e.target.value })}
                />
              </Campo>
            </div>
            {(opciones?.actividades_ae.length ?? 0) > 0 && (
              <Campo etiqueta="Vincular a actividad extracurricular (opcional)">
                <select
                  value={form.actividad_ae}
                  onChange={(e) => setForm({ ...form, actividad_ae: e.target.value })}
                >
                  <option value="">Ninguna</option>
                  {opciones?.actividades_ae.map((a) => (
                    <option key={a.id} value={String(a.id)}>
                      {a.nombre} ({a.periodo})
                    </option>
                  ))}
                </select>
              </Campo>
            )}
            <label className="casilla">
              <input
                type="checkbox"
                checked={form.activa}
                onChange={(e) => setForm({ ...form, activa: e.target.checked })}
              />
              Insignia activa (permite nuevas emisiones)
            </label>

            {insigniaActual && (
              <section className="bloque">
                <h3>Imagen del emblema (PNG)</h3>
                <div className="badge-publico-cabecera">
                  <img
                    className="badge-emblema-mini"
                    src={urlApi(
                      `/badges/publico/insignias/${insigniaActual.clave}/imagen.png?v=${encodeURIComponent(insigniaActual.actualizada)}`,
                    )}
                    alt={insigniaActual.nombre}
                  />
                  <div>
                    <p className="ayuda">
                      {insigniaActual.con_imagen
                        ? `Personalizada: ${insigniaActual.imagen_nombre}`
                        : 'Automática (emblema FIME generado). Puedes subir un PNG, JPG o WebP (máx. 2 MB).'}
                    </p>
                    <input
                      type="file"
                      accept="image/png,image/jpeg,image/webp"
                      disabled={subiendo}
                      onChange={(e) => void subirImagen(insigniaActual.id, e)}
                    />
                    {insigniaActual.con_imagen && (
                      <div className="acciones">
                        <button
                          type="button"
                          className="btn secundario"
                          disabled={subiendo}
                          onClick={() => void quitarImagen(insigniaActual.id)}
                        >
                          Quitar imagen personalizada
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              </section>
            )}

            {errForm && (
              <p className="error" role="alert">
                {errForm}
              </p>
            )}
            <div className="acciones">
              <button type="submit" className="btn" disabled={guardando}>
                {guardando ? 'Guardando…' : form.id ? 'Guardar cambios' : 'Crear insignia'}
              </button>
              <button type="button" className="btn secundario" onClick={() => setForm(null)}>
                Cancelar
              </button>
            </div>
          </form>
        </Panel>
      )}
    </>
  )
}

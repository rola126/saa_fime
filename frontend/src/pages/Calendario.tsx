import { useState } from 'react'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { ETIQUETA_EVENTO, ETIQUETA_PUBLICO } from '../api/types'
import type {
  CategoriaEvento,
  EventoCalendario,
  Pagina,
  PublicoComunicacion,
  JuntaPorVenir,
} from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import MisReuniones from '../components/MisReuniones'
import Paginacion from '../components/Paginacion'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, MarcoDeFormulario } from '../components/administracion/Formulario'
import { usa } from '../modulos'
import { comoCampo, soloDia } from '../utils/fecha'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }
const CATEGORIAS = Object.keys(ETIQUETA_EVENTO) as CategoriaEvento[]
const PUBLICOS = Object.keys(ETIQUETA_PUBLICO) as PublicoComunicacion[]

/** Calendario interno de la Facultad: inhábiles, vacaciones, cuotas, exámenes y academias. */
export default function Calendario() {
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const [pasadas, setPasadas] = useState(false)
  const [categoria, setCategoria] = useState('')
  const [busqueda, setBusqueda] = useState('')
  const [pagina, setPagina] = useState(1)
  const [editando, setEditando] = useState<EventoCalendario | 'nuevo' | null>(null)
  const publica = Boolean(perfil?.es_admin || perfil?.permisos?.publica_comunicacion)

  const filtros = new URLSearchParams({ categoria, q: busqueda.trim(), page: String(pagina) })
  if (!pasadas) filtros.set('desde', comoCampo())
  const { datos, error, recargar } = useDatos<Pagina<EventoCalendario>>(
    `/comunicacion/eventos/?${filtros}`,
    'No se pudo cargar el calendario.',
  )
  const mias = useDatos<JuntaPorVenir[]>(
    usa(perfil, 'docentes') ? '/docentes/mio/reuniones/' : null,
    'No se pudieron cargar tus reuniones de academia.',
  )

  const juntas = useDatos<JuntaPorVenir[]>(
    usa(perfil, 'oficios') ? '/oficios/minutas/proximas/' : null,
    'No se pudieron cargar tus juntas.',
  )

  async function borrar(ev: EventoCalendario) {
    if (!window.confirm(`¿Borrar «${ev.titulo}»?`)) return
    try {
      await api.delete(`/comunicacion/eventos/${ev.id}/`)
      avisar('Fecha borrada del calendario.')
      recargar()
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Calendario interno</h1>
        {publica && (
          <button className="btn" onClick={() => setEditando('nuevo')}>
            Agregar fecha
          </button>
        )}
      </div>
      <p className="ayuda">
        Los días marcados como «Día inhábil» o «Vacaciones» no cuentan en los plazos por días
        hábiles: las fichas de inscripción, Atención, Protección de datos y las rutinas.
      </p>
      {mias.error && <p className="error">{mias.error}</p>}
      <MisReuniones reuniones={mias.datos ?? []} onCambio={mias.recargar} />
      {juntas.error && <p className="error">{juntas.error}</p>}
      <MisReuniones
        titulo="Tus próximas juntas"
        ruta="/oficios/minutas/"
        reuniones={juntas.datos ?? []}
        onCambio={juntas.recargar}
      />
      <div className="herramientas">
        <input
          type="search"
          placeholder="Buscar por título o descripción"
          aria-label="Buscar en calendario"
          value={busqueda}
          onChange={(e) => {
            setBusqueda(e.target.value)
            setPagina(1)
          }}
        />
        <select
          aria-label="Filtrar por categoría"
          value={categoria}
          onChange={(e) => {
            setCategoria(e.target.value)
            setPagina(1)
          }}
        >
          <option value="">Todas las categorías</option>
          {CATEGORIAS.map((c) => (
            <option key={c} value={c}>
              {ETIQUETA_EVENTO[c]}
            </option>
          ))}
        </select>
        <div className="chips" role="group" aria-label="Qué fechas ver">
          {(
            [
              [false, 'De hoy en adelante'],
              [true, 'Todas'],
            ] as const
          ).map(([valor, texto]) => (
            <button
              key={texto}
              className={pasadas === valor ? 'chip activo' : 'chip'}
              aria-pressed={pasadas === valor}
              onClick={() => {
                setPasadas(valor)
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
                <th>Fechas</th>
                <th>Título</th>
                <th>Categoría</th>
                <th>Público</th>
                {publica && <th />}
              </tr>
            </thead>
            <tbody>
              {datos.results.map((ev) => (
                <tr key={ev.id}>
                  <td data-label="Fechas">
                    {ev.inicio === ev.fin
                      ? soloDia(ev.inicio)
                      : `${soloDia(ev.inicio)} — ${soloDia(ev.fin)}`}
                  </td>
                  <td data-label="Título">
                    <strong>{ev.titulo}</strong>
                    {ev.descripcion && <span className="sub">{ev.descripcion}</span>}
                  </td>
                  <td data-label="Categoría">
                    <span
                      className={`etiqueta ${ev.categoria === 'inhabil' || ev.categoria === 'vacaciones' ? 'beca' : ''}`}
                    >
                      {ETIQUETA_EVENTO[ev.categoria]}
                    </span>
                  </td>
                  <td data-label="Público">{ETIQUETA_PUBLICO[ev.publico]}</td>
                  {publica && (
                    <td>
                      <div className="acciones">
                        <button className="btn secundario pequeno" onClick={() => setEditando(ev)}>
                          Editar
                        </button>
                        <button className="btn secundario pequeno" onClick={() => void borrar(ev)}>
                          Borrar
                        </button>
                      </div>
                    </td>
                  )}
                </tr>
              ))}
              {datos.results.length === 0 && (
                <tr>
                  <td colSpan={publica ? 5 : 4}>No hay fechas en esta vista.</td>
                </tr>
              )}
            </tbody>
          </table>
          <Paginacion pagina={pagina} total={datos.count} onCambio={setPagina} />
        </>
      )}
      {editando && (
        <FormEvento
          evento={editando === 'nuevo' ? null : editando}
          onGuardado={() => {
            avisar('Fecha guardada.')
            setEditando(null)
            recargar()
          }}
          onCancelar={() => setEditando(null)}
        />
      )}
    </>
  )
}

function FormEvento({
  evento,
  onGuardado,
  onCancelar,
}: {
  evento: EventoCalendario | null
  onGuardado: () => void
  onCancelar: () => void
}) {
  const [titulo, setTitulo] = useState(evento?.titulo ?? '')
  const [categoria, setCategoria] = useState<CategoriaEvento>(evento?.categoria ?? 'evento')
  const [inicio, setInicio] = useState(evento?.inicio ?? comoCampo())
  const [fin, setFin] = useState(evento?.fin ?? comoCampo())
  const [publico, setPublico] = useState<PublicoComunicacion>(evento?.publico ?? 'todos')
  const [descripcion, setDescripcion] = useState(evento?.descripcion ?? '')
  const [errores, setErrores] = useState<ErroresDeFormulario>(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    const cuerpo = {
      titulo: titulo.trim(),
      categoria,
      inicio,
      fin,
      publico,
      descripcion: descripcion.trim(),
    }
    try {
      if (evento) {
        await api.patch(`/comunicacion/eventos/${evento.id}/`, cuerpo)
      } else {
        await api.post('/comunicacion/eventos/', cuerpo)
      }
      onGuardado()
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={evento ? 'Editar fecha' : 'Agregar fecha'}
      guardando={guardando}
      general={errores.general}
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
    >
      <Campo etiqueta="Título" error={errores.campos.titulo}>
        <input
          value={titulo}
          maxLength={160}
          required
          onChange={(e) => setTitulo(e.target.value)}
        />
      </Campo>
      <Campo etiqueta="Categoría" error={errores.campos.categoria}>
        <select value={categoria} onChange={(e) => setCategoria(e.target.value as CategoriaEvento)}>
          {CATEGORIAS.map((c) => (
            <option key={c} value={c}>
              {ETIQUETA_EVENTO[c]}
            </option>
          ))}
        </select>
      </Campo>
      <Campo etiqueta="Inicio" error={errores.campos.inicio}>
        <input type="date" value={inicio} required onChange={(e) => setInicio(e.target.value)} />
      </Campo>
      <Campo etiqueta="Fin" error={errores.campos.fin}>
        <input type="date" value={fin} required onChange={(e) => setFin(e.target.value)} />
      </Campo>
      <Campo etiqueta="¿Para quién?" error={errores.campos.publico}>
        <select value={publico} onChange={(e) => setPublico(e.target.value as PublicoComunicacion)}>
          {PUBLICOS.map((p) => (
            <option key={p} value={p}>
              {ETIQUETA_PUBLICO[p]}
            </option>
          ))}
        </select>
      </Campo>
      <Campo etiqueta="Descripción (opcional)" error={errores.campos.descripcion}>
        <textarea
          rows={3}
          maxLength={1000}
          value={descripcion}
          onChange={(e) => setDescripcion(e.target.value)}
        />
      </Campo>
    </MarcoDeFormulario>
  )
}

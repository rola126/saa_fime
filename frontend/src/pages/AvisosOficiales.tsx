import { useState } from 'react'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { ETIQUETA_PUBLICO } from '../api/types'
import type { AvisoOficial, Carrera, Pagina, PublicoComunicacion } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import Paginacion from '../components/Paginacion'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, Casilla, MarcoDeFormulario } from '../components/administracion/Formulario'
import { comoCampo, soloDia } from '../utils/fecha'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }
const PUBLICOS = Object.keys(ETIQUETA_PUBLICO) as PublicoComunicacion[]

/** Avisos oficiales segmentados por público, carrera y semestre. */
export default function AvisosOficiales() {
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const [estado, setEstado] = useState('vigentes')
  const [busqueda, setBusqueda] = useState('')
  const [pagina, setPagina] = useState(1)
  const [editando, setEditando] = useState<AvisoOficial | 'nuevo' | null>(null)
  const publica = Boolean(perfil?.es_admin || perfil?.permisos?.publica_comunicacion)

  const filtros = new URLSearchParams({ estado, q: busqueda.trim(), page: String(pagina) })
  const { datos, error, recargar } = useDatos<Pagina<AvisoOficial>>(
    `/comunicacion/avisos/?${filtros}`,
    'No se pudieron cargar los avisos.',
  )

  async function borrar(a: AvisoOficial) {
    if (!window.confirm(`¿Borrar el aviso «${a.titulo}»?`)) return
    try {
      await api.delete(`/comunicacion/avisos/${a.id}/`)
      avisar('Aviso borrado.')
      recargar()
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Avisos oficiales</h1>
        {publica && (
          <button className="btn" onClick={() => setEditando('nuevo')}>
            Publicar aviso
          </button>
        )}
      </div>
      <div className="herramientas">
        <input
          type="search"
          placeholder="Buscar por título o texto"
          aria-label="Buscar avisos"
          value={busqueda}
          onChange={(e) => {
            setBusqueda(e.target.value)
            setPagina(1)
          }}
        />
        <div className="chips" role="group" aria-label="Filtrar avisos">
          {(
            [
              ['vigentes', 'Vigentes'],
              ['programados', 'Programados'],
              ['inactivos', 'Vencidos o pausados'],
              ['todos', 'Todos'],
            ] as const
          ).map(([clave, texto]) => (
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
          {datos.results.map((a) => (
            <article
              key={a.id}
              className={
                a.prioridad === 'importante' ? 'aviso-oficial importante' : 'aviso-oficial'
              }
            >
              <div className="encabezado-seccion">
                <h3>
                  {a.prioridad === 'importante' && (
                    <>
                      <span className="etiqueta beca">Importante</span>{' '}
                    </>
                  )}
                  {a.titulo}
                </h3>
                {publica && (
                  <div className="acciones">
                    <button className="btn secundario pequeno" onClick={() => setEditando(a)}>
                      Editar
                    </button>
                    <button className="btn secundario pequeno" onClick={() => void borrar(a)}>
                      Borrar
                    </button>
                  </div>
                )}
              </div>
              <p className="texto-libre">{a.cuerpo}</p>
              <p className="ayuda">
                Del {soloDia(a.desde)} al {soloDia(a.hasta)} · {ETIQUETA_PUBLICO[a.publico]}
                {a.carrera_nombre && ` · ${a.carrera_nombre}`}
                {a.semestre && ` · ${a.semestre}.º semestre`}
                {!a.activo && ' · Pausado'}
              </p>
            </article>
          ))}
          {datos.results.length === 0 && <p className="vacio">No hay avisos en esta vista.</p>}
          <Paginacion pagina={pagina} total={datos.count} onCambio={setPagina} />
        </>
      )}
      {editando && (
        <FormAviso
          aviso={editando === 'nuevo' ? null : editando}
          onGuardado={() => {
            avisar('Aviso guardado.')
            setEditando(null)
            recargar()
          }}
          onCancelar={() => setEditando(null)}
        />
      )}
    </>
  )
}

function FormAviso({
  aviso,
  onGuardado,
  onCancelar,
}: {
  aviso: AvisoOficial | null
  onGuardado: () => void
  onCancelar: () => void
}) {
  const { datos: carreras } = useDatos<Carrera[]>('/carreras/', 'No se pudieron cargar carreras.')
  const [titulo, setTitulo] = useState(aviso?.titulo ?? '')
  const [cuerpo, setCuerpo] = useState(aviso?.cuerpo ?? '')
  const [prioridad, setPrioridad] = useState<'normal' | 'importante'>(aviso?.prioridad ?? 'normal')
  const [desde, setDesde] = useState(aviso?.desde ?? comoCampo())
  const [hasta, setHasta] = useState(aviso?.hasta ?? comoCampo())
  const [publico, setPublico] = useState<PublicoComunicacion>(aviso?.publico ?? 'todos')
  const [carrera, setCarrera] = useState(aviso?.carrera ? String(aviso.carrera) : '')
  const [semestre, setSemestre] = useState(aviso?.semestre ? String(aviso.semestre) : '')
  const [activo, setActivo] = useState(aviso?.activo ?? true)
  const [errores, setErrores] = useState<ErroresDeFormulario>(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    const datos = {
      titulo: titulo.trim(),
      cuerpo: cuerpo.trim(),
      prioridad,
      desde,
      hasta,
      publico,
      carrera: carrera ? Number(carrera) : null,
      semestre: semestre ? Number(semestre) : null,
      activo,
    }
    try {
      if (aviso) {
        await api.patch(`/comunicacion/avisos/${aviso.id}/`, datos)
      } else {
        await api.post('/comunicacion/avisos/', datos)
      }
      onGuardado()
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={aviso ? 'Editar aviso' : 'Publicar aviso'}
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
      <Campo etiqueta="Mensaje" error={errores.campos.cuerpo}>
        <textarea
          rows={4}
          maxLength={3000}
          required
          value={cuerpo}
          onChange={(e) => setCuerpo(e.target.value)}
        />
      </Campo>
      <Campo etiqueta="Prioridad" error={errores.campos.prioridad}>
        <select
          value={prioridad}
          onChange={(e) => setPrioridad(e.target.value as 'normal' | 'importante')}
        >
          <option value="normal">Normal</option>
          <option value="importante">Importante (destacado arriba)</option>
        </select>
      </Campo>
      <Campo etiqueta="Mostrar desde" error={errores.campos.desde}>
        <input type="date" value={desde} required onChange={(e) => setDesde(e.target.value)} />
      </Campo>
      <Campo etiqueta="Mostrar hasta" error={errores.campos.hasta}>
        <input type="date" value={hasta} required onChange={(e) => setHasta(e.target.value)} />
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
      {(publico === 'todos' || publico === 'alumnos') && (
        <>
          <Campo etiqueta="Solo los alumnos de (opcional)" error={errores.campos.carrera}>
            <select value={carrera} onChange={(e) => setCarrera(e.target.value)}>
              <option value="">Todas las carreras</option>
              {carreras?.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.nombre}
                </option>
              ))}
            </select>
          </Campo>
          <Campo
            etiqueta="Solo los alumnos del semestre (opcional)"
            error={errores.campos.semestre}
          >
            <input
              type="number"
              min={1}
              max={20}
              value={semestre}
              onChange={(e) => setSemestre(e.target.value)}
            />
          </Campo>
        </>
      )}
      <Casilla etiqueta="Activo" marcada={activo} onCambio={setActivo} />
    </MarcoDeFormulario>
  )
}

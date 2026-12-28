import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { primerMensaje } from '../../api/errores'
import { ETIQUETA_ESTADO } from '../../api/types'
import type {
  AlumnoGestion,
  CargaPadron,
  Carrera,
  EstadoAlumno,
  Pagina,
  ResumenAlumnos,
} from '../../api/types'
import { useDatos } from '../../api/useDatos'
import { useAuth } from '../../auth/AuthContext'
import ElegirPlan from '../../components/ElegirPlan'
import { useAvisar } from '../../components/administracion/contextoAvisos'
import { usa } from '../../modulos'
import PadronPanel from './PadronPanel'

type Filtro = 'activos' | 'sin_carrera' | 'por_clasificar' | 'egresados' | 'bajas' | 'todos'

const FILTROS: { clave: Filtro; texto: string; cuenta: (r: ResumenAlumnos) => number }[] = [
  { clave: 'activos', texto: 'Activos', cuenta: (r) => r.activos },
  { clave: 'sin_carrera', texto: 'Sin carrera', cuenta: (r) => r.sin_carrera },
  { clave: 'por_clasificar', texto: 'Por clasificar', cuenta: (r) => r.por_clasificar },
  { clave: 'egresados', texto: 'Egresados', cuenta: (r) => r.egresados },
  { clave: 'bajas', texto: 'Bajas', cuenta: (r) => r.bajas },
  { clave: 'todos', texto: 'Todos', cuenta: (r) => r.total },
]

const ESTATUS: Record<string, string> = { AR: 'Regular', AI: 'Irregular', NI: 'Nuevo ingreso' }
const ESTADOS = Object.keys(ETIQUETA_ESTADO) as EstadoAlumno[]
const ESPERA_BUSQUEDA_MS = 300

const fechaLarga = (iso: string) =>
  new Date(iso).toLocaleDateString('es-MX', { day: 'numeric', month: 'long', year: 'numeric' })

function Ultima({ carga }: { carga: CargaPadron }) {
  return (
    <p className="ayuda">
      Último padrón: <strong>ciclo {carga.ciclo || '—'}</strong>
      {carga.fecha_del_padron && ` (${carga.fecha_del_padron})`}, cargado el{' '}
      {fechaLarga(carga.fecha)} por {carga.usuario}: {carga.nuevos} nuevos, {carga.actualizados}{' '}
      actualizados, {carga.desactivados} dejaron de aparecer.
    </p>
  )
}

export default function Alumnos() {
  const avisar = useAvisar()
  const { perfil } = useAuth()
  // Control Escolar y Secretaría Académica solo cambian la carrera.
  const esAdmin = perfil?.es_admin === true
  const [filtro, setFiltro] = useState<Filtro>('activos')
  const [busqueda, setBusqueda] = useState('')
  const [q, setQ] = useState('')
  const [pagina, setPagina] = useState(1)
  // Cada elegido con su estado: a un activo no se le puede clasificar como inactivo.
  const [seleccion, setSeleccion] = useState<Map<number, EstadoAlumno>>(new Map())
  const [plan, setPlan] = useState('')
  const [cargando, setCargando] = useState(false)

  // La búsqueda espera a que se deje de escribir para no pedir una página por cada letra.
  useEffect(() => {
    const espera = setTimeout(() => {
      const nueva = busqueda.trim()
      if (nueva === q) return // no cambió nada: no se pierde la selección ni la página
      setQ(nueva)
      setPagina(1)
      setSeleccion(new Map())
    }, ESPERA_BUSQUEDA_MS)
    return () => clearTimeout(espera)
  }, [busqueda, q])

  const resumen = useDatos<ResumenAlumnos>(
    '/gestion/alumnos/resumen/',
    'No se pudo cargar el resumen de alumnos.',
    60_000,
  )
  const ruta = `/gestion/alumnos/?estado=${filtro}&q=${encodeURIComponent(q)}&page=${pagina}`
  const lista = useDatos<Pagina<AlumnoGestion>>(
    ruta,
    'No se pudo cargar la lista de alumnos.',
    60_000,
  )

  const carreras = useDatos<Carrera[]>('/carreras/', 'No se pudieron cargar las carreras.', 60_000)

  const r = resumen.datos
  const alumnos = lista.datos?.results ?? []
  const total = lista.datos?.count ?? 0
  const paginas = Math.max(1, Math.ceil(total / 50))
  const sinPadron = r !== null && r.ultima_carga === null && r.total === 0

  function refrescar() {
    resumen.recargar()
    lista.recargar()
  }

  function cambiarFiltro(nuevo: Filtro) {
    setFiltro(nuevo)
    setPagina(1)
    setSeleccion(new Map())
  }

  async function cambiarEstado(a: AlumnoGestion, estado: EstadoAlumno) {
    try {
      await api.patch(`/gestion/alumnos/${a.id}/`, { estado })
      avisar(`«${a.nombre}»: ${ETIQUETA_ESTADO[estado].toLowerCase()}.`)
      refrescar()
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  async function clasificar(estado: Exclude<EstadoAlumno, 'activo'>) {
    try {
      const { actualizados } = await api.post<{ actualizados: number }>(
        '/gestion/alumnos/clasificar/',
        { ids: [...seleccion.keys()], estado },
      )
      setSeleccion(new Map())
      avisar(`${actualizados} alumnos: ${ETIQUETA_ESTADO[estado].toLowerCase()}.`)
      refrescar()
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  async function cambiarCarrera(e: FormEvent) {
    e.preventDefault()
    try {
      const { actualizados } = await api.post<{ actualizados: number }>(
        '/gestion/alumnos/cambiar-carrera/',
        { ids: [...seleccion.keys()], plan: Number(plan) },
      )
      setSeleccion(new Map())
      setPlan('')
      setPagina(1) // en «Sin carrera» salen de la lista, y esa página puede ya no existir
      avisar(
        actualizados === 1
          ? 'Se cambió la carrera.'
          : `${actualizados} alumnos cambiaron de carrera.`,
      )
      refrescar()
    } catch (error) {
      avisar(primerMensaje(error), 'error')
    }
  }

  function alternar({ id, estado }: AlumnoGestion) {
    setSeleccion((s) => {
      const nueva = new Map(s)
      if (!nueva.delete(id)) nueva.set(id, estado)
      return nueva
    })
  }

  const todosMarcados = alumnos.every((a) => seleccion.has(a.id))
  const soloInactivos = ![...seleccion.values()].includes('activo')

  function marcarPagina(marcar: boolean) {
    setSeleccion((s) => {
      const nueva = new Map(s)
      for (const a of alumnos) {
        if (marcar) nueva.set(a.id, a.estado)
        else nueva.delete(a.id)
      }
      return nueva
    })
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Alumnos</h1>
        {esAdmin && (
          <button className="btn" onClick={() => setCargando(true)}>
            Actualizar padrón
          </button>
        )}
      </div>
      {!esAdmin && (
        <p className="ayuda">
          Elige a uno o a varios para poner o corregir su carrera y su plan. Los documentos ya
          hechos no cambian. Lo demás lo cambia el administrador.
        </p>
      )}
      {esAdmin && (
        <p className="ayuda">
          Cada vez que quieras, sube el «Padrón de Estudiantes» completo: se actualiza a quien ya
          está, se agrega a quien es nuevo y quien ya no aparece pasa a inactivo, como{' '}
          <strong>egresado</strong> o como <strong>baja</strong>. Con un padrón cargado, solo se
          emiten documentos a alumnos <strong>activos</strong>; los documentos con «Acepta
          egresados» (la Constancia de Terminación) se emiten solo a <strong>egresados</strong> (o a
          una matrícula que no existe, que se presume egresada), nunca a un activo; a las bajas,
          ninguno.
        </p>
      )}
      {r?.ultima_carga && <Ultima carga={r.ultima_carga} />}
      {(resumen.error || lista.error || carreras.error) && (
        <p className="error">{resumen.error || lista.error || carreras.error}</p>
      )}

      {sinPadron ? (
        <div className="vacio">
          <p>Todavía no se ha cargado ningún padrón.</p>
          {esAdmin && (
            <button className="btn" onClick={() => setCargando(true)}>
              Subir el padrón
            </button>
          )}
        </div>
      ) : (
        r && (
          <>
            <div className="herramientas">
              <input
                type="search"
                placeholder="Buscar por matrícula o nombre"
                aria-label="Buscar alumnos"
                value={busqueda}
                onChange={(e) => setBusqueda(e.target.value)}
              />
              <div className="chips" role="group" aria-label="Filtrar por estado">
                {FILTROS.map((f) => (
                  <button
                    key={f.clave}
                    className={filtro === f.clave ? 'chip activo' : 'chip'}
                    aria-pressed={filtro === f.clave}
                    onClick={() => cambiarFiltro(f.clave)}
                  >
                    {f.texto} <span className="chip-cuenta">{f.cuenta(r)}</span>
                  </button>
                ))}
              </div>
            </div>

            {alumnos.length > 0 && (
              <div className="barra-seleccion" role="group" aria-label="Cambiar a varios alumnos">
                <label className="casilla-linea">
                  <input
                    type="checkbox"
                    checked={todosMarcados}
                    onChange={(e) => marcarPagina(e.target.checked)}
                  />
                  Elegir a todos los de esta página
                </label>
                {seleccion.size > 0 && (
                  <>
                    <span>{seleccion.size} elegidos:</span>
                    <form className="acciones" onSubmit={(e) => void cambiarCarrera(e)}>
                      <label className="casilla-linea">
                        Carrera y plan
                        <ElegirPlan
                          carreras={carreras.datos ?? []}
                          valor={plan}
                          onCambio={setPlan}
                        />
                      </label>
                      <button className="btn pequeno">Cambiar carrera</button>
                    </form>
                  </>
                )}
                {esAdmin && seleccion.size > 0 && soloInactivos && (
                  <>
                    <button className="btn pequeno" onClick={() => void clasificar('egresado')}>
                      Son egresados
                    </button>
                    <button className="btn pequeno" onClick={() => void clasificar('baja')}>
                      Son bajas
                    </button>
                    <button
                      className="btn pequeno secundario"
                      onClick={() => void clasificar('por_clasificar')}
                    >
                      Por clasificar
                    </button>
                  </>
                )}
              </div>
            )}

            <ul className="filas compactas">
              {alumnos.map((a) => (
                <li key={a.id} className={a.estado === 'activo' ? 'fila' : 'fila apagada'}>
                  <input
                    type="checkbox"
                    aria-label={`Elegir a ${a.nombre}`}
                    checked={seleccion.has(a.id)}
                    onChange={() => alternar(a)}
                  />
                  <div className="fila-datos">
                    <strong>{a.nombre}</strong>
                    <div className="ayuda">
                      {[
                        a.matricula,
                        a.semestre ? `${a.semestre}.º semestre` : '',
                        ESTATUS[a.estatus] ?? a.estatus,
                        a.carrera && `${a.carrera}, plan ${a.plan}`,
                      ]
                        .filter(Boolean)
                        .join(' · ')}
                      {a.documentos > 0 &&
                        ` · ${a.documentos} ${a.documentos === 1 ? 'documento' : 'documentos'}`}
                    </div>
                  </div>
                  <Link to={`/expediente/${a.matricula}`} aria-label={`Expediente de ${a.nombre}`}>
                    Expediente
                  </Link>
                  {usa(perfil, 'pagos') && (
                    <Link to={`/pagos/alumno/${a.matricula}`} aria-label={`Pagos de ${a.nombre}`}>
                      Pagos
                    </Link>
                  )}
                  {esAdmin ? (
                    <select
                      className="estado-alumno"
                      aria-label={`Estado de ${a.nombre}`}
                      value={a.estado}
                      onChange={(e) => void cambiarEstado(a, e.target.value as EstadoAlumno)}
                    >
                      {ESTADOS.map((e) => (
                        <option key={e} value={e}>
                          {ETIQUETA_ESTADO[e]}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <span>{ETIQUETA_ESTADO[a.estado]}</span>
                  )}
                </li>
              ))}
            </ul>
            {lista.datos && alumnos.length === 0 && <p>Ningún alumno coincide.</p>}

            {paginas > 1 && (
              <nav className="paginas" aria-label="Páginas">
                <button
                  className="btn pequeno secundario"
                  disabled={pagina <= 1}
                  onClick={() => setPagina(pagina - 1)}
                >
                  ← Anterior
                </button>
                <span>
                  Página {pagina} de {paginas} · {total} alumnos
                </span>
                <button
                  className="btn pequeno secundario"
                  disabled={pagina >= paginas}
                  onClick={() => setPagina(pagina + 1)}
                >
                  Siguiente →
                </button>
              </nav>
            )}
          </>
        )
      )}

      {cargando && (
        <PadronPanel
          onCerrar={() => setCargando(false)}
          onCargado={(carga) => {
            setCargando(false)
            avisar(
              `Padrón cargado: ${carga.nuevos} nuevos, ${carga.actualizados} actualizados, ${carga.desactivados} dejaron de aparecer.`,
            )
            setFiltro('activos')
            setPagina(1)
            refrescar()
          }}
        />
      )}
    </>
  )
}

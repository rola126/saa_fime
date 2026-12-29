import { useState } from 'react'
import { api } from '../../api/client'
import { erroresDeFormulario, primerMensaje } from '../../api/errores'
import type { ErroresDeFormulario } from '../../api/errores'
import type {
  GrupoPermisos,
  ModuloGestion,
  Permisos,
  PlantillaGrupo,
  UsuarioGestion,
} from '../../api/types'
import { useDatos } from '../../api/useDatos'
import { useAvisar } from '../../components/administracion/contextoAvisos'
import { Campo, Casilla, MarcoDeFormulario } from '../../components/administracion/Formulario'
import Panel from '../../components/administracion/Panel'
import PermisosPorModulo from '../../components/administracion/PermisosPorModulo'
import { NINGUNO } from '../../modulos'
import { resumenCortoGrupo } from '../../utils/permisos'
import { contiene } from '../../utils/texto'

const nombreDe = (u: UsuarioGestion) => `${u.first_name} ${u.last_name}`.trim()

/** Permisos que comparten varias personas. */
export default function Grupos() {
  const avisar = useAvisar()
  const { datos, error, recargar } = useDatos<GrupoPermisos[]>(
    '/gestion/grupos/',
    'No se pudieron cargar los grupos.',
  )
  const modulos = useDatos<ModuloGestion[]>(
    '/gestion/modulos/',
    'No se pudieron cargar los módulos.',
  )
  const plantillas = useDatos<PlantillaGrupo[]>(
    '/gestion/grupos/plantillas/',
    'No se pudieron cargar los grupos recomendados.',
  )
  const [editando, setEditando] = useState<GrupoPermisos | 'nuevo' | null>(null)
  const [miembrosDe, setMiembrosDe] = useState<GrupoPermisos | null>(null)
  const [viendoPlantillas, setViendoPlantillas] = useState(false)

  const modulosLista = Array.isArray(modulos.datos) ? modulos.datos : []
  const plantillasLista = Array.isArray(plantillas.datos) ? plantillas.datos : []

  function refrescarTodo() {
    recargar()
    plantillas.recargar()
  }

  async function borrar(g: GrupoPermisos) {
    if (!window.confirm(`¿Borrar el grupo «${g.nombre}»?`)) return
    try {
      await api.delete(`/gestion/grupos/${g.id}/`)
      avisar(`Se borró el grupo «${g.nombre}».`)
      refrescarTodo()
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Grupos de permisos</h1>
        <div className="acciones">
          <button
            className="btn secundario"
            type="button"
            onClick={() => setViendoPlantillas(true)}
          >
            Guía de grupos recomendados
          </button>
          <button className="btn" onClick={() => setEditando('nuevo')}>
            Nuevo grupo
          </button>
        </div>
      </div>
      <p className="ayuda">
        Cada grupo representa un puesto de la Facultad. Lo que marques aquí lo puede hacer todo el
        grupo; pulsa <strong>Personas</strong> para agregar o quitar integrantes de golpe, o usa la{' '}
        <strong>Guía de grupos recomendados</strong> para aplicar los perfiles óptimos.
      </p>
      {error && <p className="error">{error}</p>}
      <ul className="filas">
        {datos?.map((g) => (
          <li key={g.id} className="fila">
            <div className="fila-datos">
              <strong>{g.nombre}</strong>
              <div className="ayuda">
                {g.personas} {g.personas === 1 ? 'persona' : 'personas'}
                {modulosLista.length > 0 && ` · ${resumenCortoGrupo(g, modulosLista)}`}
              </div>
            </div>
            <span className="acciones">
              <button
                className="btn pequeno secundario"
                aria-label={`Personas de ${g.nombre}`}
                onClick={() => setMiembrosDe(g)}
              >
                Personas
              </button>
              <button
                className="btn pequeno secundario"
                aria-label={`Editar ${g.nombre}`}
                onClick={() => setEditando(g)}
              >
                Editar
              </button>
              <button
                className="btn pequeno secundario"
                aria-label={`Borrar ${g.nombre}`}
                onClick={() => void borrar(g)}
              >
                Borrar
              </button>
            </span>
          </li>
        ))}
      </ul>
      {datos?.length === 0 && <p className="vacio">Todavía no hay grupos.</p>}
      {editando && (
        <FormGrupo
          grupo={editando === 'nuevo' ? null : editando}
          plantillas={plantillasLista}
          onGuardado={(nombre) => {
            setEditando(null)
            avisar(`Se guardó el grupo «${nombre}».`)
            refrescarTodo()
          }}
          onCancelar={() => setEditando(null)}
        />
      )}
      {miembrosDe && (
        <PanelMiembrosGrupo
          grupo={miembrosDe}
          onGuardado={(nombre, cuantos) => {
            setMiembrosDe(null)
            avisar(
              cuantos === 1
                ? `«${nombre}»: 1 persona asignada.`
                : `«${nombre}»: ${cuantos} personas asignadas.`,
            )
            refrescarTodo()
          }}
          onCancelar={() => setMiembrosDe(null)}
        />
      )}
      {viendoPlantillas && (
        <PanelPlantillas
          plantillas={plantillasLista}
          onAplicado={(mensaje) => {
            avisar(mensaje)
            refrescarTodo()
          }}
          onCerrar={() => setViendoPlantillas(false)}
        />
      )}
    </>
  )
}

interface FormGrupoProps {
  grupo: GrupoPermisos | null
  plantillas: PlantillaGrupo[]
  onGuardado: (nombre: string) => void
  onCancelar: () => void
}

function FormGrupo({ grupo, plantillas, onGuardado, onCancelar }: FormGrupoProps) {
  const [nombre, setNombre] = useState(grupo?.nombre ?? '')
  const [permisos, setPermisos] = useState<Permisos>(grupo ?? NINGUNO)
  const [errores, setErrores] = useState<ErroresDeFormulario>({ general: '', campos: {} })
  const [guardando, setGuardando] = useState(false)

  function aplicarPlantilla(clave: string) {
    const elegida = plantillas.find((p) => p.clave === clave)
    if (!elegida) return
    if (!nombre.trim()) setNombre(elegida.nombre)
    setPermisos({
      ...NINGUNO,
      ...elegida.permisos,
      documentos: [],
      quitados: [],
      documentos_quitados: [],
    })
  }

  async function guardar() {
    setGuardando(true)
    const datos = { ...permisos, nombre: nombre.trim() }
    try {
      if (grupo) await api.patch(`/gestion/grupos/${grupo.id}/`, datos)
      else await api.post('/gestion/grupos/', datos)
      onGuardado(datos.nombre)
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={grupo ? `Editar ${grupo.nombre}` : 'Nuevo grupo'}
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general}
    >
      {!grupo && plantillas.length > 0 && (
        <Campo
          etiqueta="Empezar desde un puesto recomendado (opcional)"
          ayuda="Rellena los permisos sugeridos para ese puesto; puedes ajustar todo antes de guardar."
        >
          <select value="" onChange={(e) => aplicarPlantilla(e.target.value)}>
            <option value="">Elegir plantilla…</option>
            {plantillas.map((p) => (
              <option key={p.clave} value={p.clave}>
                {p.nombre}
              </option>
            ))}
          </select>
        </Campo>
      )}
      <Campo etiqueta="Nombre" error={errores.campos.nombre}>
        <input
          value={nombre}
          maxLength={60}
          placeholder="Ej. Secretarias"
          onChange={(e) => setNombre(e.target.value)}
          required
        />
      </Campo>
      <PermisosPorModulo valor={permisos} onCambio={setPermisos} />
    </MarcoDeFormulario>
  )
}

function PanelMiembrosGrupo({
  grupo,
  onGuardado,
  onCancelar,
}: {
  grupo: GrupoPermisos
  onGuardado: (nombre: string, cuantos: number) => void
  onCancelar: () => void
}) {
  const usuarios = useDatos<UsuarioGestion[]>(
    '/gestion/usuarios/',
    'No se pudieron cargar los usuarios.',
  )
  const [busqueda, setBusqueda] = useState('')
  const [elegidos, setElegidos] = useState<Set<number>>(() => new Set(grupo.miembros ?? []))
  const [guardando, setGuardando] = useState(false)
  const [error, setError] = useState('')

  const personal = (usuarios.datos ?? []).filter((u) => !u.es_admin)
  const visibles = personal.filter(
    (u) => !busqueda.trim() || contiene(`${u.username} ${nombreDe(u)} ${u.email}`, busqueda),
  )

  function alternar(id: number, si: boolean) {
    setElegidos((prev) => {
      const siguiente = new Set(prev)
      if (si) siguiente.add(id)
      else siguiente.delete(id)
      return siguiente
    })
  }

  async function guardar() {
    setGuardando(true)
    setError('')
    try {
      const ids = [...elegidos]
      await api.post(`/gestion/grupos/${grupo.id}/miembros/`, { usuarios: ids })
      onGuardado(grupo.nombre, ids.length)
    } catch (e) {
      setError(primerMensaje(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={`Personas de ${grupo.nombre}`}
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={error || usuarios.error}
    >
      <p className="ayuda">
        Marca quién pertenece a <strong>{grupo.nombre}</strong>. Los administradores ya tienen todo
        y no necesitan grupo.
      </p>
      <Campo etiqueta="Buscar persona">
        <input
          type="search"
          placeholder="Nombre, usuario o correo"
          value={busqueda}
          onChange={(e) => setBusqueda(e.target.value)}
        />
      </Campo>
      {visibles.map((u) => (
        <Casilla
          key={u.id}
          etiqueta={nombreDe(u) ? `${nombreDe(u)} (${u.username})` : u.username}
          marcada={elegidos.has(u.id)}
          ayuda={!u.is_active ? 'Cuenta inactiva' : undefined}
          onCambio={(si) => alternar(u.id, si)}
        />
      ))}
      {usuarios.datos && visibles.length === 0 && (
        <p className="ayuda">Ninguna persona del personal coincide.</p>
      )}
    </MarcoDeFormulario>
  )
}

function PanelPlantillas({
  plantillas,
  onAplicado,
  onCerrar,
}: {
  plantillas: PlantillaGrupo[]
  onAplicado: (mensaje: string) => void
  onCerrar: () => void
}) {
  const [ocupado, setOcupado] = useState('')
  const [error, setError] = useState('')

  const faltan = plantillas.filter((p) => p.grupo_id === null).length
  const distintos = plantillas.filter((p) => p.grupo_id !== null && !p.coincide).length

  async function aplicar(cuerpo: Record<string, unknown>, id: string) {
    setOcupado(id)
    setError('')
    try {
      const r = await api.post<{ creados: string[]; actualizados: string[] }>(
        '/gestion/grupos/aplicar-plantilla/',
        cuerpo,
      )
      const partes = [
        r.creados.length > 0 ? `creados: ${r.creados.join(', ')}` : '',
        r.actualizados.length > 0 ? `actualizados: ${r.actualizados.join(', ')}` : '',
      ].filter(Boolean)
      onAplicado(partes.length > 0 ? `Grupos ${partes.join(' · ')}.` : 'Sin cambios pendientes.')
    } catch (e) {
      setError(primerMensaje(e))
    } finally {
      setOcupado('')
    }
  }

  function ajustarTodos() {
    if (
      !window.confirm(
        '¿Ajustar los grupos existentes para que coincidan con el perfil recomendado? Se conservarán sus integrantes.',
      )
    ) {
      return
    }
    void aplicar({ todas: true, actualizar_existentes: true }, 'todas-ajustar')
  }

  return (
    <Panel titulo="Guía de grupos recomendados FIME" onCerrar={onCerrar}>
      <p className="ayuda">
        Organización recomendada por puesto con <strong>segregación de funciones</strong>: quien
        cobra no concilia el banco ni fija precios; quien compra o registra gastos no se los
        autoriza; cada área académica ve únicamente lo suyo.
      </p>
      {(faltan > 0 || distintos > 0) && (
        <div className="acciones">
          {faltan > 0 && (
            <button
              type="button"
              className="btn pequeno"
              disabled={ocupado !== ''}
              onClick={() =>
                void aplicar({ todas: true, actualizar_existentes: false }, 'todas-faltantes')
              }
            >
              Crear los faltantes ({faltan})
            </button>
          )}
          {distintos > 0 && (
            <button
              type="button"
              className="btn pequeno secundario"
              disabled={ocupado !== ''}
              onClick={ajustarTodos}
            >
              Ajustar existentes a recomendados ({distintos})
            </button>
          )}
        </div>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="plantillas-lista">
        {plantillas.map((p) => (
          <article key={p.clave} className="plantilla-tarjeta">
            <div className="plantilla-cabecera">
              <strong>{p.nombre}</strong>
              <span className={p.coincide ? 'etiqueta beca' : 'etiqueta'}>
                {p.grupo_id === null ? 'No creado' : p.coincide ? 'Listo' : 'Personalizado'}
              </span>
            </div>
            <p className="ayuda">
              <strong>Quién:</strong> {p.quien}
            </p>
            <p className="ayuda">
              <strong>Hace:</strong> {p.resumen}
            </p>
            <p className="ayuda">
              <strong>No hace:</strong> {p.segregacion}
            </p>
            {!p.coincide && (
              <div className="acciones">
                <button
                  type="button"
                  className="btn pequeno secundario"
                  disabled={ocupado !== ''}
                  onClick={() => void aplicar({ clave: p.clave }, p.clave)}
                >
                  {ocupado === p.clave
                    ? 'Aplicando…'
                    : p.grupo_id === null
                      ? 'Crear grupo'
                      : 'Aplicar recomendado'}
                </button>
              </div>
            )}
          </article>
        ))}
        {plantillas.length === 0 && (
          <p className="ayuda">No hay plantillas disponibles en este momento.</p>
        )}
      </div>
    </Panel>
  )
}

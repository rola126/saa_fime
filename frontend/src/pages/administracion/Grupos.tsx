import { useState } from 'react'
import { api } from '../../api/client'
import { erroresDeFormulario, primerMensaje } from '../../api/errores'
import type { ErroresDeFormulario } from '../../api/errores'
import type { GrupoPermisos, Permisos } from '../../api/types'
import { useDatos } from '../../api/useDatos'
import { useAvisar } from '../../components/administracion/contextoAvisos'
import { Campo, MarcoDeFormulario } from '../../components/administracion/Formulario'
import PermisosPorModulo from '../../components/administracion/PermisosPorModulo'
import { NINGUNO } from '../../modulos'

/** Permisos que comparten varias personas. */
export default function Grupos() {
  const avisar = useAvisar()
  const { datos, error, recargar } = useDatos<GrupoPermisos[]>(
    '/gestion/grupos/',
    'No se pudieron cargar los grupos.',
  )
  const [editando, setEditando] = useState<GrupoPermisos | 'nuevo' | null>(null)

  async function borrar(g: GrupoPermisos) {
    if (!window.confirm(`¿Borrar el grupo «${g.nombre}»?`)) return
    try {
      await api.delete(`/gestion/grupos/${g.id}/`)
      avisar(`Se borró el grupo «${g.nombre}».`)
      recargar()
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Grupos de permisos</h1>
        <button className="btn" onClick={() => setEditando('nuevo')}>
          Nuevo grupo
        </button>
      </div>
      <p className="ayuda">
        Lo que marques aquí lo puede hacer todo el grupo. En Usuarios se elige quién está en cada
        uno, y ahí mismo se le puede dar o quitar algo a una sola persona.
      </p>
      {error && <p className="error">{error}</p>}
      <ul className="filas">
        {datos?.map((g) => (
          <li key={g.id} className="fila">
            <div className="fila-datos">
              <strong>{g.nombre}</strong>
              <div className="ayuda">
                {g.personas} {g.personas === 1 ? 'persona' : 'personas'}
              </div>
            </div>
            <span className="acciones">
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
          onGuardado={(nombre) => {
            setEditando(null)
            avisar(`Se guardó el grupo «${nombre}».`)
            recargar()
          }}
          onCancelar={() => setEditando(null)}
        />
      )}
    </>
  )
}

interface FormGrupoProps {
  grupo: GrupoPermisos | null
  onGuardado: (nombre: string) => void
  onCancelar: () => void
}

function FormGrupo({ grupo, onGuardado, onCancelar }: FormGrupoProps) {
  const [nombre, setNombre] = useState(grupo?.nombre ?? '')
  const [permisos, setPermisos] = useState<Permisos>(grupo ?? NINGUNO)
  const [errores, setErrores] = useState<ErroresDeFormulario>({ general: '', campos: {} })
  const [guardando, setGuardando] = useState(false)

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

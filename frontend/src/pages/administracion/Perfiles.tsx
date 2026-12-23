import { useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../../api/client'
import { erroresDeFormulario, primerMensaje } from '../../api/errores'
import type { PerfilDeAcceso, TipoGestion } from '../../api/types'
import { useDatos } from '../../api/useDatos'
import { useAvisar } from '../../components/administracion/contextoAvisos'
import { Casilla } from '../../components/administracion/Formulario'

const PERMISOS = [
  ['puede_cancelar', 'Cancelar documentos'],
  ['ve_todo', 'Ver los documentos de todos (si no, solo los que emite)'],
  ['ve_reportes', 'Ver reportes y descargar Excel'],
] as const

const NUEVO: PerfilDeAcceso = {
  id: 0,
  nombre: '',
  todos_los_documentos: false,
  documentos: [],
  puede_cancelar: false,
  ve_todo: false,
  ve_reportes: false,
  predeterminado: false,
  usuarios: 0,
}

interface Props {
  perfil: PerfilDeAcceso
  tipos: TipoGestion[]
  onCambio: () => void
}

/** Un perfil con sus casillas; con `id` 0 es el renglón para crear otro. */
function FormPerfil({ perfil, tipos, onCambio }: Props) {
  const avisar = useAvisar()
  const [datos, setDatos] = useState(perfil)
  const [error, setError] = useState('')
  const nuevo = perfil.id === 0
  const poner = (cambio: Partial<PerfilDeAcceso>) => setDatos((d) => ({ ...d, ...cambio }))

  async function guardar(e: FormEvent) {
    e.preventDefault()
    setError('')
    const cuerpo = {
      nombre: datos.nombre.trim(),
      todos_los_documentos: datos.todos_los_documentos,
      documentos: datos.documentos,
      puede_cancelar: datos.puede_cancelar,
      ve_todo: datos.ve_todo,
      ve_reportes: datos.ve_reportes,
    }
    try {
      if (nuevo) {
        await api.post('/gestion/perfiles/', cuerpo)
        setDatos(NUEVO)
        avisar('Perfil creado.')
      } else {
        await api.patch(`/gestion/perfiles/${perfil.id}/`, cuerpo)
        avisar(`Se guardó el perfil «${cuerpo.nombre}».`)
      }
      onCambio()
    } catch (err) {
      const { general, campos } = erroresDeFormulario(err)
      setError(campos.nombre ?? general)
    }
  }

  async function borrar() {
    if (!window.confirm(`¿Borrar el perfil «${perfil.nombre}»?`)) return
    try {
      await api.delete(`/gestion/perfiles/${perfil.id}/`)
      avisar('Perfil borrado.')
      onCambio()
    } catch (err) {
      avisar(primerMensaje(err), 'error')
    }
  }

  return (
    <form
      className="formulario perfil"
      aria-label={nuevo ? 'Nuevo perfil' : perfil.nombre}
      onSubmit={guardar}
    >
      <label>
        Nombre del perfil
        <input
          value={datos.nombre}
          required
          maxLength={60}
          onChange={(e) => poner({ nombre: e.target.value })}
        />
      </label>
      {!nuevo && (
        <span className="ayuda">
          {perfil.predeterminado
            ? 'Lo usa quien no tiene otro asignado.'
            : `${perfil.usuarios} usuario(s) asignado(s).`}
        </span>
      )}
      <fieldset>
        <legend>Documentos que emite</legend>
        <Casilla
          etiqueta="Todos (incluye los que se creen después)"
          marcada={datos.todos_los_documentos}
          onCambio={(si) => poner({ todos_los_documentos: si })}
        />
        {!datos.todos_los_documentos &&
          tipos.map((t) => (
            <Casilla
              key={t.id}
              etiqueta={t.nombre}
              marcada={datos.documentos.includes(t.id)}
              onCambio={(si) =>
                poner({
                  documentos: si
                    ? [...datos.documentos, t.id]
                    : datos.documentos.filter((id) => id !== t.id),
                })
              }
            />
          ))}
      </fieldset>
      <fieldset>
        <legend>Permisos</legend>
        {PERMISOS.map(([clave, texto]) => (
          <Casilla
            key={clave}
            etiqueta={texto}
            marcada={datos[clave]}
            onCambio={(si) => poner({ [clave]: si })}
          />
        ))}
      </fieldset>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <span className="acciones">
        <button className="btn pequeno">{nuevo ? 'Crear perfil' : 'Guardar'}</button>
        {!nuevo && !perfil.predeterminado && (
          <button type="button" className="btn pequeno secundario" onClick={borrar}>
            Borrar
          </button>
        )}
      </span>
    </form>
  )
}

export default function Perfiles() {
  const perfiles = useDatos<PerfilDeAcceso[]>(
    '/gestion/perfiles/',
    'No se pudieron cargar los perfiles.',
  )
  const tipos = useDatos<TipoGestion[]>('/gestion/tipos/', 'No se pudieron cargar los documentos.')
  const error = perfiles.error || tipos.error
  return (
    <>
      <div className="encabezado-seccion">
        <h2>Perfiles</h2>
      </div>
      <p className="ayuda">
        Cada perfil dice qué documentos emite y qué más puede hacer. Se asigna en Usuarios. El
        administrador puede todo y no necesita perfil.
      </p>
      {error && <p className="error">{error}</p>}
      {perfiles.datos && tipos.datos && (
        <div className="tarjetas">
          {perfiles.datos.map((p) => (
            // La clave incluye lo guardado: al recargar, el formulario toma lo del servidor.
            <FormPerfil
              key={JSON.stringify(p)}
              perfil={p}
              tipos={tipos.datos!}
              onCambio={perfiles.recargar}
            />
          ))}
          <FormPerfil perfil={NUEVO} tipos={tipos.datos} onCambio={perfiles.recargar} />
        </div>
      )}
    </>
  )
}

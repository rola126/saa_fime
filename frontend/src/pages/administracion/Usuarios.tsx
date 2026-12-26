import { useMemo, useState } from 'react'
import { api } from '../../api/client'
import { erroresDeFormulario, primerMensaje } from '../../api/errores'
import type { ErroresDeFormulario } from '../../api/errores'
import type { Permisos, TipoGestion, UsuarioGestion } from '../../api/types'
import { useDatos } from '../../api/useDatos'
import { useAuth } from '../../auth/AuthContext'
import { useAvisar } from '../../components/administracion/contextoAvisos'
import { Campo, Casilla, MarcoDeFormulario } from '../../components/administracion/Formulario'
import Interruptor from '../../components/administracion/Interruptor'
import { contiene, iniciales } from '../../utils/texto'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }

/** El personal nace con todo lo de documentos; aquí se le quita o se le da lo que le toque. */
const TODOS: Permisos = {
  todos_los_documentos: true,
  documentos: [],
  puede_cancelar: true,
  ve_todo: true,
  ve_reportes: true,
  empleados: false,
  mantenimiento: false,
}

const PERMISOS = [
  ['puede_cancelar', 'Cancelar documentos'],
  ['ve_todo', 'Ver los documentos de todos (si no, solo los que emite)'],
  ['ve_reportes', 'Ver reportes y descargar Excel'],
  ['empleados', 'Emitir y ver documentos de empleados'],
  ['mantenimiento', 'Atender mantenimiento (ver y mover todas las fallas)'],
] as const

type Filtro = 'todos' | 'admin' | 'secretaria' | 'inactivos'

const FILTROS: { clave: Filtro; texto: string; cuenta: (u: UsuarioGestion) => boolean }[] = [
  { clave: 'todos', texto: 'Todos', cuenta: () => true },
  { clave: 'admin', texto: 'Administradores', cuenta: (u) => u.es_admin },
  { clave: 'secretaria', texto: 'Personal', cuenta: (u) => !u.es_admin },
  { clave: 'inactivos', texto: 'Inactivos', cuenta: (u) => !u.is_active },
]

const nombreDe = (u: UsuarioGestion) => `${u.first_name} ${u.last_name}`.trim()

export default function Usuarios() {
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const { datos, error, recargar, modificar } = useDatos<UsuarioGestion[]>(
    '/gestion/usuarios/',
    'No se pudo cargar la lista de usuarios.',
    30_000,
  )
  const [editando, setEditando] = useState<UsuarioGestion | 'nuevo' | null>(null)
  const [busqueda, setBusqueda] = useState('')
  const [filtro, setFiltro] = useState<Filtro>('todos')

  const visibles = useMemo(() => {
    const cuenta = FILTROS.find((f) => f.clave === filtro)?.cuenta ?? (() => true)
    return (datos ?? []).filter(
      (u) =>
        cuenta(u) &&
        (!busqueda.trim() || contiene(`${u.username} ${nombreDe(u)} ${u.email}`, busqueda)),
    )
  }, [datos, busqueda, filtro])

  async function cambiarActivo(u: UsuarioGestion, activo: boolean) {
    const poner = (nuevo: UsuarioGestion) =>
      modificar((lista) => lista.map((x) => (x.id === u.id ? nuevo : x)))
    poner({ ...u, is_active: activo }) // se ve al instante; si el servidor lo rechaza, vuelve
    try {
      poner(await api.patch<UsuarioGestion>(`/gestion/usuarios/${u.id}/`, { is_active: activo }))
      avisar(activo ? `«${u.username}» ya puede entrar.` : `«${u.username}» ya no puede entrar.`)
    } catch (e) {
      poner(u)
      avisar(primerMensaje(e), 'error')
    }
  }

  function guardado(texto: string) {
    setEditando(null)
    avisar(texto)
    recargar()
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Usuarios</h1>
        <button className="btn" onClick={() => setEditando('nuevo')}>
          Nuevo usuario
        </button>
      </div>
      <p className="ayuda">
        El <strong>personal</strong> nace pudiendo emitir todos los documentos de alumnos: en Editar
        se le quita o se le da lo que le toque. Los <strong>administradores</strong> ven todo,
        cancelan y administran. Un usuario no se borra (sus documentos quedan a su nombre): se apaga
        su interruptor.
      </p>
      {error && <p className="error">{error}</p>}
      {datos && (
        <>
          <div className="herramientas">
            <input
              type="search"
              placeholder="Buscar por nombre, usuario o correo"
              aria-label="Buscar usuarios"
              value={busqueda}
              onChange={(e) => setBusqueda(e.target.value)}
            />
            <div className="chips" role="group" aria-label="Filtrar por rol o estado">
              {FILTROS.map((f) => (
                <button
                  key={f.clave}
                  className={filtro === f.clave ? 'chip activo' : 'chip'}
                  aria-pressed={filtro === f.clave}
                  onClick={() => setFiltro(f.clave)}
                >
                  {f.texto} <span className="chip-cuenta">{datos.filter(f.cuenta).length}</span>
                </button>
              ))}
            </div>
          </div>
          <ul className="filas">
            {visibles.map((u) => {
              const yo = u.username === perfil?.username
              return (
                <li key={u.id} className={u.is_active ? 'fila' : 'fila apagada'}>
                  <span className="avatar" aria-hidden="true">
                    {iniciales(nombreDe(u), u.username)}
                  </span>
                  <div className="fila-datos">
                    <strong>{nombreDe(u) || u.username}</strong>
                    {yo && <span className="etiqueta">tú</span>}
                    {(nombreDe(u) || u.email) && (
                      <div className="ayuda">
                        {[nombreDe(u) ? u.username : '', u.email].filter(Boolean).join(' · ')}
                      </div>
                    )}
                    <div className="ayuda">
                      {u.documentos} {u.documentos === 1 ? 'documento' : 'documentos'} · último
                      acceso{' '}
                      {u.last_login ? new Date(u.last_login).toLocaleString('es-MX') : 'nunca'}
                    </div>
                  </div>
                  <span className={u.es_admin ? 'etiqueta beca' : 'etiqueta'}>
                    {u.es_admin ? 'Administrador' : 'Personal'}
                  </span>
                  <span className="fila-interruptor">
                    <Interruptor
                      activo={u.is_active}
                      etiqueta={`Cuenta activa de ${u.username}`}
                      deshabilitado={yo}
                      titulo={yo ? 'No puedes desactivar tu propia cuenta' : undefined}
                      onCambio={(activo) => void cambiarActivo(u, activo)}
                    />
                    <span className="ayuda">{u.is_active ? 'Activo' : 'Inactivo'}</span>
                  </span>
                  <button
                    className="btn pequeno secundario"
                    aria-label={`Editar ${u.username}`}
                    onClick={() => setEditando(u)}
                  >
                    Editar
                  </button>
                </li>
              )
            })}
          </ul>
          {visibles.length === 0 && <p>Ningún usuario coincide con la búsqueda.</p>}
        </>
      )}
      {editando && (
        <FormUsuario
          key={editando === 'nuevo' ? 'nuevo' : editando.id}
          usuario={editando === 'nuevo' ? null : editando}
          esYo={editando !== 'nuevo' && editando.username === perfil?.username}
          onGuardado={guardado}
          onCancelar={() => setEditando(null)}
        />
      )}
    </>
  )
}

interface FormUsuarioProps {
  usuario: UsuarioGestion | null
  esYo: boolean
  onGuardado: (aviso: string) => void
  onCancelar: () => void
}

function FormUsuario({ usuario, esYo, onGuardado, onCancelar }: FormUsuarioProps) {
  const [username, setUsername] = useState(usuario?.username ?? '')
  const [nombre, setNombre] = useState(usuario?.first_name ?? '')
  const [apellido, setApellido] = useState(usuario?.last_name ?? '')
  const [correo, setCorreo] = useState(usuario?.email ?? '')
  const [esAdmin, setEsAdmin] = useState(usuario?.es_admin ?? false)
  const [activo, setActivo] = useState(usuario?.is_active ?? true)
  const [password, setPassword] = useState('')
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)
  const tipos = useDatos<TipoGestion[]>('/gestion/tipos/', 'No se pudieron cargar los documentos.')
  // `null` = sin tocar: al editar no se mandan y al crear nace con todos.
  const [cambiados, setCambiados] = useState<Permisos | null>(null)
  const permisos = cambiados ?? usuario?.permisos ?? TODOS
  const poner = (cambio: Partial<Permisos>) => setCambiados({ ...permisos, ...cambio })

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    const datos = {
      first_name: nombre.trim(),
      last_name: apellido.trim(),
      email: correo.trim(),
      es_admin: esAdmin,
      ...(!esAdmin && cambiados ? { permisos: cambiados } : {}),
      ...(password ? { password } : {}),
    }
    try {
      if (usuario) {
        await api.patch(`/gestion/usuarios/${usuario.id}/`, { ...datos, is_active: activo })
        onGuardado(`Se guardaron los cambios de «${usuario.username}».`)
      } else {
        const nombreUsuario = username.trim()
        await api.post('/gestion/usuarios/', { ...datos, username: nombreUsuario })
        onGuardado(`Se creó el usuario «${nombreUsuario}».`)
      }
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  async function quitarCodigo(u: UsuarioGestion) {
    setGuardando(true)
    try {
      await api.post(`/gestion/usuarios/${u.id}/quitar-codigo/`, {})
      onGuardado(`Se quitó la app de códigos de «${u.username}».`)
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  const campo = errores.campos
  return (
    <MarcoDeFormulario
      titulo={usuario ? `Editar a ${usuario.username}` : 'Nuevo usuario'}
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general}
    >
      <Campo
        etiqueta="Usuario"
        error={campo.username}
        ayuda={usuario ? 'El nombre de usuario no se puede cambiar.' : undefined}
      >
        <input
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          disabled={usuario !== null}
          autoComplete="off"
          required
        />
      </Campo>
      <Campo etiqueta="Nombre" error={campo.first_name}>
        <input value={nombre} onChange={(e) => setNombre(e.target.value)} />
      </Campo>
      <Campo etiqueta="Apellidos" error={campo.last_name}>
        <input value={apellido} onChange={(e) => setApellido(e.target.value)} />
      </Campo>
      <Campo etiqueta="Correo" error={campo.email}>
        <input type="email" value={correo} onChange={(e) => setCorreo(e.target.value)} />
      </Campo>
      <Campo
        etiqueta="Rol"
        error={campo.es_admin}
        ayuda={esYo ? 'No puedes quitarte tu propio rol de administrador.' : undefined}
      >
        <select
          value={esAdmin ? 'admin' : 'secretaria'}
          onChange={(e) => setEsAdmin(e.target.value === 'admin')}
          disabled={esYo}
        >
          <option value="secretaria">Personal: con los permisos de abajo</option>
          <option value="admin">Administrador: ve todo, cancela y administra</option>
        </select>
      </Campo>
      {!esAdmin && (
        <fieldset>
          <legend>Permisos</legend>
          <Casilla
            etiqueta="Emitir todos los documentos (también los nuevos)"
            marcada={permisos.todos_los_documentos}
            // Al desmarcar quedan marcados uno por uno, para quitar solo los que sobren.
            onCambio={(si) =>
              poner({
                todos_los_documentos: si,
                documentos: si ? [] : (tipos.datos ?? []).map((t) => t.id),
              })
            }
          />
          {!permisos.todos_los_documentos &&
            tipos.datos?.map((t) => (
              <Casilla
                key={t.id}
                etiqueta={`Emitir ${t.nombre}`}
                marcada={permisos.documentos.includes(t.id)}
                onCambio={(si) =>
                  poner({
                    documentos: si
                      ? [...permisos.documentos, t.id]
                      : permisos.documentos.filter((id) => id !== t.id),
                  })
                }
              />
            ))}
          {PERMISOS.map(([clave, texto]) => (
            <Casilla
              key={clave}
              etiqueta={texto}
              marcada={permisos[clave]}
              onCambio={(si) => poner({ [clave]: si })}
            />
          ))}
          {tipos.error && <p className="error">{tipos.error}</p>}
        </fieldset>
      )}
      {usuario && (
        <Casilla
          etiqueta="Cuenta activa"
          marcada={activo}
          onCambio={setActivo}
          deshabilitada={esYo}
          error={campo.is_active}
          ayuda={
            esYo
              ? 'No puedes desactivar tu propia cuenta.'
              : 'Si la desmarcas, ya no podrá entrar; sus documentos se conservan.'
          }
        />
      )}
      <Campo
        etiqueta={usuario ? 'Contraseña nueva (opcional)' : 'Contraseña'}
        error={campo.password}
        ayuda={
          (usuario ? 'Déjala vacía para no cambiarla. ' : '') +
          'Mínimo 10 caracteres; no solo números, ni muy común, ni parecida al usuario.'
        }
      >
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="new-password"
          required={usuario === null}
        />
      </Campo>
      {usuario?.usa_codigo && (
        <div className="campo">
          <button
            className="btn secundario"
            type="button"
            disabled={guardando}
            onClick={() => void quitarCodigo(usuario)}
          >
            Quitar su app de códigos
          </button>
          <span className="ayuda">
            Solo si cambió o perdió su celular: configura otra app la próxima vez que entre.
          </span>
        </div>
      )}
    </MarcoDeFormulario>
  )
}

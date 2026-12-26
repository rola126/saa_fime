import { api } from '../../api/client'
import { primerMensaje } from '../../api/errores'
import type { ModuloGestion } from '../../api/types'
import { useDatos } from '../../api/useDatos'
import { useAuth } from '../../auth/AuthContext'
import { useAvisar } from '../../components/administracion/contextoAvisos'
import Interruptor from '../../components/administracion/Interruptor'

/** Catálogo de módulos: se encienden y se apagan para todos. */
export default function Modulos() {
  const { recargar } = useAuth()
  const avisar = useAvisar()
  const { datos, error, modificar } = useDatos<ModuloGestion[]>(
    '/gestion/modulos/',
    'No se pudieron cargar los módulos.',
  )

  async function cambiar(m: ModuloGestion, activo: boolean) {
    const poner = (nuevo: ModuloGestion) =>
      modificar((lista) => lista.map((x) => (x.clave === m.clave ? nuevo : x)))
    poner({ ...m, activo }) // se ve al instante; si el servidor lo rechaza, vuelve
    try {
      poner(await api.patch<ModuloGestion>(`/gestion/modulos/${m.clave}/`, { activo }))
      avisar(activo ? `Se encendió ${m.nombre}.` : `Se apagó ${m.nombre}. Sus datos se conservan.`)
      await recargar() // el menú cambia sin salir
    } catch (e) {
      poner(m)
      avisar(primerMensaje(e), 'error')
    }
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Módulos</h1>
      </div>
      <p className="ayuda">
        Un módulo apagado desaparece para todos, pero no pierde nada: al encenderlo vuelve como
        estaba. Quién entra a cada uno se decide en Grupos de permisos y en Usuarios. Personas y
        Configuración son la base del sistema y no se apagan.
      </p>
      {error && <p className="error">{error}</p>}
      <ul className="filas">
        {datos?.map((m) => (
          <li key={m.clave} className={m.activo ? 'fila' : 'fila apagada'}>
            <div className="fila-datos">
              <strong>{m.nombre}</strong>
              <div className="ayuda">{m.descripcion}</div>
            </div>
            <span className="fila-interruptor">
              <Interruptor
                activo={m.activo}
                etiqueta={`Módulo ${m.nombre}`}
                onCambio={(activo) => void cambiar(m, activo)}
              />
              <span className="ayuda">{m.activo ? 'Encendido' : 'Apagado'}</span>
            </span>
          </li>
        ))}
      </ul>
    </>
  )
}

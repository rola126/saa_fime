import { Outlet } from 'react-router-dom'
import { useAuth } from '../../auth/AuthContext'

/** Marco de las pantallas de administración: solo para el administrador. */
export default function Administracion() {
  const { perfil } = useAuth()

  if (!perfil?.es_admin) {
    return (
      <>
        <h1>Administración</h1>
        <p className="error">Solo el administrador puede entrar aquí.</p>
      </>
    )
  }

  return <Outlet />
}

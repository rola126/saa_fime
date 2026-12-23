import { NavLink, Outlet } from 'react-router-dom'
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

  return (
    <>
      <h1>Administración</h1>
      <nav className="subnav" aria-label="Secciones de administración">
        <NavLink to="/administracion/reportes">Reportes</NavLink>
        <NavLink to="/administracion/usuarios">Usuarios</NavLink>
        <NavLink to="/administracion/alumnos">Alumnos</NavLink>
        <NavLink to="/administracion/empleados">Empleados</NavLink>
        <NavLink to="/administracion/carreras">Carreras y planes</NavLink>
        <NavLink to="/administracion/tipos">Tipos de documento</NavLink>
        <NavLink to="/administracion/vacaciones">Vacaciones</NavLink>
        <NavLink to="/administracion/puestos">Puestos y firmas</NavLink>
        <a href="/admin/" title="Edición completa de los datos del sistema">
          Panel avanzado ↗
        </a>
      </nav>
      <Outlet />
    </>
  )
}

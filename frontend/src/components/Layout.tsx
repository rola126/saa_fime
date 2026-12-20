import { useState } from 'react'
import { Link, NavLink, Navigate, Outlet } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'

/** Estructura común de las pantallas privadas; redirige al login sin sesión. */
export default function Layout() {
  const { perfil, cargando, salir } = useAuth()
  const [abierto, setAbierto] = useState(false)

  if (cargando) return <p className="centrado">Cargando…</p>
  if (!perfil) return <Navigate to="/login" replace />

  return (
    <>
      <header className="barra">
        <Link to="/" className="marca">
          Constancias FIME
        </Link>
        <button
          className="menu-toggle"
          aria-expanded={abierto}
          aria-controls="menu"
          onClick={() => setAbierto(!abierto)}
        >
          ☰ Menú
        </button>
        <nav
          id="menu"
          className={abierto ? 'menu abierto' : 'menu'}
          onClick={() => setAbierto(false)}
        >
          <NavLink to="/" end>
            Documentos
          </NavLink>
          <NavLink to="/emitir">Nuevo documento</NavLink>
          {perfil.es_admin && <NavLink to="/administracion">Administración</NavLink>}
          <span className="usuario">{perfil.username}</span>
          {perfil.sin_login ? (
            <span className="etiqueta cancelado" title="Solo desarrollo: el login está desactivado">
              Modo sin login
            </span>
          ) : (
            <button className="btn secundario" onClick={salir}>
              Salir
            </button>
          )}
        </nav>
      </header>
      <main className="contenido">
        <Outlet />
      </main>
    </>
  )
}

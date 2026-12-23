import { useState } from 'react'
import { Link, NavLink, Navigate, Outlet, useLocation } from 'react-router-dom'
import logoSiglas from '../assets/logo-fime-siglas.png'
import { useAuth } from '../auth/AuthContext'
import Login from '../pages/Login'
import Avisos from './administracion/Avisos'

/** Estructura común de las pantallas privadas; redirige al login sin sesión. */
export default function Layout() {
  const { perfil, cargando, caducada, salir } = useAuth()
  const { key } = useLocation()
  const [abierto, setAbierto] = useState(false)
  // Navegación en la que se escribió en un formulario: ahí hay algo que no se debe perder.
  const [escritoEn, setEscritoEn] = useState('')

  if (cargando) return <p className="centrado">Cargando…</p>
  if (!perfil) return <Navigate to="/login" replace />

  return (
    <Avisos>
      {caducada && <Login />}
      <div hidden={caducada}>
        <header className="barra">
          <Link to="/" className="marca" aria-label="Constancias FIME">
            <img src={logoSiglas} alt="" width={240} height={96} />
            <span>Constancias</span>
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
            {perfil.permisos?.emite !== false && <NavLink to="/emitir">Nuevo documento</NavLink>}
            {perfil.es_admin && <NavLink to="/administracion">Administración</NavLink>}
            {!perfil.es_admin && perfil.permisos?.ve_reportes && (
              <NavLink to="/reportes">Reportes</NavLink>
            )}
            <span className="usuario">{perfil.username}</span>
            <button className="btn secundario" onClick={salir}>
              Salir
            </button>
          </nav>
        </header>
        {/* Si al reingresar es otra persona, no hereda lo que había en pantalla. */}
        <main
          key={perfil.username}
          className="contenido"
          onChange={(e) => {
            if ((e.target as Element).closest('form')) setEscritoEn(key)
          }}
        >
          {/* Sesión caducada: lo escrito se queda montado (oculto); lo demás se recarga al entrar. */}
          {(!caducada || escritoEn === key) && <Outlet />}
        </main>
      </div>
    </Avisos>
  )
}

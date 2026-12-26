import { useState } from 'react'
import type { ReactNode } from 'react'
import { NavLink, Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import Login from '../pages/Login'
import Avisos from './administracion/Avisos'
import Encabezado from './Encabezado'

/** Un área del sistema: cada módulo nuevo se agrega aquí. */
function Area({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <div role="group" aria-label={titulo}>
      <span className="menu-titulo" aria-hidden="true">
        {titulo}
      </span>
      {children}
    </div>
  )
}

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
      <div className="marco" hidden={caducada}>
        <a className="saltar" href="#contenido">
          Saltar al contenido
        </a>
        <Encabezado titulo="Sistema FIME">
          <span className="usuario">{perfil.username}</span>
          <button className="btn secundario pequeno" onClick={salir}>
            Salir
          </button>
          <button
            className="btn pequeno menu-toggle"
            aria-expanded={abierto}
            aria-controls="menu"
            onClick={() => setAbierto(!abierto)}
          >
            Menú
          </button>
        </Encabezado>
        <nav
          id="menu"
          className={abierto ? 'menu abierto' : 'menu'}
          aria-label="Principal"
          onClick={() => setAbierto(false)}
        >
          <NavLink to="/" end>
            Inicio
          </NavLink>
          <Area titulo="Trámites">
            <NavLink to="/documentos">Documentos</NavLink>
            {perfil.permisos?.emite !== false && <NavLink to="/emitir">Nuevo documento</NavLink>}
            {(perfil.es_admin || perfil.permisos?.ve_reportes) && (
              <NavLink to="/reportes">Reportes</NavLink>
            )}
          </Area>
          <Area titulo="Instalaciones">
            <NavLink to="/mantenimiento">Mantenimiento</NavLink>
          </Area>
          {perfil.es_admin && (
            <>
              <Area titulo="Personas">
                <NavLink to="/administracion/alumnos">Alumnos</NavLink>
                <NavLink to="/administracion/empleados">Empleados</NavLink>
              </Area>
              <Area titulo="Configuración">
                <NavLink to="/administracion/usuarios">Usuarios</NavLink>
                <NavLink to="/administracion/carreras">Carreras y planes</NavLink>
                <NavLink to="/administracion/tipos">Tipos de documento</NavLink>
                <NavLink to="/administracion/vacaciones">Vacaciones</NavLink>
                <NavLink to="/administracion/puestos">Puestos y firmas</NavLink>
                <NavLink to="/administracion/bitacora">Bitácora</NavLink>
                <a href="/admin/" title="Edición completa de los datos del sistema">
                  Panel avanzado ↗
                </a>
              </Area>
            </>
          )}
        </nav>
        {/* Si al reingresar es otra persona, no hereda lo que había en pantalla. */}
        <main
          id="contenido"
          tabIndex={-1}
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

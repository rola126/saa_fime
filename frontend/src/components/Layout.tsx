import { useState } from 'react'
import { Link, NavLink, Navigate, Outlet, useLocation } from 'react-router-dom'
import { haySesionGuardada } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { areaDe, areasDe } from '../modulos'
import Login from '../pages/Login'
import Avisos from './administracion/Avisos'
import BuscadorGlobal from './BuscadorGlobal'
import Encabezado from './Encabezado'

/** Estructura común de las pantallas privadas; redirige al login sin sesión. */
export default function Layout() {
  const { perfil, cargando, caducada, salir } = useAuth()
  const { key, pathname } = useLocation()
  const [abierto, setAbierto] = useState(false)
  // Navegación en la que se escribió en un formulario: ahí hay algo que no se debe perder.
  const [escritoEn, setEscritoEn] = useState('')

  if (cargando) return <p className="centrado">Cargando…</p>
  if (!perfil) return haySesionGuardada() ? <SinRespuesta /> : <Navigate to="/login" replace />

  const areas = areasDe(perfil)
  const ruta = pathname.toLowerCase() // el navegador abre igual /EMITIR que /emitir
  const suya = areaDe(ruta)
  const actual = areas.find((area) => area.clave === suya?.clave)
  // Lo que no sale en su menú tampoco se abre escribiendo la dirección.
  // La última que empieza igual: «/laboratorios/material» no es «/laboratorios».
  const enlace = suya?.enlaces.findLast((e) => ruta.startsWith(e.a))
  const manual = `/manual${enlace ? `#${enlace.a}` : ''}`
  const sinPermiso = !actual || (enlace && !actual.enlaces.includes(enlace))

  return (
    <Avisos>
      {caducada && <Login />}
      <div
        // Con una sola opción, el menú de la izquierda no aporta nada.
        className={(actual?.enlaces.length ?? 0) > 1 ? 'marco con-menu' : 'marco'}
        hidden={caducada}
      >
        <a className="saltar" href="#contenido">
          Saltar al contenido
        </a>
        <Encabezado titulo="Sistema FIME">
          <nav className="modulos" aria-label="Módulos">
            {areas.map((area) => (
              <Link
                key={area.clave}
                to={area.enlaces[0].a}
                aria-current={area === actual ? 'true' : undefined}
              >
                {area.nombre}
              </Link>
            ))}
          </nav>
          <BuscadorGlobal />
          <span className="usuario">{perfil.username}</span>
          <Link className="a-manual" to={manual}>
            Manual
          </Link>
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
          {areas.map((area) => (
            <div
              key={area.clave}
              role="group"
              aria-label={area.nombre}
              className={area === actual ? 'actual' : undefined}
            >
              {area.enlaces[0].texto !== area.nombre && (
                <span className="menu-titulo" aria-hidden="true">
                  {area.nombre}
                </span>
              )}
              {area.enlaces.map((enlace) => (
                <NavLink key={enlace.a} to={enlace.a} end={enlace.a === '/'}>
                  {enlace.texto}
                </NavLink>
              ))}
              {area.clave === 'configuracion' && (
                <a href="/admin/" title="Edición completa de los datos del sistema">
                  Panel avanzado ↗
                </a>
              )}
            </div>
          ))}
          <Link className="a-manual" to={manual}>
            Manual
          </Link>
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
          {suya && sinPermiso ? (
            <>
              <h1>{suya.nombre}</h1>
              <p className="vacio">
                No tienes permiso para abrir esta pantalla o su módulo está apagado. Pídeselo al
                administrador.
              </p>
            </>
          ) : (
            (!caducada || escritoEn === key) && <Outlet />
          )}
        </main>
      </div>
    </Avisos>
  )
}

/** El servidor falló al abrir la página, pero la sesión sigue guardada. */
function SinRespuesta() {
  const { recargar } = useAuth()
  const [enviando, setEnviando] = useState(false)

  async function reintentar() {
    setEnviando(true)
    await recargar().catch(() => {}) // si vuelve a fallar, el aviso se queda
    setEnviando(false)
  }

  return (
    <>
      <Encabezado titulo="Sistema FIME" />
      <main className="contenido">
        <h1>El sistema no respondió</h1>
        <p className="aviso alerta" role="alert">
          Tu sesión sigue abierta. Espera un momento y vuelve a intentarlo.
        </p>
        <button className="btn" disabled={enviando} onClick={reintentar}>
          {enviando ? 'Reintentando…' : 'Reintentar'}
        </button>
      </main>
    </>
  )
}

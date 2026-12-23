import { useState } from 'react'
import type { FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { ApiError } from '../api/client'
import logoFime from '../assets/logo-fime.png'
import logoUadec from '../assets/logo-uadec.png'
import { useAuth } from '../auth/AuthContext'

export default function Login() {
  const { perfil, caducada, entrar } = useAuth()
  const navegar = useNavigate()
  const [usuario, setUsuario] = useState('')
  const [clave, setClave] = useState('')
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)

  if (perfil && !caducada) return <Navigate to="/" replace />

  async function enviar(e: FormEvent) {
    e.preventDefault()
    setError('')
    setEnviando(true)
    try {
      await entrar(usuario, clave)
      // Al reingresar por sesión caducada (ya había perfil) se queda en la misma pantalla.
      if (!perfil) navegar('/')
    } catch (err) {
      const estado = err instanceof ApiError ? err.status : 0
      setError(
        estado === 429
          ? 'Demasiados intentos. Espera un minuto.'
          : estado === 401
            ? 'Usuario o contraseña incorrectos.'
            : 'No se pudo conectar con el sistema. Revisa tu internet e inténtalo de nuevo.',
      )
    } finally {
      setEnviando(false)
    }
  }

  return (
    <div className="portada">
      <main className="contenido angosto">
        <img
          className="logo-principal"
          src={logoFime}
          alt="FIME Unidad Norte, UAdeC"
          width={480}
          height={291}
        />
        <h1>Constancias digitales</h1>
        {caducada && (
          <p className="aviso alerta" role="status">
            Tu sesión terminó. Vuelve a entrar para continuar{perfil ? ' donde te quedaste' : ''}.
          </p>
        )}
        <form onSubmit={enviar} className="formulario">
          <label>
            Usuario
            <input
              value={usuario}
              onChange={(e) => setUsuario(e.target.value)}
              autoComplete="username"
              required
            />
          </label>
          <label>
            Contraseña
            <input
              type="password"
              value={clave}
              onChange={(e) => setClave(e.target.value)}
              autoComplete="current-password"
              required
            />
          </label>
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          <button className="btn" disabled={enviando}>
            {enviando ? 'Entrando…' : 'Entrar'}
          </button>
        </form>
        <img
          className="logo-uadec"
          src={logoUadec}
          alt="Universidad Autónoma de Coahuila"
          width={440}
          height={183}
        />
      </main>
    </div>
  )
}

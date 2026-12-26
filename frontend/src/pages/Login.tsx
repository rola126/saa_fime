import { useState } from 'react'
import type { FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { ApiError } from '../api/client'
import type { AppDeCodigos } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Circuito } from '../components/Circuito'
import Encabezado from '../components/Encabezado'

function mensajeDe(err: unknown, conCodigo: boolean): string {
  const estado = err instanceof ApiError ? err.status : 0
  if (estado === 400 && conCodigo) return (err as ApiError).campos().codigo ?? 'Revisa el código.'
  if (estado === 429)
    return conCodigo
      ? 'Demasiados intentos. Prueba de nuevo más tarde.'
      : 'Demasiados intentos. Espera un minuto.'
  if (estado === 401) return 'Usuario o contraseña incorrectos.'
  return 'No se pudo conectar con el sistema. Revisa tu internet e inténtalo de nuevo.'
}

/** Entrar en dos pasos: la contraseña y el código que muestra la app del celular. */
export default function Login() {
  const { perfil, caducada, entrar } = useAuth()
  const navegar = useNavigate()
  const [usuario, setUsuario] = useState('')
  const [clave, setClave] = useState('')
  const [codigo, setCodigo] = useState('')
  // Definido = la contraseña ya es correcta. `null` = su app ya está configurada.
  const [app, setApp] = useState<AppDeCodigos | null>()
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)
  const conCodigo = app !== undefined

  if (perfil && !caducada) return <Navigate to="/" replace />

  async function enviar(e: FormEvent) {
    e.preventDefault()
    setError('')
    setEnviando(true)
    try {
      const falta = await entrar(usuario, clave, codigo)
      if (falta) setApp(falta.configurar)
      // Al reingresar por sesión caducada (ya había perfil) se queda en la misma pantalla.
      else if (!perfil) navegar('/')
    } catch (err) {
      setError(mensajeDe(err, conCodigo))
      setCodigo('')
    } finally {
      setEnviando(false)
    }
  }

  function volver() {
    setApp(undefined)
    setClave('')
    setCodigo('')
    setError('')
  }

  return (
    <>
      <Encabezado titulo="Sistema FIME" />
      <main className="contenido portada">
        <div>
          <h1>
            {!conCodigo ? 'Entra al sistema' : app ? 'Protege tu cuenta' : 'Escribe tu código'}
          </h1>
          {caducada && (
            <p className="aviso alerta" role="status">
              Tu sesión terminó. Vuelve a entrar para continuar{perfil ? ' donde te quedaste' : ''}.
            </p>
          )}
          {app && <Configurar app={app} />}
          {app === null && <p>Abre la app de códigos de tu celular y busca «Sistema FIME».</p>}
          <form onSubmit={enviar}>
            {conCodigo ? (
              <label className="campo">
                Código de 6 dígitos
                <input
                  value={codigo}
                  onChange={(e) => setCodigo(e.target.value)}
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  maxLength={10}
                  autoFocus
                  required
                />
              </label>
            ) : (
              <>
                <label className="campo">
                  Usuario
                  <input
                    value={usuario}
                    onChange={(e) => setUsuario(e.target.value)}
                    autoComplete="username"
                    autoCapitalize="none"
                    required
                  />
                </label>
                <label className="campo">
                  Contraseña
                  <input
                    type="password"
                    value={clave}
                    onChange={(e) => setClave(e.target.value)}
                    autoComplete="current-password"
                    required
                  />
                </label>
              </>
            )}
            {error && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
            <button className="btn" disabled={enviando}>
              {enviando ? 'Entrando…' : 'Entrar'}
            </button>
          </form>
          {conCodigo && (
            <button className="btn secundario" onClick={volver}>
              Entrar con otro usuario
            </button>
          )}
          {app === null && (
            <p className="ayuda">
              ¿Cambiaste de celular? Pide a un administrador que quite tu app de códigos.
            </p>
          )}
        </div>
        <Circuito
          pasos={[
            {
              contacto: conCodigo ? 'cerrado' : 'abierto',
              titulo: 'Tu contraseña',
              contenido: <p>La que te dio quien administra el sistema.</p>,
            },
            {
              contacto: conCodigo ? 'abierto' : 'apagado',
              titulo: 'Un código de tu celular',
              contenido: <p>Cambia cada 30 segundos. Nadie entra solo con tu contraseña.</p>,
            },
            { contacto: 'apagado', titulo: 'Adentro' },
          ]}
        />
      </main>
    </>
  )
}

/** Solo la primera vez: la app del celular aprende la clave de esta cuenta. */
function Configurar({ app }: { app: AppDeCodigos }) {
  const lado = app.qr.length
  const cuadros = app.qr.flatMap((fila, y) =>
    [...fila].map((cuadro, x) => (cuadro === '1' ? `M${x} ${y}h1v1h-1z` : '')),
  )
  return (
    <>
      <p>
        Desde ahora entras con tu contraseña y un código de tu celular. Abre Google Authenticator,
        Microsoft Authenticator u otra app de códigos, agrega una cuenta y escanea esto:
      </p>
      <svg
        className="qr"
        role="img"
        aria-label="Código QR para la app de códigos"
        viewBox={`-4 -4 ${lado + 8} ${lado + 8}`}
        shapeRendering="crispEdges"
      >
        <path d={cuadros.join('')} />
      </svg>
      <details className="guia">
        <summary>No puedo escanearlo</summary>
        <p>Escribe esta clave en la app y elige «basada en el tiempo»:</p>
        <p className="clave-app">{app.clave.match(/.{4}/g)?.join(' ')}</p>
      </details>
    </>
  )
}

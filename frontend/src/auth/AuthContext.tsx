import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { SESION_CADUCADA, api, borrarSesion, guardarSesion } from '../api/client'
import type { AppDeCodigos, Perfil } from '../api/types'

interface FaltaCodigo {
  configurar: AppDeCodigos | null
}

interface AuthState {
  perfil: Perfil | null
  cargando: boolean
  /** La sesión venció: se pide la contraseña sin tirar lo que había en pantalla. */
  caducada: boolean
  /** Sin `codigo` (o si falta) no entra: dice que falta y, la primera vez, cómo configurarlo. */
  entrar: (username: string, password: string, codigo: string) => Promise<FaltaCodigo | null>
  salir: () => void
  /** Vuelve a pedir lo que puede hacer (p. ej. al encender un módulo). */
  recargar: () => Promise<void>
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [perfil, setPerfil] = useState<Perfil | null>(null)
  const [cargando, setCargando] = useState(true)
  const [caducada, setCaducada] = useState(false)

  useEffect(() => {
    const alCaducar = () => setCaducada(true)
    window.addEventListener(SESION_CADUCADA, alCaducar)
    return () => window.removeEventListener(SESION_CADUCADA, alCaducar)
  }, [])

  useEffect(() => {
    // Si la sesión ya no vale (401), el cliente ya la borró y se muestra el login. Con otro
    // error sigue guardada y `Layout` ofrece reintentar.
    api
      .get<Perfil>('/auth/yo/')
      .then(setPerfil)
      .catch(() => {})
      .finally(() => setCargando(false))
  }, [])

  const recargar = useCallback(async () => setPerfil(await api.get<Perfil>('/auth/yo/')), [])

  const entrar = useCallback(
    async (username: string, password: string, codigo: string) => {
      const t = await api.post<
        { access: string; refresh: string } | (FaltaCodigo & { falta_codigo: true })
      >('/auth/login/', { username, password, codigo })
      if ('falta_codigo' in t) return t
      guardarSesion(t.access, t.refresh)
      await recargar()
      setCaducada(false)
      return null
    },
    [recargar],
  )

  const salir = useCallback(() => {
    borrarSesion()
    setPerfil(null)
    setCaducada(false)
  }, [])

  const valor = useMemo(
    () => ({ perfil, cargando, caducada, entrar, salir, recargar }),
    [perfil, cargando, caducada, entrar, salir, recargar],
  )
  return <AuthContext.Provider value={valor}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth debe usarse dentro de AuthProvider')
  return ctx
}

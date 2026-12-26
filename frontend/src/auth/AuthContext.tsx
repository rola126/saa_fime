import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { SESION_CADUCADA, api, borrarSesion, guardarSesion, haySesionGuardada } from '../api/client'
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
    // Sin sesión válida el backend responde 401 y se muestra el login.
    api
      .get<Perfil>('/auth/yo/')
      .then(setPerfil)
      .catch(() => {
        if (haySesionGuardada()) borrarSesion()
      })
      .finally(() => setCargando(false))
  }, [])

  const entrar = useCallback(async (username: string, password: string, codigo: string) => {
    const t = await api.post<
      { access: string; refresh: string } | (FaltaCodigo & { falta_codigo: true })
    >('/auth/login/', { username, password, codigo })
    if ('falta_codigo' in t) return t
    guardarSesion(t.access, t.refresh)
    setPerfil(await api.get<Perfil>('/auth/yo/'))
    setCaducada(false)
    return null
  }, [])

  const salir = useCallback(() => {
    borrarSesion()
    setPerfil(null)
    setCaducada(false)
  }, [])

  const valor = useMemo(
    () => ({ perfil, cargando, caducada, entrar, salir }),
    [perfil, cargando, caducada, entrar, salir],
  )
  return <AuthContext.Provider value={valor}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth debe usarse dentro de AuthProvider')
  return ctx
}

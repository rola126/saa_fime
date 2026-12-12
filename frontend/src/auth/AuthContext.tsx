import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { api, borrarSesion, guardarSesion, haySesionGuardada } from '../api/client'
import type { Perfil } from '../api/types'

interface AuthState {
  perfil: Perfil | null
  cargando: boolean
  entrar: (username: string, password: string) => Promise<void>
  salir: () => void
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [perfil, setPerfil] = useState<Perfil | null>(null)
  const [cargando, setCargando] = useState(haySesionGuardada())

  useEffect(() => {
    if (!haySesionGuardada()) return
    api
      .get<Perfil>('/auth/yo/')
      .then(setPerfil)
      .catch(() => borrarSesion())
      .finally(() => setCargando(false))
  }, [])

  const entrar = useCallback(async (username: string, password: string) => {
    const t = await api.post<{ access: string; refresh: string }>('/auth/login/', {
      username,
      password,
    })
    guardarSesion(t.access, t.refresh)
    setPerfil(await api.get<Perfil>('/auth/yo/'))
  }, [])

  const salir = useCallback(() => {
    borrarSesion()
    setPerfil(null)
  }, [])

  const valor = useMemo(
    () => ({ perfil, cargando, entrar, salir }),
    [perfil, cargando, entrar, salir],
  )
  return <AuthContext.Provider value={valor}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth debe usarse dentro de AuthProvider')
  return ctx
}

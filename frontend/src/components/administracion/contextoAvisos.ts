import { createContext, useContext } from 'react'

export type TipoAviso = 'ok' | 'error'
export type Avisar = (texto: string, tipo?: TipoAviso) => void

/** Sin proveedor (p. ej. en una prueba aislada) los avisos simplemente no se muestran. */
export const ContextoAvisos = createContext<Avisar>(() => {})

/** Función para mostrar un aviso breve en una esquina de la pantalla. */
export const useAvisar = () => useContext(ContextoAvisos)

import { ApiError } from './client'

export interface ErroresDeFormulario {
  /** Mensaje que no es de un campo en particular. */
  general: string
  /** Mensaje por campo: { password: "…" }. Varios mensajes se unen con un espacio. */
  campos: Record<string, string>
}

/** Convierte un error de la API en lo que se muestra junto a cada campo del formulario. */
export function erroresDeFormulario(e: unknown): ErroresDeFormulario {
  if (!(e instanceof ApiError)) {
    return { general: 'No se pudo guardar. Revisa la conexión e inténtalo de nuevo.', campos: {} }
  }
  const texto = (v: unknown) => (Array.isArray(v) ? v.map(String).join(' ') : String(v))
  const campos: Record<string, string> = {}
  let general = typeof e.detalle.detail === 'string' ? e.detalle.detail : ''
  for (const [clave, valor] of Object.entries(e.detalle)) {
    if (clave === 'detail') continue
    if (clave === 'non_field_errors') general = general || texto(valor)
    else campos[clave] = texto(valor)
  }
  if (!general && Object.keys(campos).length === 0) general = `Error ${e.status}.`
  return { general, campos }
}

/** Una sola frase con el motivo del error: para un aviso breve. */
export function primerMensaje(e: unknown): string {
  const { general, campos } = erroresDeFormulario(e)
  return general || Object.values(campos)[0] || 'No se pudo guardar.'
}

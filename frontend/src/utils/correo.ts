export const DOMINIO_CORREO = 'uadec.edu.mx'

/**
 * Lo que se escribe antes del @: sin espacios y, si pegaron la dirección completa de
 * nuestro dominio, sin el «@dominio» (que la pantalla ya muestra fijo).
 */
export function limpiarUsuario(entrada: string, dominio: string = DOMINIO_CORREO): string {
  const sinEspacios = entrada.replace(/\s+/g, '')
  const sufijo = `@${dominio}`.toLowerCase()
  return sinEspacios.toLowerCase().endsWith(sufijo)
    ? sinEspacios.slice(0, -sufijo.length)
    : sinEspacios
}

/** ¿Sirve como parte antes del @? Letras, números y . _ % + - (sin @ ni espacios). */
export function usuarioValido(usuario: string): boolean {
  return (
    /^[a-z0-9._%+-]+$/i.test(usuario) &&
    !usuario.startsWith('.') &&
    !usuario.endsWith('.') &&
    !usuario.includes('..')
  )
}

/** Dirección completa en minúsculas. El servidor la vuelve a validar. */
export function direccionCompleta(usuario: string, dominio: string = DOMINIO_CORREO): string {
  return `${usuario}@${dominio}`.toLowerCase()
}

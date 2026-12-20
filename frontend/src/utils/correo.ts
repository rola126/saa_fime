export const DOMINIO_CORREO = 'uadec.edu.mx'

/** ¿La dirección es del dominio exacto (sin subdominios)? El servidor lo vuelve a revisar. */
export function esCorreoDelDominio(correo: string, dominio: string = DOMINIO_CORREO): boolean {
  const partes = correo.trim().toLowerCase().split('@')
  return partes.length === 2 && partes[0] !== '' && partes[1] === dominio.toLowerCase()
}

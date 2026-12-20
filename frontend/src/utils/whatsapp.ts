const LADA_MEXICO = '52'

/**
 * Número en el formato de wa.me (solo dígitos, con la lada del país).
 * Acepta «866 123 4567», «+52 866 123 4567» o «044 866…»; con 10 dígitos supone México.
 * Devuelve null si no parece un número telefónico.
 */
export function numeroWhatsapp(entrada: string): string | null {
  const digitos = entrada.replace(/\D/g, '').replace(/^00/, '')
  if (digitos.length === 10) return LADA_MEXICO + digitos
  if (digitos.length === 13 && digitos.startsWith('521')) return LADA_MEXICO + digitos.slice(3) // formato antiguo de celular
  if (digitos.length >= 11 && digitos.length <= 15) return digitos
  return null
}

/** Enlace que abre la conversación de WhatsApp con el mensaje ya escrito. */
export function urlWhatsapp(telefono: string, mensaje: string): string | null {
  const numero = numeroWhatsapp(telefono)
  return numero ? `https://wa.me/${numero}?text=${encodeURIComponent(mensaje)}` : null
}

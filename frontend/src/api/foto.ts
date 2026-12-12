/**
 * Fotografía del interesado: el navegador la reduce y la convierte a JPEG antes de
 * enviarla. Así una foto de celular de varios MB viaja como ~150 KB, sin importar el
 * formato original (JPG, PNG, HEIC en Safari…). El servidor la valida otra vez y la
 * recorta a tamaño infantil.
 */
export const FOTO_LADO_MAX = 1000 // px del lado mayor
export const FOTO_CALIDAD = 0.9
export const MENSAJE_FOTO_ILEGIBLE = 'No se pudo leer la imagen. Usa una fotografía JPG o PNG.'

async function abrir(archivo: File): Promise<ImageBitmap | HTMLImageElement> {
  try {
    return await createImageBitmap(archivo)
  } catch {
    // Navegadores sin createImageBitmap, o que solo saben abrirla como <img>.
    const url = URL.createObjectURL(archivo)
    try {
      return await new Promise<HTMLImageElement>((resolve, reject) => {
        const img = new Image()
        img.onload = () => resolve(img)
        img.onerror = () => reject(new Error(MENSAJE_FOTO_ILEGIBLE))
        img.src = url
      })
    } finally {
      URL.revokeObjectURL(url)
    }
  }
}

/** Devuelve la foto como «data:image/jpeg;base64,…» con el lado mayor ≤ FOTO_LADO_MAX. */
export async function reducirFoto(archivo: File): Promise<string> {
  if (!archivo.type.startsWith('image/')) throw new Error(MENSAJE_FOTO_ILEGIBLE)
  const imagen = await abrir(archivo)
  const ancho = 'naturalWidth' in imagen ? imagen.naturalWidth : imagen.width
  const alto = 'naturalHeight' in imagen ? imagen.naturalHeight : imagen.height
  if (!ancho || !alto) throw new Error(MENSAJE_FOTO_ILEGIBLE)
  const escala = Math.min(1, FOTO_LADO_MAX / Math.max(ancho, alto))
  const lienzo = document.createElement('canvas')
  lienzo.width = Math.round(ancho * escala)
  lienzo.height = Math.round(alto * escala)
  const ctx = lienzo.getContext('2d')
  if (!ctx) throw new Error(MENSAJE_FOTO_ILEGIBLE)
  ctx.fillStyle = '#fff' // lo transparente (PNG) queda en blanco, como en la hoja
  ctx.fillRect(0, 0, lienzo.width, lienzo.height)
  ctx.drawImage(imagen, 0, 0, lienzo.width, lienzo.height)
  if ('close' in imagen) imagen.close()
  return lienzo.toDataURL('image/jpeg', FOTO_CALIDAD)
}

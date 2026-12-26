/**
 * Fotografía del interesado: el navegador la reduce y la convierte a JPEG antes de
 * enviarla. Así una foto de celular de varios MB viaja como ~150 KB, sin importar el
 * formato original (JPG, PNG, HEIC en Safari…). El servidor la valida otra vez y la
 * recorta a tamaño infantil.
 */
export const FOTO_LADO_MAX = 1000 // px del lado mayor
export const TICKET_LADO_MAX = 1600 // un ticket tiene letra chica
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

async function enLienzo(archivo: File, lado: number): Promise<HTMLCanvasElement> {
  if (!archivo.type.startsWith('image/')) throw new Error(MENSAJE_FOTO_ILEGIBLE)
  const imagen = await abrir(archivo)
  const ancho = 'naturalWidth' in imagen ? imagen.naturalWidth : imagen.width
  const alto = 'naturalHeight' in imagen ? imagen.naturalHeight : imagen.height
  if (!ancho || !alto) throw new Error(MENSAJE_FOTO_ILEGIBLE)
  const escala = Math.min(1, lado / Math.max(ancho, alto))
  const lienzo = document.createElement('canvas')
  lienzo.width = Math.round(ancho * escala)
  lienzo.height = Math.round(alto * escala)
  const ctx = lienzo.getContext('2d')
  if (!ctx) throw new Error(MENSAJE_FOTO_ILEGIBLE)
  ctx.fillStyle = '#fff' // lo transparente (PNG) queda en blanco, como en la hoja
  ctx.fillRect(0, 0, lienzo.width, lienzo.height)
  ctx.drawImage(imagen, 0, 0, lienzo.width, lienzo.height)
  if ('close' in imagen) imagen.close()
  return lienzo
}

/** Devuelve la foto como «data:image/jpeg;base64,…» con el lado mayor ≤ `lado`. */
export async function reducirFoto(archivo: File, lado = FOTO_LADO_MAX): Promise<string> {
  return (await enLienzo(archivo, lado)).toDataURL('image/jpeg', FOTO_CALIDAD)
}

/** Una factura o un comprobante: la foto va reducida; lo demás, tal cual, y el servidor decide. */
export async function reducirPapel(archivo: File): Promise<Blob> {
  try {
    const lienzo = await enLienzo(archivo, TICKET_LADO_MAX)
    const foto = await new Promise<Blob | null>((listo) =>
      lienzo.toBlob(listo, 'image/jpeg', FOTO_CALIDAD),
    )
    return foto ?? archivo
  } catch {
    return archivo
  }
}

export const MENSAJE_CAMARA_SIN_IMAGEN =
  'La cámara aún no tiene imagen. Espera un momento e inténtalo otra vez.'

/** Texto para la secretaria según el motivo por el que no se pudo abrir la cámara. */
export function mensajeDeCamara(error: unknown): string {
  const nombre = error instanceof DOMException ? error.name : ''
  if (nombre === 'NotAllowedError' || nombre === 'SecurityError') {
    return 'La cámara está bloqueada. Permite el acceso en el navegador (icono junto a la dirección) o elige un archivo.'
  }
  if (nombre === 'NotFoundError' || nombre === 'OverconstrainedError') {
    return 'No se encontró ninguna cámara en este equipo. Elige un archivo.'
  }
  if (nombre === 'NotReadableError' || nombre === 'AbortError') {
    return 'La cámara está en uso por otra aplicación. Ciérrala o elige un archivo.'
  }
  return 'No se pudo abrir la cámara. Elige un archivo.'
}

const PROPORCION_FOTO = 5 / 6 // tamaño infantil, igual que el recorte del servidor
const CENTRADO_VERTICAL = 0.35 // se conserva más arriba: ahí está el rostro

/**
 * Toma el cuadro actual de la cámara ya recortado a 5:6 (lo que se ve en el marco) y lo
 * devuelve como «data:image/jpeg;base64,…». No se voltea: el espejo es solo de la vista.
 */
export function fotoDeVideo(video: HTMLVideoElement): string {
  const { videoWidth: ancho, videoHeight: alto } = video
  if (!ancho || !alto) throw new Error(MENSAJE_CAMARA_SIN_IMAGEN)
  let sw = ancho
  let sh = alto
  let sx = 0
  let sy = 0
  if (ancho / alto > PROPORCION_FOTO) {
    sw = alto * PROPORCION_FOTO
    sx = (ancho - sw) / 2
  } else {
    sh = ancho / PROPORCION_FOTO
    sy = (alto - sh) * CENTRADO_VERTICAL
  }
  const escala = Math.min(1, FOTO_LADO_MAX / Math.max(sw, sh))
  const lienzo = document.createElement('canvas')
  lienzo.width = Math.round(sw * escala)
  lienzo.height = Math.round(sh * escala)
  const ctx = lienzo.getContext('2d')
  if (!ctx) throw new Error(MENSAJE_CAMARA_SIN_IMAGEN)
  ctx.drawImage(video, sx, sy, sw, sh, 0, 0, lienzo.width, lienzo.height)
  return lienzo.toDataURL('image/jpeg', FOTO_CALIDAD)
}

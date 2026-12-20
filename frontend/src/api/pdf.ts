import { ApiError, api } from './client'

export const MENSAJE_PDF_NO_ABIERTO = 'No se pudo abrir el PDF.'
export const AYUDA_PDF_NO_PAGADO =
  'El PDF se podrá descargar cuando el documento esté pagado, con beca o sin costo.'

/** Texto para la secretaria: el motivo que da el servidor (p. ej. «no está pagado»). */
export function mensajeDePdf(error: unknown): string {
  const motivo = error instanceof ApiError ? error.detalle.detail : undefined
  return typeof motivo === 'string' ? motivo : MENSAJE_PDF_NO_ABIERTO
}

/** Abre el PDF autenticado en una pestaña nueva. */
export async function abrirPdf(folio: string): Promise<void> {
  // La pestaña se abre antes del fetch para que el navegador no bloquee la ventana.
  const ventana = window.open('', '_blank')
  try {
    const blob = await api.blob(`/documentos/${folio}/pdf/`)
    const url = URL.createObjectURL(blob)
    if (ventana) ventana.location.href = url
    else window.location.href = url
    setTimeout(() => URL.revokeObjectURL(url), 60_000)
  } catch (e) {
    ventana?.close()
    throw e
  }
}

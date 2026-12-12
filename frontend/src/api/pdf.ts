import { api } from './client'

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

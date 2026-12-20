import { api } from './client'

export const MENSAJE_VENTANA_BLOQUEADA =
  'El navegador bloqueó la ventana del PDF. Permite las ventanas emergentes de este sitio.'

/** Abre en otra pestaña el PDF de ejemplo con el texto que se está escribiendo (sin guardarlo). */
export async function abrirVistaPreviaPdf(tipoId: number, cuerpo: string): Promise<void> {
  // La pestaña se abre antes de pedir el PDF para que el navegador no la bloquee.
  const ventana = window.open('', '_blank')
  if (!ventana) throw new Error(MENSAJE_VENTANA_BLOQUEADA)
  try {
    const blob = await api.blob(`/gestion/tipos/${tipoId}/vista-previa-pdf/`, { cuerpo })
    const url = URL.createObjectURL(blob)
    ventana.location.href = url
    setTimeout(() => URL.revokeObjectURL(url), 60_000)
  } catch (e) {
    ventana.close()
    throw e
  }
}

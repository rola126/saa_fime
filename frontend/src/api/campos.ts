import type { CampoTipo } from './types'

/** Valores con que arranca el formulario: los campos que traen un texto inicial. */
export function valoresIniciales(campos: CampoTipo[]): Record<string, string> {
  return Object.fromEntries(
    campos
      .filter((c) => c.valor_inicial && c.tipo !== 'periodo' && c.tipo !== 'vacaciones')
      .map((c) => [c.clave, c.valor_inicial]),
  )
}

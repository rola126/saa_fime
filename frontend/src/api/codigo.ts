/** Quita lo que no es letra o número: «abcd-efgh jkmn» → «ABCDEFGHJKMN». */
export function normalizarCodigo(texto: string): string {
  return texto.replace(/[^a-z0-9]/gi, '').toUpperCase()
}

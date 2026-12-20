/** Minúsculas y sin acentos: para buscar «lopez» y encontrar «López». */
export function sinAcentos(texto: string): string {
  return texto
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .toLowerCase()
}

/** ¿Contiene `texto` a `busqueda`, sin importar mayúsculas ni acentos? */
export function contiene(texto: string, busqueda: string): boolean {
  return sinAcentos(texto).includes(sinAcentos(busqueda.trim()))
}

/** Iniciales para un avatar: «Ana López» → «AL»; sin nombre, las del usuario. */
export function iniciales(nombre: string, usuario: string): string {
  const partes = nombre.trim().split(/\s+/).filter(Boolean)
  const letras = partes.length > 0 ? partes.slice(0, 2) : [usuario]
  return letras
    .map((p) => p[0] ?? '')
    .join('')
    .toUpperCase()
}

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

/** Los repetidos, una vez y con cuántos son: «Constancia de estudios (2), Credencial». */
export function contados(nombres: string[]): string {
  return [...new Set(nombres)]
    .map((n) => {
      const cuantos = nombres.filter((otro) => otro === n).length
      return cuantos > 1 ? `${n} (${cuantos})` : n
    })
    .join(', ')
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

/** Clave para un campo a partir de su etiqueta: «Fecha de salida» → «fecha_de_salida». */
export function claveDesdeEtiqueta(etiqueta: string): string {
  const base = sinAcentos(etiqueta)
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '')
    .slice(0, 40)
  return /^[0-9]/.test(base) ? `c_${base}`.slice(0, 40) : base
}

const PESOS = new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' })

/** «$1,250.00», del importe como lo manda la API. */
export const pesos = (importe: string | number) => PESOS.format(Number(importe))

/** «3» o «2.5», sin los ceros con que la manda la API. */
export const cantidad = (texto: string) => Number(texto).toLocaleString('es-MX')

/** «1 litro» o «12 litros»; una abreviatura («kg») se queda igual. */
export function cuanto(cuantos: string, unidad: string) {
  const enPlural = unidad
    .replace(/^(\p{L}{3,}[aeo])$/u, '$1s')
    .replace(/^(\p{L}{3,})ón$/u, '$1ones')
    .replace(/^(\p{L}{3,}[lr])$/u, '$1es')
  return `${cantidad(cuantos)} ${Number(cuantos) === 1 ? unidad : enPlural}`.trim()
}

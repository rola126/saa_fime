const PESOS = new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' })

/** «$1,250.00», del importe como lo manda la API. */
export const pesos = (importe: string | number) => PESOS.format(Number(importe))

/** «3» o «2.5», sin los ceros con que la manda la API. */
export const cantidad = (texto: string) => Number(texto).toLocaleString('es-MX')

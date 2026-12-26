const PESOS = new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' })

/** «$1,250.00», del importe como lo manda la API. */
export const pesos = (importe: string) => PESOS.format(Number(importe))

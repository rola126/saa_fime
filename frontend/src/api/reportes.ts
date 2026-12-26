import { api } from './client'

export interface Periodo {
  desde: string
  hasta: string
}

export type AtajoPeriodo = 'mes' | 'mes-anterior' | 'anio' | 'todo'

export const ATAJOS: { clave: AtajoPeriodo; texto: string }[] = [
  { clave: 'mes', texto: 'Este mes' },
  { clave: 'mes-anterior', texto: 'Mes anterior' },
  { clave: 'anio', texto: 'Este año' },
  { clave: 'todo', texto: 'Todo' },
]

/** AAAA-MM-DD con la fecha local (`toISOString` usa UTC y cerca de la medianoche cambia el día). */
export function fechaISO(fecha: Date): string {
  const mes = String(fecha.getMonth() + 1).padStart(2, '0')
  const dia = String(fecha.getDate()).padStart(2, '0')
  return `${fecha.getFullYear()}-${mes}-${dia}`
}

/** Fechas de un periodo habitual. «Todo» las deja vacías: sin límite. */
export function periodoDe(atajo: AtajoPeriodo, hoy: Date = new Date()): Periodo {
  const anio = hoy.getFullYear()
  const mes = hoy.getMonth()
  switch (atajo) {
    case 'mes':
      return { desde: fechaISO(new Date(anio, mes, 1)), hasta: fechaISO(hoy) }
    case 'mes-anterior':
      return {
        desde: fechaISO(new Date(anio, mes - 1, 1)),
        hasta: fechaISO(new Date(anio, mes, 0)),
      }
    case 'anio':
      return { desde: fechaISO(new Date(anio, 0, 1)), hasta: fechaISO(hoy) }
    case 'todo':
      return { desde: '', hasta: '' }
  }
}

/** El final va antes que el principio: no se consulta. */
export const alReves = ({ desde, hasta }: Periodo) => desde !== '' && hasta !== '' && desde > hasta

/** Texto de la consulta (`?desde=…`) con solo lo que tiene valor. */
export function consultaReporte(desde: string, hasta: string, tipo: string): string {
  const params = new URLSearchParams()
  if (desde) params.set('desde', desde)
  if (hasta) params.set('hasta', hasta)
  if (tipo) params.set('tipo', tipo)
  const texto = params.toString()
  return texto ? `?${texto}` : ''
}

/** Nombre del archivo que se guarda; el mismo que propone el servidor. */
export function nombreExcel(desde: string, hasta: string): string {
  if (!desde && !hasta) return 'documentos.xlsx'
  return `documentos_${desde || 'inicio'}_${hasta || 'hoy'}.xlsx`
}

/** Guarda en el equipo un archivo ya descargado. */
export function guardarArchivo(blob: Blob, nombre: string): void {
  const url = URL.createObjectURL(blob)
  const enlace = document.createElement('a')
  enlace.href = url
  enlace.download = nombre
  document.body.appendChild(enlace)
  enlace.click()
  enlace.remove()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

/** Descarga el reporte en Excel (con la sesión del usuario) y lo guarda en el equipo. */
export async function descargarExcel(desde: string, hasta: string, tipo: string): Promise<void> {
  const blob = await api.blob(`/reportes/documentos.xlsx${consultaReporte(desde, hasta, tipo)}`)
  guardarArchivo(blob, nombreExcel(desde, hasta))
}

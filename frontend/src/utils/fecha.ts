const RELATIVO = new Intl.RelativeTimeFormat('es-MX', { numeric: 'auto' })
const medianoche = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()

/** «viernes, 25 de diciembre». */
export const hoyEnTexto = () =>
  new Date().toLocaleDateString('es-MX', { weekday: 'long', day: 'numeric', month: 'long' })

/** Por día de calendario, no por horas transcurridas. */
export const diasDesde = (iso: string, hoy: Date = new Date()) =>
  Math.round((medianoche(hoy) - medianoche(new Date(iso))) / 86_400_000)

/** «hoy», «ayer», «hace 5 días». */
export const haceCuanto = (iso: string, hoy?: Date) => RELATIVO.format(-diasDesde(iso, hoy), 'day')

/** «Diciembre de 2026», de cualquier día de ese mes. */
export function mesLargo(fecha: string): string {
  const texto = new Date(`${fecha}T00:00`).toLocaleDateString('es-MX', {
    month: 'long',
    year: 'numeric',
  })
  return texto[0].toUpperCase() + texto.slice(1)
}

/** «22 dic 2026, 10:30 a.m.». */
export const conHora = (iso: string) =>
  new Date(iso).toLocaleString('es-MX', { dateStyle: 'medium', timeStyle: 'short' })

/** Ese día en la forma del campo de fecha: 2026-12-26. */
export const comoCampo = (iso?: string) => {
  const d = iso ? new Date(iso) : new Date()
  return new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 10)
}

/** «22 dic 2026». A un día sin hora se le pone una, para que la zona horaria no lo recorra. */
export const soloDia = (fecha: string) =>
  new Date(fecha.length === 10 ? `${fecha}T00:00` : fecha).toLocaleDateString('es-MX', {
    dateStyle: 'medium',
  })

/** «martes, 2 de marzo de 2027, 12:00 a 13:00». */
export const cuandoEs = (r: { fecha: string; desde: string; hasta: string }) =>
  `${new Date(`${r.fecha}T00:00`).toLocaleDateString('es-MX', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  })}, ${r.desde} a ${r.hasta}`

import type { ClaseConAsistencia, EstadoDeAsistencia } from '../api/types'

const ESTADOS: Record<EstadoDeAsistencia, string> = {
  a_tiempo: 'A tiempo',
  tarde: 'Tarde',
  sin_registro: 'Sin registro',
  justificada: 'Justificada',
  por_dar: 'Por dar',
}

/** «A tiempo», «Tarde, 12 min», «Justificada: Permiso». */
export function comoQuedo(c: ClaseConAsistencia): string {
  if (c.estado === 'tarde') return `Tarde, ${c.minutos} min`
  if (c.estado === 'justificada') return `Justificada: ${c.justificacion}`
  return ESTADOS[c.estado]
}

/** Los mismos de `Justificacion.Motivo` en el servidor. */
export const MOTIVOS: Record<string, string> = {
  olvido: 'Di la clase, pero no me registré',
  comision: 'Comisión de la Facultad',
  permiso: 'Permiso',
  repuse: 'La repuse otro día',
  otro: 'Otro motivo',
}

/** «Del 8 feb 2027 al 9 feb 2027», o un solo día. */
export const enDias = (desde: string, hasta: string, dia: (f: string) => string) =>
  desde === hasta ? dia(desde) : `Del ${dia(desde)} al ${dia(hasta)}`

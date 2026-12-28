import type { GrupoEscolar } from '../api/types'

/** Los días de clases, como se leen. */
export const DIAS = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado']

/** En vacaciones no hay tope: son pocas semanas y se dan más horas en cada una. */
export const horasPuestas = (
  { tipo }: Pick<GrupoEscolar, 'tipo'>,
  { horas, puestas }: Pick<GrupoEscolar, 'horas' | 'puestas'>,
) => (tipo === 'intersemestral' ? `${puestas} h a la semana` : `${puestas} de ${horas} h`)

import type { AvanceDePlaneacion } from '../api/types'

/** «Falta la carta descriptiva. Horas planeadas: 3 de 64.» */
export function avanceDe(m: Pick<AvanceDePlaneacion, 'carta' | 'hechas' | 'total' | 'completa'>) {
  if (m.completa) return 'Terminada.'
  const carta = m.carta ? 'La carta descriptiva ya está' : 'Falta la carta descriptiva'
  return `${carta}. Horas planeadas: ${m.hechas} de ${m.total}.`
}

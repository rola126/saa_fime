import type { Salon } from '../api/types'

export const TIPOS_DE_SALON: Record<Salon['tipo'], string> = {
  aula: 'Aulas',
  laboratorio: 'Laboratorios',
  computo: 'Salas de cómputo',
}

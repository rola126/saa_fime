import { useState } from 'react'
import type { Semestre } from './types'
import { useDatos } from './useDatos'

/**
 * El semestre que se ve: de entrada, el más nuevo con grupos o el que sigue.
 * `conVacaciones` ofrece también el verano y el invierno, si tienen materias.
 */
export function useSemestre(conVacaciones = false, modulo: 'horarios' | 'docentes' = 'horarios') {
  const [elegido, setElegido] = useState('')
  const { datos, error, recargar } = useDatos<Semestre[]>(
    `/${modulo}/periodos/`,
    'No se pudieron cargar los semestres.',
  )
  const semestres = datos?.filter((s) => !s.clave.endsWith('V')) ?? []
  const periodo = elegido || (semestres.find((s) => s.grupos > 0) ?? semestres.at(0))?.clave || null
  const elegir: (clave: string) => void = setElegido
  return {
    periodo,
    semestres: (conVacaciones && datos) || semestres,
    error,
    recargar,
    setElegido: elegir,
  }
}

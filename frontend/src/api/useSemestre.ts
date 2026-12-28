import { useState } from 'react'
import type { Semestre } from './types'
import { useDatos } from './useDatos'

/** El semestre que se ve: de entrada, el más nuevo con grupos o el que sigue. */
export function useSemestre() {
  const [elegido, setElegido] = useState('')
  const { datos, error, recargar } = useDatos<Semestre[]>(
    '/horarios/periodos/',
    'No se pudieron cargar los semestres.',
  )
  const periodo = elegido || (datos && (datos.find((s) => s.grupos > 0) ?? datos[0])?.clave) || null
  const elegir: (clave: string) => void = setElegido
  return { periodo, semestres: datos ?? [], error, recargar, setElegido: elegir }
}

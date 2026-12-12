import { describe, expect, it } from 'vitest'
import type { Carrera } from '../api/types'
import { carrerasVisibles, normalizarSeleccion, planesVisibles } from '../utils/catalogo'

const carreras: Carrera[] = [
  {
    id: 1,
    nombre: 'IME',
    siglas: 'IME',
    activa: true,
    planes: [
      { clave: '966', duracion_semestres: 10, activo: false },
      { clave: 'A05', duracion_semestres: 9, activo: true },
    ],
  },
  {
    id: 2,
    nombre: 'IMTC',
    siglas: 'IMTC',
    activa: true,
    planes: [{ clave: 'A34', duracion_semestres: 9, activo: true }],
  },
  {
    id: 3,
    nombre: 'IEI',
    siglas: 'IEI',
    activa: false,
    planes: [{ clave: '957', duracion_semestres: 10, activo: true }],
  },
]

describe('catálogo según el documento', () => {
  it('sin aceptar inactivos solo muestra carreras y planes activos', () => {
    expect(carrerasVisibles(carreras, false).map((c) => c.nombre)).toEqual(['IME', 'IMTC'])
    expect(planesVisibles(carreras[0], false).map((p) => p.clave)).toEqual(['A05'])
  })

  it('aceptando inactivos muestra todo', () => {
    expect(carrerasVisibles(carreras, true).map((c) => c.nombre)).toEqual(['IME', 'IMTC', 'IEI'])
    expect(planesVisibles(carreras[0], true).map((p) => p.clave)).toEqual(['966', 'A05'])
  })

  it('una carrera sin planes elegibles no se muestra', () => {
    const solo: Carrera[] = [
      { ...carreras[0], planes: [{ clave: '966', duracion_semestres: 10, activo: false }] },
    ]
    expect(carrerasVisibles(solo, false)).toEqual([])
  })

  it('limpia un plan que el nuevo documento no acepta', () => {
    expect(normalizarSeleccion(carreras, 'IME', '966', false)).toEqual({
      carrera: 'IME',
      plan: 'A05', // queda un solo plan activo y se elige solo
    })
  })

  it('conserva la selección si sigue siendo válida', () => {
    expect(normalizarSeleccion(carreras, 'IME', '966', true)).toEqual({
      carrera: 'IME',
      plan: '966',
    })
  })

  it('limpia la carrera si el documento no acepta carreras inactivas', () => {
    expect(normalizarSeleccion(carreras, 'IEI', '957', false)).toEqual({ carrera: '', plan: '' })
  })

  it('elige solo el plan único de una carrera', () => {
    expect(normalizarSeleccion(carreras, 'IMTC', '', false)).toEqual({
      carrera: 'IMTC',
      plan: 'A34',
    })
  })
})

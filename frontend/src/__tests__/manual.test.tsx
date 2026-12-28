import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import type { Perfil } from '../api/types'
import Layout from '../components/Layout'
import { GUIAS, PARA_EMPEZAR } from '../manual'
import { areasDe, NINGUNO } from '../modulos'
import Manual from '../pages/Manual'

const MODULOS = [
  'tramites',
  'mantenimiento',
  'pagos',
  'solicitudes',
  'compras',
  'horarios',
  'docentes',
  'privacidad',
  'laboratorios',
  'comunicacion',
  'capacitacion',
  'atencion',
  'tablero',
  'extracurriculares',
  'oficios',
  'reservas',
  'evidencias',
  'contabilidad',
  'badges',
  'cursos',
]
const JEFE = { username: 'jefe', es_admin: true, modulos: MODULOS } as unknown as Perfil
const CAJA = {
  username: 'caja',
  es_admin: false,
  modulos: ['pagos'],
  permisos: { ...NINGUNO, usa_pagos: true, confirma_pagos: true },
} as unknown as Perfil

let perfil = JEFE
vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))
afterEach(cleanup)

function abrir(ruta: string) {
  render(
    <MemoryRouter initialEntries={[ruta]}>
      <Routes>
        <Route element={<Layout />}>
          <Route path="manual" element={<Manual />} />
          <Route path="*" element={null} />
        </Route>
      </Routes>
    </MemoryRouter>,
  )
}

it('cada pantalla del menú tiene su guía, y ninguna guía sobra', () => {
  const rutas = areasDe(JEFE).flatMap((area) => area.enlaces.map((e) => e.a))
  expect(Object.keys(GUIAS).sort()).toEqual([...rutas].sort())
  for (const paso of PARA_EMPEZAR) expect(rutas).toContain(paso.a)
})

it('a cada quien le salen solo sus secciones', () => {
  perfil = CAJA
  abrir('/manual')
  expect(screen.getByRole('heading', { name: 'Corte de caja' })).toBeVisible()
  expect(screen.queryByRole('heading', { name: 'Conciliación' })).not.toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'Quién hace qué' })).not.toBeInTheDocument()
  cleanup()
  perfil = JEFE
  abrir('/manual')
  expect(screen.getByRole('heading', { name: 'Conciliación' })).toBeVisible()
  expect(screen.getByRole('heading', { name: 'Quién hace qué' })).toBeVisible()
})

it('desde una pantalla, «Manual» lleva a su guía', () => {
  perfil = CAJA
  abrir('/adeudos/25059812')
  // en la barra y, para el celular, en el menú
  const enlaces = screen.getAllByRole('link', { name: 'Manual' })
  expect(enlaces.map((e) => e.getAttribute('href'))).toEqual(Array(2).fill('/manual#/adeudos'))
})

it('no confunde dos pantallas que empiezan igual', () => {
  perfil = JEFE
  abrir('/laboratorios/material')
  const [enlace] = screen.getAllByRole('link', { name: 'Manual' })
  expect(enlace).toHaveAttribute('href', '/manual#/laboratorios/material')
})

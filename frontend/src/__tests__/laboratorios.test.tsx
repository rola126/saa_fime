import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Perfil } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import { NINGUNO } from '../modulos'
import Laboratorios from '../pages/Laboratorios'
import MaterialesLaboratorio from '../pages/MaterialesLaboratorio'

let perfil: Perfil = {
  username: 'lab',
  es_admin: false,
  modulos: ['laboratorios', 'mantenimiento'],
  permisos: { ...NINGUNO, usa_laboratorios: true, maneja_laboratorios: false },
} as unknown as Perfil

vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))

function json(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

const MATERIAL = {
  id: 1,
  nombre: 'Multímetro Fluke',
  taller: 'Electrónica',
  codigo: 'LAB-01',
  equipo: null,
  equipo_nombre: '',
  total: 3,
  prestados: 1,
  disponibles: 2,
  notas: '',
  activo: true,
}

const PRESTAMO = {
  id: 10,
  material: 1,
  material_nombre: 'Multímetro Fluke',
  taller: 'Electrónica',
  cantidad: 1,
  persona_tipo: 'alumno',
  persona_clave: '25059812',
  persona_nombre: 'ANA PEÑA',
  fecha_prestamo: '2027-01-10T12:00:00Z',
  fecha_limite: '2027-01-15',
  estado: 'prestado',
  vencido: false,
  prestado_por: 'lab',
  recibido_por: '',
  fecha_devolucion: null,
  notas: '',
  nota_devolucion: '',
}

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('Laboratorios', () => {
  it('muestra resumen, préstamos y permite registrar uno nuevo', async () => {
    const enviadas: unknown[] = []
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input)
      if (init?.method === 'POST') {
        enviadas.push({ url, body: JSON.parse(String(init.body)) })
        return json(PRESTAMO, 201)
      }
      if (url.includes('/laboratorios/material/resumen/')) {
        return json({ talleres: ['Electrónica'], en_prestamo: 1, vencidos: 0, incidencias: 0 })
      }
      if (url.includes('/laboratorios/material/para-prestar/')) return json([MATERIAL])
      return json({ count: 1, results: [PRESTAMO] })
    })

    render(
      <MemoryRouter>
        <Avisos>
          <Laboratorios />
        </Avisos>
      </MemoryRouter>,
    )

    expect(await screen.findByText('Multímetro Fluke')).toBeInTheDocument()
    expect(screen.getByText('en préstamo')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Registrar préstamo' }))
    fireEvent.change(await screen.findByLabelText('Material'), { target: { value: '1' } })
    fireEvent.change(screen.getByLabelText('Matrícula'), { target: { value: '25059812' } })
    fireEvent.click(screen.getByRole('button', { name: 'Prestar' }))
    await waitFor(() =>
      expect(enviadas).toEqual([
        expect.objectContaining({
          url: expect.stringContaining('/laboratorios/prestamos/'),
          body: expect.objectContaining({ material: 1, clave: '25059812', tipo_persona: 'alumno' }),
        }),
      ]),
    )
  })

  it('si regresa una parte, dice cuántos y los demás se siguen debiendo', async () => {
    const enviadas: unknown[] = []
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      if (init?.method === 'POST') {
        enviadas.push({ url: String(input), body: JSON.parse(String(init.body)) })
        return json(PRESTAMO)
      }
      if (String(input).includes('/resumen/'))
        return json({ talleres: [], en_prestamo: 1, vencidos: 0, incidencias: 0 })
      return json({ count: 1, results: [{ ...PRESTAMO, cantidad: 5 }] })
    })
    render(
      <MemoryRouter>
        <Avisos>
          <Laboratorios />
        </Avisos>
      </MemoryRouter>,
    )
    fireEvent.click(await screen.findByRole('button', { name: 'Ver' }))
    expect(screen.getByText(/los demás se siguen debiendo/)).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('¿Cuántos?'), { target: { value: '3' } })
    fireEvent.click(screen.getByRole('button', { name: 'Registrar devolución' }))
    await screen.findByText('Devolución registrada.')
    expect(enviadas).toEqual([
      {
        url: '/api/laboratorios/prestamos/10/devolver/',
        body: { estado: 'devuelto', cantidad: 3, nota: '', reportar_falla: false },
      },
    ])
  })

  it('MaterialesLaboratorio oculta «Agregar material» sin maneja_laboratorios', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(json({ count: 1, results: [MATERIAL] }))
    perfil = {
      ...perfil,
      permisos: { ...NINGUNO, usa_laboratorios: true, maneja_laboratorios: false },
    } as unknown as Perfil

    render(
      <MemoryRouter>
        <Avisos>
          <MaterialesLaboratorio />
        </Avisos>
      </MemoryRouter>,
    )

    expect(await screen.findByText('Multímetro Fluke')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Agregar material' })).not.toBeInTheDocument()
    cleanup()

    perfil = {
      ...perfil,
      permisos: { ...NINGUNO, usa_laboratorios: true, maneja_laboratorios: true },
    } as unknown as Perfil
    render(
      <MemoryRouter>
        <Avisos>
          <MaterialesLaboratorio />
        </Avisos>
      </MemoryRouter>,
    )
    expect(await screen.findByRole('button', { name: 'Agregar material' })).toBeInTheDocument()
  })
})

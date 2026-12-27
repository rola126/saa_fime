import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Perfil } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import { NINGUNO } from '../modulos'
import Capacitacion from '../pages/Capacitacion'

let perfil: Perfil = {
  username: 'cap',
  es_admin: false,
  modulos: ['capacitacion'],
  permisos: { ...NINGUNO, usa_capacitacion: true, maneja_capacitacion: false },
} as unknown as Perfil

vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))

function json(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

const REGISTRO = {
  id: 1,
  empleado: 7,
  empleado_nombre: 'María Torres',
  empleado_expediente: 'E001',
  tipo: 'seguridad',
  nombre: 'Uso de extintores',
  institucion: 'Protección Civil',
  horas: 8,
  fecha: '2027-01-10',
  vence: '2027-02-20',
  vigencia: 'por_vencer',
  notas: '',
  con_constancia: false,
  constancia_nombre: '',
  registrado_por: 'cap',
  creado: '2027-01-10T10:00:00Z',
}

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('Capacitación', () => {
  it('muestra resumen y oculta acciones de edición sin maneja_capacitacion', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      if (String(input).includes('/resumen/')) {
        return json({
          total: 1,
          vencidas: 0,
          por_vencer: 1,
          horas_anio: 8,
          empleados_anio: 1,
          por_tipo: { seguridad: 1 },
        })
      }
      return json({ count: 1, results: [REGISTRO] })
    })

    render(
      <MemoryRouter>
        <Avisos>
          <Capacitacion />
        </Avisos>
      </MemoryRouter>,
    )

    expect(await screen.findByText('Uso de extintores')).toBeInTheDocument()
    expect(screen.getByText('Por vencer')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Registrar capacitación' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Descargar Excel' })).not.toBeInTheDocument()
  })

  it('permite registrar capacitación usando /capacitacion/registros/personas/', async () => {
    perfil = {
      ...perfil,
      permisos: { ...NINGUNO, usa_capacitacion: true, maneja_capacitacion: true },
    } as unknown as Perfil
    const enviadas: unknown[] = []
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input)
      if (init?.method === 'POST') {
        enviadas.push({ url, body: JSON.parse(String(init.body)) })
        return json(REGISTRO, 201)
      }
      if (url.includes('/personas/')) {
        return json([{ id: 7, nombre: 'María Torres', expediente: 'E001' }])
      }
      if (url.includes('/resumen/')) {
        return json({
          total: 1,
          vencidas: 0,
          por_vencer: 1,
          horas_anio: 8,
          empleados_anio: 1,
          por_tipo: { seguridad: 1 },
        })
      }
      return json({ count: 1, results: [REGISTRO] })
    })

    render(
      <MemoryRouter>
        <Avisos>
          <Capacitacion />
        </Avisos>
      </MemoryRouter>,
    )

    fireEvent.click(await screen.findByRole('button', { name: 'Registrar capacitación' }))
    expect(await screen.findByRole('option', { name: 'María Torres (E001)' })).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Empleado / docente'), { target: { value: '7' } })
    fireEvent.change(screen.getByLabelText('Nombre del curso o certificación'), {
      target: { value: 'Soldadura básica' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))

    await waitFor(() =>
      expect(enviadas).toEqual([
        expect.objectContaining({
          url: expect.stringContaining('/capacitacion/registros/'),
          body: expect.objectContaining({ empleado: 7, nombre: 'Soldadura básica' }),
        }),
      ]),
    )
    expect(screen.getByRole('button', { name: 'Descargar Excel' })).toBeInTheDocument()
  })
})

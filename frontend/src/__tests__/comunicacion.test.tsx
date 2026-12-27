import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Perfil } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import { NINGUNO } from '../modulos'
import AvisosOficiales from '../pages/AvisosOficiales'
import Calendario from '../pages/Calendario'
import { comoCampo } from '../utils/fecha'

let perfil: Perfil = {
  username: 'com',
  es_admin: false,
  modulos: ['comunicacion'],
  permisos: { ...NINGUNO, usa_comunicacion: true, publica_comunicacion: false },
} as unknown as Perfil

vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))

function json(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('Calendario y avisos oficiales', () => {
  it('Calendario respeta permiso de publicación y permite agregar fechas', async () => {
    const enviadas: unknown[] = []
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      if (init?.method === 'POST') {
        enviadas.push({ url: String(input), body: JSON.parse(String(init.body)) })
        return json({ id: 2 }, 201)
      }
      return json({
        count: 1,
        results: [
          {
            id: 1,
            titulo: 'Día de la Constitución',
            categoria: 'inhabil',
            inicio: '2027-02-01',
            fin: '2027-02-01',
            descripcion: '',
            publico: 'todos',
            creado_por: 'admin',
            creado: '2027-01-01T10:00:00Z',
          },
        ],
      })
    })

    render(
      <MemoryRouter>
        <Avisos>
          <Calendario />
        </Avisos>
      </MemoryRouter>,
    )
    expect(await screen.findByText('Día de la Constitución')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Agregar fecha' })).not.toBeInTheDocument()
    cleanup()

    perfil = {
      ...perfil,
      permisos: { ...NINGUNO, usa_comunicacion: true, publica_comunicacion: true },
    } as unknown as Perfil
    render(
      <MemoryRouter>
        <Avisos>
          <Calendario />
        </Avisos>
      </MemoryRouter>,
    )
    fireEvent.click(await screen.findByRole('button', { name: 'Agregar fecha' }))
    fireEvent.change(await screen.findByLabelText('Título'), {
      target: { value: 'Junta de academia' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
    await waitFor(() =>
      expect(enviadas).toEqual([
        expect.objectContaining({
          url: expect.stringContaining('/comunicacion/eventos/'),
          body: expect.objectContaining({ titulo: 'Junta de academia' }),
        }),
      ]),
    )
  })

  it('Calendario empieza en hoy y deja ver todas las fechas', async () => {
    const pedidas: string[] = []
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      pedidas.push(String(input))
      return json({ count: 0, results: [] })
    })
    render(
      <MemoryRouter>
        <Avisos>
          <Calendario />
        </Avisos>
      </MemoryRouter>,
    )
    await screen.findByText('No hay fechas en esta vista.')
    expect(pedidas[0]).toContain(`desde=${comoCampo()}`)
    fireEvent.click(screen.getByRole('button', { name: 'Todas' }))
    await waitFor(() => expect(pedidas).toHaveLength(2))
    expect(pedidas[1]).not.toContain('desde=')
  })

  it('AvisosOficiales muestra avisos y botón de publicar solo con permiso', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      if (String(input).includes('/carreras/')) return json([])
      return json({
        count: 1,
        results: [
          {
            id: 1,
            titulo: 'Inscripciones abiertas',
            cuerpo: 'Revisar calendario.',
            prioridad: 'importante',
            desde: '2027-01-01',
            hasta: '2027-01-31',
            publico: 'alumnos',
            carrera: null,
            carrera_nombre: '',
            semestre: null,
            activo: true,
            creado_por: 'admin',
            creado: '2027-01-01T10:00:00Z',
          },
        ],
      })
    })

    render(
      <MemoryRouter>
        <Avisos>
          <AvisosOficiales />
        </Avisos>
      </MemoryRouter>,
    )
    expect(await screen.findByText('Inscripciones abiertas')).toBeInTheDocument()
    expect(screen.getByText('Importante')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Publicar aviso' }))
    // La carrera y el semestre son de los alumnos: si va para el personal, no se preguntan.
    expect(await screen.findByLabelText('Solo los alumnos de (opcional)')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('¿Para quién?'), { target: { value: 'personal' } })
    expect(screen.queryByLabelText('Solo los alumnos de (opcional)')).toBeNull()
  })
})

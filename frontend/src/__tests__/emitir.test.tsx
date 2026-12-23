import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import Emitir from '../pages/Emitir'

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ perfil: { username: 'sec1', es_admin: false } }),
}))

const tipos = [
  { id: 1, clave: '01', nombre: 'Constancia de Estudios', lleva_pago: true, campos: [] },
  {
    id: 2,
    clave: '02',
    nombre: 'Constancia de Terminación de Estudios',
    lleva_pago: true,
    campos: [],
  },
  { id: 3, clave: '04', nombre: 'Justificante de Faltas', lleva_pago: false, campos: [] },
]

const carreras = [
  {
    id: 1,
    nombre: 'Ingeniería Mecánica Eléctrica',
    siglas: 'IME',
    activa: true,
    planes: [{ clave: '966', duracion_semestres: 9, activo: true }],
  },
]

function json(cuerpo: unknown): Response {
  return new Response(JSON.stringify(cuerpo), { status: 200 })
}

function simular() {
  return vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
    const url = String(entrada)
    if (url.includes('/tipos/')) return Promise.resolve(json(tipos))
    if (url.includes('/carreras/')) return Promise.resolve(json(carreras))
    if (init?.method === 'POST') return Promise.resolve(json({ folio: 'SACAD-2026-00001' }))
    return Promise.resolve(json({}))
  })
}

async function abrirFormulario() {
  render(
    <MemoryRouter>
      <Emitir />
    </MemoryRouter>,
  )
  await screen.findByRole('option', { name: 'Constancia de Terminación de Estudios' })
  await screen.findByRole('option', { name: 'IME · Ingeniería Mecánica Eléctrica' })
}

beforeEach(() => {
  vi.spyOn(window, 'confirm').mockReturnValue(true)
})
afterEach(() => vi.restoreAllMocks())

describe('Emitir', () => {
  it('solo pide el estado de pago: nada de monto', async () => {
    simular()
    await abrirFormulario()
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '2' } })
    expect(screen.getByLabelText('Estado de pago')).toBeInTheDocument()
    expect(screen.queryByLabelText('Monto')).not.toBeInTheDocument()
    // «Sin costo» lo pone el sistema: no es una opción para elegir.
    expect(screen.queryByRole('option', { name: 'Sin costo' })).not.toBeInTheDocument()
  })

  it('el justificante de faltas no muestra el recuadro de pago', async () => {
    simular()
    await abrirFormulario()
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '2' } })
    expect(screen.getByText('Pago')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '3' } })
    expect(screen.queryByText('Pago')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Estado de pago')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Folio de recibo')).not.toBeInTheDocument()
  })

  it('el justificante de faltas se envía sin datos de pago', async () => {
    const fetchMock = simular()
    await abrirFormulario()
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '3' } })
    fireEvent.change(screen.getByLabelText('Matrícula'), { target: { value: '1234567' } })
    fireEvent.change(screen.getByLabelText('Nombre completo'), { target: { value: 'Juan Perez' } })
    fireEvent.change(screen.getByLabelText('Carrera'), {
      target: { value: 'Ingeniería Mecánica Eléctrica' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Generar documento' }))

    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(true),
    )
    const envio = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST')
    const cuerpo = JSON.parse(String(envio?.[1]?.body))
    expect(cuerpo.tipo).toBe(3)
    expect(cuerpo).not.toHaveProperty('estado_pago')
    expect(cuerpo).not.toHaveProperty('recibo')
  })

  it('envía el estado de pago y ningún monto', async () => {
    const fetchMock = simular()
    await abrirFormulario()
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '2' } })
    fireEvent.change(screen.getByLabelText('Matrícula'), { target: { value: '1234567' } })
    fireEvent.change(screen.getByLabelText('Nombre completo'), { target: { value: 'Juan Perez' } })
    fireEvent.change(screen.getByLabelText('Carrera'), {
      target: { value: 'Ingeniería Mecánica Eléctrica' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Generar documento' }))

    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(true),
    )
    const envio = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST')
    const cuerpo = JSON.parse(String(envio?.[1]?.body))
    expect(cuerpo.estado_pago).toBe('pendiente')
    expect(cuerpo).not.toHaveProperty('monto')
    expect(cuerpo.tipo).toBe(2)
  })
})

describe('Emitir: revisión antes de generar', () => {
  it('muestra los datos y no emite si la secretaria cancela', async () => {
    const confirmar = vi.spyOn(window, 'confirm').mockReturnValue(false)
    const fetchMock = simular()
    await abrirFormulario()
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '2' } })
    fireEvent.change(screen.getByLabelText('Matrícula'), { target: { value: '1234567' } })
    fireEvent.change(screen.getByLabelText('Nombre completo'), { target: { value: 'Juan Perez' } })
    fireEvent.change(screen.getByLabelText('Carrera'), {
      target: { value: 'Ingeniería Mecánica Eléctrica' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Generar documento' }))

    expect(confirmar).toHaveBeenCalledWith(
      expect.stringMatching(/Terminación de Estudios\nJuan Perez\nMatrícula: 1234567/),
    )
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)
  })
})

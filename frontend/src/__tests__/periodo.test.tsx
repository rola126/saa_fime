import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { valoresIniciales } from '../api/campos'
import type { CampoTipo } from '../api/types'
import CampoDinamico from '../components/CampoDinamico'
import Emitir from '../pages/Emitir'
import { periodoEscolar } from '../utils/periodo'

const perfil = vi.hoisted(() => ({ esAdmin: false }))

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ perfil: { username: 'u', es_admin: perfil.esAdmin } }),
}))

const periodo: CampoTipo = {
  clave: 'periodo',
  etiqueta: 'Periodo escolar (se calcula con la fecha de expedición)',
  tipo: 'periodo',
  opciones: [],
  requerido: true,
  valor_inicial: '',
}

beforeEach(() => {
  vi.spyOn(window, 'confirm').mockReturnValue(true)
})
afterEach(() => {
  vi.restoreAllMocks()
  vi.useRealTimers()
  perfil.esAdmin = false
})

describe('periodoEscolar', () => {
  it('de enero a junio es enero – junio del año', () => {
    for (const dia of ['2026-01-01', '2026-03-15', '2026-06-30']) {
      expect(periodoEscolar(dia)).toBe('Enero – junio 2026')
    }
  })

  it('de agosto a diciembre es agosto – diciembre del año', () => {
    for (const dia of ['2026-08-01', '2026-10-09', '2026-12-31']) {
      expect(periodoEscolar(dia)).toBe('Agosto – diciembre 2026')
    }
  })

  it('julio, de vacaciones, cuenta con el semestre que terminó', () => {
    expect(periodoEscolar('2026-07-01')).toBe('Enero – junio 2026')
    expect(periodoEscolar('2026-07-31')).toBe('Enero – junio 2026')
  })

  it('usa el año de la fecha y no inventa nada con una fecha incompleta', () => {
    expect(periodoEscolar('2025-12-31')).toBe('Agosto – diciembre 2025')
    expect(periodoEscolar('')).toBe('')
    expect(periodoEscolar('2026')).toBe('')
  })
})

describe('campo de periodo escolar', () => {
  it('se muestra calculado con la fecha y no se puede escribir', () => {
    render(
      <CampoDinamico
        campo={periodo}
        valor=""
        duracion={undefined}
        fecha="2026-03-10"
        onChange={() => {}}
      />,
    )
    expect(screen.getByText('Enero – junio 2026')).toBeInTheDocument()
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
    expect(screen.queryByRole('combobox')).not.toBeInTheDocument()
  })

  it('cambia si cambia la fecha de expedición', () => {
    const { rerender } = render(
      <CampoDinamico
        campo={periodo}
        valor=""
        duracion={undefined}
        fecha="2026-03-10"
        onChange={() => {}}
      />,
    )
    rerender(
      <CampoDinamico
        campo={periodo}
        valor=""
        duracion={undefined}
        fecha="2026-09-10"
        onChange={() => {}}
      />,
    )
    expect(screen.getByText('Agosto – diciembre 2026')).toBeInTheDocument()
  })

  it('no entra a los valores con que arranca el formulario', () => {
    expect(valoresIniciales([{ ...periodo, valor_inicial: 'Agosto 2020' }])).toEqual({})
  })
})

describe('Emitir con periodo escolar', () => {
  const tipos = [
    {
      id: 1,
      clave: '01',
      nombre: 'Constancia de Estudios',
      lleva_pago: true,
      campos: [periodo],
    },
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
  const json = (cuerpo: unknown) => new Response(JSON.stringify(cuerpo), { status: 200 })

  function simular() {
    return vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
      const url = String(entrada)
      if (url.includes('/tipos/')) return Promise.resolve(json(tipos))
      if (url.includes('/carreras/')) return Promise.resolve(json(carreras))
      if (init?.method === 'POST') return Promise.resolve(json({ folio: 'SACAD-2026-00001' }))
      return Promise.resolve(json({}))
    })
  }

  async function abrir() {
    render(
      <MemoryRouter>
        <Emitir />
      </MemoryRouter>,
    )
    await screen.findByRole('option', { name: 'Constancia de Estudios' })
    await screen.findByRole('option', { name: 'IME · Ingeniería Mecánica Eléctrica' })
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '1' } })
  }

  it('muestra el periodo de hoy, sin pedirlo', async () => {
    // Solo se finge la fecha: los temporizadores reales siguen sirviendo a findBy…
    vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 9, 5, 10, 0) })
    simular()
    await abrir()
    expect(screen.getByText('Agosto – diciembre 2026')).toBeInTheDocument()
  })

  it('no manda el periodo: lo pone el servidor', async () => {
    vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 2, 5, 10, 0) })
    const fetchMock = simular()
    await abrir()
    expect(screen.getByText('Enero – junio 2026')).toBeInTheDocument()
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
    expect(cuerpo.campos).not.toHaveProperty('periodo')
  })

  it('si el administrador cambia la fecha de expedición, el periodo la sigue', async () => {
    perfil.esAdmin = true
    vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 9, 5, 10, 0) })
    simular()
    await abrir()
    expect(screen.getByText('Agosto – diciembre 2026')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText(/Fecha de expedición/), {
      target: { value: '2026-02-03' },
    })
    expect(screen.getByText('Enero – junio 2026')).toBeInTheDocument()
  })
})

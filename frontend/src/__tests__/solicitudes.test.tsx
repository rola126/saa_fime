import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { SolicitudEnLinea } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import Solicitudes from '../pages/Solicitudes'

let modulos: string[]
vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ perfil: { username: 'sec', es_admin: false, modulos } }),
}))

const SOLICITUD: SolicitudEnLinea = {
  id: 7,
  alumno: { matricula: '25059812', nombre: 'ANA PEÑA RUIZ' },
  tipo: 'Constancia de Estudios',
  creada: new Date().toISOString(),
  situacion: 'pedida',
  detalles: [{ etiqueta: 'Motivo', valor: 'Beca' }],
  documento: null,
  rechazo: '',
  atendida: null,
  atendida_por: null,
}

function abrir(ruta: string, solicitud = SOLICITUD) {
  const enviadas: { ruta: string; cuerpo: unknown }[] = []
  vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
    const url = String(entrada).replace('/api', '')
    let cuerpo: object = solicitud
    if (init?.method === 'POST')
      enviadas.push({ ruta: url, cuerpo: JSON.parse(init.body as string) })
    if (url.includes('?')) cuerpo = { count: 1, results: [solicitud] }
    if (url === '/solicitudes/codigos/hojas/' && init?.method !== 'POST')
      cuerpo = [
        { carrera: 'CARRERA A', alumnos: 340, faltan: 312, con_codigo: 280 },
        { carrera: 'CARRERA B', alumnos: 90, faltan: 90, con_codigo: 0 },
        { carrera: 'CARRERA C', alumnos: 5, faltan: 0, con_codigo: 0 },
      ]
    if (url === '/solicitudes/codigos/') cuerpo = { nombre: 'ANA PEÑA RUIZ', clave: '12345678' }
    return Promise.resolve(new Response(JSON.stringify(cuerpo)))
  })
  render(
    <MemoryRouter initialEntries={[ruta]}>
      <Avisos>
        <Routes>
          <Route path="/solicitudes/:id?" element={<Solicitudes />} />
        </Routes>
      </Avisos>
    </MemoryRouter>,
  )
  return enviadas
}

afterEach(() => vi.restoreAllMocks())

describe('Quien atiende lo que piden los alumnos', () => {
  it('ve lo que pidió, y lo hace o lo rechaza con su motivo', async () => {
    modulos = ['solicitudes', 'tramites']
    const enviadas = abrir('/solicitudes/7')
    const panel = within(await screen.findByRole('dialog', { name: 'ANA PEÑA RUIZ' }))
    expect(panel.getByText('Beca')).toBeInTheDocument()
    expect(panel.getByRole('link', { name: 'Hacer el documento' })).toHaveAttribute(
      'href',
      '/emitir?solicitud=7',
    )
    fireEvent.change(panel.getByLabelText('Si no se puede hacer, ¿por qué?'), {
      target: { value: 'Falta tu credencial.' },
    })
    fireEvent.click(panel.getByRole('button', { name: 'Rechazarla' }))
    expect(await screen.findByText(/Se le avisa a ANA/)).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(enviadas).toEqual([
      { ruta: '/solicitudes/7/rechazar/', cuerpo: { motivo: 'Falta tu credencial.' } },
    ])
  })

  it('sin Trámites no ofrece hacerlo', async () => {
    modulos = ['solicitudes']
    abrir('/solicitudes/7')
    expect(await screen.findByText(/necesitas entrar a Trámites/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Hacer el documento' })).toBeNull()
  })

  it('ya hecho se abre su documento y no se rechaza', async () => {
    modulos = ['solicitudes', 'tramites']
    const hecha = { ...SOLICITUD, documento: 'CE-1', atendida_por: 'sec' }
    abrir('/solicitudes/7', { ...hecha, situacion: 'por_pagar' })
    expect(await screen.findByRole('link', { name: 'Abrir el documento' })).toHaveAttribute(
      'href',
      '/documento/CE-1',
    )
    expect(screen.queryByRole('button', { name: 'Rechazarla' })).toBeNull()
  })

  it('saca las hojas de una carrera y avisa si los papelitos de antes dejan de servir', async () => {
    modulos = ['solicitudes']
    vi.spyOn(window, 'open').mockReturnValue(null)
    const crear = vi.fn(() => '#hoja')
    Object.assign(URL, { createObjectURL: crear, revokeObjectURL: vi.fn() })
    const enviadas = abrir('/solicitudes/hojas')
    const carrera = await screen.findByLabelText('Carrera')
    const boton = screen.getByRole('button', { name: 'Sacar las hojas' })
    expect(boton).toBeDisabled()
    expect(screen.getByRole('option', { name: 'CARRERA C: faltan 0 de 5' })).toBeDisabled()
    fireEvent.change(carrera, { target: { value: 'CARRERA B' } })
    expect(screen.queryByText(/deja de servir/)).toBeNull()
    fireEvent.change(carrera, { target: { value: 'CARRERA A' } })
    expect(screen.getByText(/Ya hay 280 con un código/)).toBeInTheDocument()
    fireEvent.click(boton)
    await waitFor(() => expect(crear).toHaveBeenCalled())
    expect(enviadas).toEqual([
      { ruta: '/solicitudes/codigos/hojas/', cuerpo: { carrera: 'CARRERA A' } },
    ])
  })

  it('en ventanilla le da su código para entrar', async () => {
    modulos = ['solicitudes']
    const enviadas = abrir('/solicitudes/codigo')
    fireEvent.change(await screen.findByLabelText('Matrícula'), { target: { value: '25059812' } })
    fireEvent.click(screen.getByRole('button', { name: 'Ver su código' }))
    expect(await screen.findByText('1234 5678')).toBeInTheDocument()
    expect(enviadas).toEqual([{ ruta: '/solicitudes/codigos/', cuerpo: { matricula: '25059812' } }])
  })
})

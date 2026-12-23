import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import Avisos from '../components/administracion/Avisos'
import Emitir from '../pages/Emitir'
import Vacaciones from '../pages/administracion/Vacaciones'

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ perfil: { username: 'sec1', es_admin: false } }),
}))

const json = (cuerpo: unknown, status = 200) => new Response(JSON.stringify(cuerpo), { status })

const tipos = [
  {
    id: 1,
    clave: '01',
    nombre: 'Constancia de Estudios',
    lleva_pago: false,
    acepta_planes_inactivos: false,
    campos: [
      {
        clave: 'periodos_vacacionales',
        etiqueta: 'Periodo vacacional',
        tipo: 'vacaciones',
        opciones: [],
        requerido: false,
        valor_inicial: '',
      },
    ],
  },
]
const carreras = [
  {
    id: 1,
    nombre: 'IMTC',
    siglas: 'IMTC',
    activa: true,
    planes: [{ clave: 'A34', duracion_semestres: 9, activo: true }],
  },
]
const registrado = {
  matricula: '1234567',
  nombre: 'ANA LOPEZ',
  carrera: 'IMTC',
  plan: 'A34',
  estado: 'activo',
  semestre: null,
  situacion: '',
}
const periodo = {
  id: 7,
  inicio: '2099-12-20',
  fin: '2100-01-04',
  validado: false,
  texto: 'del 20 de diciembre de 2099 al 4 de enero de 2100',
}

function simular() {
  return vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
    const ruta = String(entrada).replace(/^\/api/, '')
    if (init?.method === 'DELETE') return Promise.resolve(new Response(null, { status: 204 }))
    if (ruta.startsWith('/tipos/')) return Promise.resolve(json(tipos))
    if (ruta.startsWith('/carreras/')) return Promise.resolve(json(carreras))
    if (ruta.startsWith('/alumnos/1234567')) return Promise.resolve(json(registrado))
    if (ruta.startsWith('/alumnos/')) return Promise.resolve(json({}, 404))
    if (ruta.startsWith('/vacaciones/')) return Promise.resolve(json({ texto: periodo.texto }))
    if (ruta.startsWith('/gestion/vacaciones/')) return Promise.resolve(json([periodo]))
    if (init?.method === 'POST') return Promise.resolve(json({ folio: 'SACAD-2026-00001' }))
    return Promise.resolve(json({ cargado: false }))
  })
}

function escribirMatricula(valor: string) {
  const campo = screen.getByLabelText('Matrícula')
  fireEvent.change(campo, { target: { value: valor } })
  fireEvent.blur(campo)
}

beforeEach(() => {
  vi.spyOn(window, 'confirm').mockReturnValue(true)
})
afterEach(() => vi.restoreAllMocks())

describe('Datos registrados al emitir', () => {
  it('se muestran sin poderse editar, se sueltan con otra matrícula y son los que se envían', async () => {
    const fetchMock = simular()
    render(
      <MemoryRouter>
        <Emitir />
      </MemoryRouter>,
    )
    await screen.findByRole('option', { name: 'Constancia de Estudios' })
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '1' } })
    fireEvent.change(screen.getByLabelText('Nombre completo'), { target: { value: 'Otro' } })

    escribirMatricula('1234567')
    const nombre = screen.getByLabelText('Nombre completo')
    await waitFor(() => expect(nombre).toHaveValue('ANA LOPEZ'))
    expect(nombre).toHaveAttribute('readonly')
    expect(screen.getByLabelText('Carrera')).toBeDisabled()
    expect(screen.getByLabelText('Plan de estudios')).toBeDisabled()
    expect(await screen.findByText(periodo.texto)).toBeInTheDocument()

    escribirMatricula('7654321')
    expect(nombre).toHaveValue('Otro')
    expect(nombre).not.toHaveAttribute('readonly')
    expect(screen.getByLabelText('Carrera')).toBeEnabled()

    escribirMatricula('1234567')
    await waitFor(() => expect(nombre).toHaveValue('ANA LOPEZ'))
    fireEvent.click(screen.getByRole('button', { name: 'Generar documento' }))
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(true),
    )
    const envio = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST')
    expect(JSON.parse(String(envio?.[1]?.body)).alumno).toEqual({
      matricula: '1234567',
      nombre: 'ANA LOPEZ',
      carrera: 'IMTC',
      plan: 'A34',
    })
  })
})

describe('Vacaciones', () => {
  it('el administrador valida y borra un periodo', async () => {
    const fetchMock = simular()
    render(
      <Avisos>
        <Vacaciones />
      </Avisos>,
    )
    const fila = within((await screen.findByText(periodo.texto)).closest('li')!)
    expect(fila.getByText('Por validar · Agosto – diciembre 2099')).toBeInTheDocument()
    fireEvent.click(fila.getByRole('button', { name: 'Validar' }))
    fireEvent.click(fila.getByRole('button', { name: 'Borrar' }))
    await waitFor(() => {
      const hechas = fetchMock.mock.calls.map(([ruta, init]) => [
        init?.method,
        String(ruta),
        init?.body,
      ])
      expect(hechas).toContainEqual(['PATCH', '/api/gestion/vacaciones/7/', '{"validado":true}'])
      expect(hechas).toContainEqual(['DELETE', '/api/gestion/vacaciones/7/', undefined])
    })
  })
})

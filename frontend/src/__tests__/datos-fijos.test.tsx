import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import Avisos from '../components/administracion/Avisos'
import Emitir from '../pages/Emitir'
import Empleados from '../pages/administracion/Empleados'
import Puestos from '../pages/administracion/Puestos'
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
    para: 'activo',
    sin_adeudos: false,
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
  recientes: [],
  cuotas: [],
  debe: [],
  cuenta_revisada: false,
}
const periodo = {
  id: 7,
  inicio: '2099-12-20',
  fin: '2100-01-04',
  validado: false,
  texto: 'del 20 de diciembre de 2099 al 4 de enero de 2100',
}

const puestos = [
  { id: 1, cargo: 'Director', nombre: 'Dr. Uno', es_director: true },
  { id: 2, cargo: 'Control Escolar', nombre: '', es_director: false },
]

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
    if (ruta === '/gestion/puestos/' && !init?.method) return Promise.resolve(json(puestos))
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
    fireEvent.click(screen.getByRole('button', { name: 'Revisar la hoja' }))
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

describe('Puestos y firmas', () => {
  it('el administrador cambia un nombre y agrega un puesto; el Director no se borra', async () => {
    const fetchMock = simular()
    render(
      <Avisos>
        <Puestos />
      </Avisos>,
    )
    const director = within(await screen.findByRole('form', { name: 'Director' }))
    expect(director.queryByRole('button', { name: 'Borrar' })).not.toBeInTheDocument()
    expect(director.getByRole('button', { name: 'Guardar' })).toBeDisabled()
    fireEvent.change(director.getByLabelText('Nombre'), { target: { value: 'Dra. Dos' } })
    fireEvent.click(director.getByRole('button', { name: 'Guardar' }))

    const nuevo = within(screen.getByRole('form', { name: 'Agregar puesto' }))
    fireEvent.change(nuevo.getByLabelText('Puesto'), { target: { value: 'Secretario' } })
    fireEvent.click(nuevo.getByRole('button', { name: 'Agregar puesto' }))

    await waitFor(() => {
      const hechas = fetchMock.mock.calls.map(([ruta, init]) => [
        init?.method,
        String(ruta),
        init?.body,
      ])
      expect(hechas).toContainEqual([
        'PATCH',
        '/api/gestion/puestos/1/',
        '{"cargo":"Director","nombre":"Dra. Dos"}',
      ])
      expect(hechas).toContainEqual([
        'POST',
        '/api/gestion/puestos/',
        '{"cargo":"Secretario","nombre":""}',
      ])
    })
  })
})

describe('Empleados', () => {
  it('sube el machote lleno y muestra qué fila está mal', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation((_, init) =>
      Promise.resolve(
        init?.method === 'POST'
          ? new Response(JSON.stringify({ archivo: ['Fila 3: falta el nombre.'] }), {
              status: 400,
            })
          : json({ count: 0, results: [] }),
      ),
    )
    render(
      <Avisos>
        <Empleados />
      </Avisos>,
    )
    expect(await screen.findByText('Sin empleados.')).toBeInTheDocument()
    const archivo = new File(['x'], 'machote.xlsx')
    fireEvent.change(screen.getByLabelText('Machote lleno'), { target: { files: [archivo] } })
    fireEvent.click(screen.getByRole('button', { name: 'Cargar empleados' }))
    expect(await screen.findByText('Fila 3: falta el nombre.')).toBeInTheDocument()
    const subida = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST')
    expect(String(subida?.[0])).toBe('/api/gestion/empleados/importar/')
    const enviado = subida?.[1]?.body as FormData | undefined
    expect(enviado?.get('archivo')).toBe(archivo)
  })
})

describe('Constancia laboral', () => {
  it('se pide por expediente, sin datos de alumno', async () => {
    const enviados: unknown[] = []
    vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
      const ruta = String(entrada).replace(/^\/api/, '')
      if (ruta === '/tipos/')
        return Promise.resolve(
          json([
            {
              id: 9,
              nombre: 'Constancia Laboral',
              para_empleados: true,
              lleva_pago: false,
              campos: [
                { clave: 'fecha_inicio', etiqueta: 'Primer día', tipo: 'fecha', opciones: [] },
              ],
            },
          ]),
        )
      if (ruta === '/empleados/00123/')
        return Promise.resolve(json({ nombre: 'ANA PRUEBA', puesto: 'Docente' }))
      if (init?.method === 'POST') {
        enviados.push(JSON.parse(String(init.body)))
        return Promise.resolve(new Response('{}', { status: 400 }))
      }
      return Promise.resolve(json(ruta === '/padron/' ? null : []))
    })
    render(
      <MemoryRouter>
        <Avisos>
          <Emitir />
        </Avisos>
      </MemoryRouter>,
    )
    await screen.findByRole('option', { name: 'Constancia Laboral' })
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '9' } })
    expect(screen.queryByLabelText('Matrícula')).not.toBeInTheDocument()
    const expediente = screen.getByLabelText('Expediente')
    fireEvent.change(expediente, { target: { value: '00123' } })
    fireEvent.blur(expediente)
    expect(await screen.findByDisplayValue('ANA PRUEBA — Docente')).toBeInTheDocument()
    // En documentos de empleados las fechas pueden ser futuras.
    expect(screen.getByLabelText(/^Primer día/)).not.toHaveAttribute('max')
    fireEvent.click(screen.getByRole('button', { name: 'Revisar la hoja' }))
    await waitFor(() => expect(enviados).toEqual([{ expediente: '00123', tipo: 9, campos: {} }]))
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

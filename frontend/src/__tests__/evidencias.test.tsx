import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import type { EvidenciasDeTodos, ExpedienteDePtc, RequisitoDePtc } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import Evidencias from '../pages/Evidencias'
import MisEvidencias from '../pages/MisEvidencias'

const pide = (que: string, estado: RequisitoDePtc['estado'], tipos: string[]): RequisitoDePtc => ({
  que,
  nota: '',
  tipos,
  cuantas: 1,
  lleva: estado === 'listo' ? 1 : 0,
  estado,
})
const ANA: ExpedienteDePtc = {
  id: 1,
  nombre: 'ANA PRUEBA',
  evidencias: [
    { id: 5, tipo: 'articulo', nombre: 'Un artículo', fecha: '2026-05-01', termino: null, de: '' },
    {
      id: null,
      tipo: 'curso',
      nombre: 'Didáctica',
      fecha: '2026-02-01',
      termino: null,
      de: 'Capacitación',
    },
  ],
  convocatorias: [
    {
      clave: 'perfil',
      nombre: 'Perfil Deseable',
      anio: 2027,
      cuando: 'Suele abrir en marzo.',
      pagina: 'https://ejemplo.mx/',
      ademas: '',
      faltan: 1,
      requisitos: [
        pide('Un producto', 'listo', ['articulo']),
        pide('Actividades con alumnos', 'falta', ['tesis', 'tutoria']),
        pide('Horas de este año', 'espera', ['horas']),
      ],
    },
  ],
  areas: [
    { nombre: 'Docencia', tipos: [{ clave: 'curso', texto: 'Curso', dura: false }] },
    { nombre: 'Producción', tipos: [{ clave: 'articulo', texto: 'Artículo', dura: false }] },
    {
      nombre: 'Alumnos',
      tipos: [
        { clave: 'tesis', texto: 'Dirección de tesis', dura: true },
        { clave: 'tutoria', texto: 'Tutoría', dura: true },
      ],
    },
  ],
}
const TODOS: EvidenciasDeTodos = {
  convocatorias: [
    {
      clave: 'perfil',
      nombre: 'Perfil Deseable',
      anio: 2027,
      cuando: '',
      requisitos: [
        { que: 'Un producto', nota: '', suma: false, sin_el: [] },
        {
          que: 'Actividades con alumnos',
          nota: '',
          suma: false,
          sin_el: [{ id: 1, nombre: 'ANA PRUEBA', lleva: 1, cuantas: 2 }],
        },
      ],
    },
  ],
  ptc: [
    { id: 1, nombre: 'ANA PRUEBA', evidencias: 2, faltan: { perfil: 1 } },
    { id: 2, nombre: 'BETO PRUEBA', evidencias: 1, faltan: { perfil: 0 } },
  ],
}
const QUIENES = [
  { id: 1, nombre: 'ANA PRUEBA', puesto: 'Docente', ptc: true },
  { id: 3, nombre: 'CARLOS PRUEBA', puesto: 'Docente', ptc: false },
]

let respuestas: Record<string, unknown>
beforeEach(() => {
  respuestas = {
    '/evidencias/mio/': ANA,
    '/evidencias/mio/?empleado=1': ANA,
    '/evidencias/todos/': TODOS,
    '/evidencias/ptc/': QUIENES,
  }
  vi.spyOn(api, 'get').mockImplementation((ruta) => Promise.resolve(respuestas[ruta] as never))
})
afterEach(() => vi.restoreAllMocks())

const abrir = (ruta: string) =>
  act(async () => {
    render(
      <MemoryRouter initialEntries={[ruta]}>
        <Avisos>
          <Routes>
            <Route path="/mis-evidencias" element={<MisEvidencias />} />
            <Route path="/evidencias" element={<Evidencias />} />
            <Route path="/evidencias/:id" element={<MisEvidencias />} />
          </Routes>
        </Avisos>
      </MemoryRouter>,
    )
  })

it('le dice qué le falta y desde ahí sube lo que sirve para eso', async () => {
  const subir = vi.spyOn(api, 'postForm').mockResolvedValue({})
  await abrir('/mis-evidencias')
  expect(screen.getByText('Falta 1')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Agregar: Un producto' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Agregar: Horas de este año' })).toBeNull()

  fireEvent.click(screen.getByRole('button', { name: 'Agregar: Actividades con alumnos' }))
  const forma = within(screen.getByRole('dialog'))
  const tipos = within(forma.getByLabelText('Qué es')).getAllByRole('option')
  expect(tipos.map((o) => o.textContent)).toEqual(['Elige', 'Dirección de tesis', 'Tutoría'])
  expect(forma.queryByLabelText(/Cuándo terminó/)).toBeNull()
  fireEvent.change(forma.getByLabelText('Qué es'), { target: { value: 'tesis' } })
  fireEvent.change(forma.getByLabelText('Nombre'), { target: { value: 'Una tesis' } })
  fireEvent.change(forma.getByLabelText('Cuándo empezó'), { target: { value: '2026-01-10' } })
  const pdf = new File(['%PDF-'], 'tesis.pdf', { type: 'application/pdf' })
  fireEvent.change(forma.getByLabelText(/Su PDF/), { target: { files: [pdf] } })
  await act(async () => {
    fireEvent.submit(forma.getByLabelText('Nombre').closest('form')!)
  })
  const cuerpo = subir.mock.calls[0][1] as FormData
  expect(subir.mock.calls[0][0]).toBe('/evidencias/mio/')
  expect([cuerpo.get('tipo'), cuerpo.get('fecha'), cuerpo.get('termino')]).toEqual([
    'tesis',
    '2026-01-10',
    null,
  ])
  expect(screen.getByText('Se guardó tu evidencia.')).toBeTruthy()
})

it('lo que salió de otra parte no se cambia ni se quita aquí', async () => {
  await abrir('/mis-evidencias')
  expect(screen.getByText('Salió solo de Capacitación.')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Quitar Un artículo' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Quitar Didáctica' })).toBeNull()
})

it('a quien no está en la lista de PTC le dice con quién ir', async () => {
  respuestas['/evidencias/mio/'] = { id: null }
  await abrir('/mis-evidencias')
  expect(screen.getByText(/tu cuenta no está en la lista/)).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Agregar evidencia' })).toBeNull()
})

it('Vinculación ve a quién le falta cada cosa, y lo de cada uno sin cambiarlo', async () => {
  await abrir('/evidencias')
  expect(screen.queryByText('Un producto')).toBeNull()
  expect(screen.getByText('Falta a 1')).toBeTruthy()
  expect(screen.getByText(/lleva 1 de 2/)).toBeTruthy()
  expect(screen.getByText('Completo')).toBeTruthy()

  await act(async () => {
    fireEvent.click(screen.getAllByRole('link', { name: 'ANA PRUEBA' })[0])
  })
  expect(screen.getByRole('heading', { name: 'ANA PRUEBA' })).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Abrir Un artículo' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: /Agregar|Quitar|Cambiar/ })).toBeNull()
})

it('Vinculación marca quiénes son PTC', async () => {
  const poner = vi
    .spyOn(api, 'post')
    .mockResolvedValue([QUIENES[0], { ...QUIENES[1], ptc: true }] as never)
  await abrir('/evidencias')
  await act(async () => {
    fireEvent.click(screen.getByRole('checkbox', { name: /CARLOS PRUEBA/ }))
  })
  expect(poner).toHaveBeenCalledWith('/evidencias/ptc/', { empleado: 3, va: true })
  expect((screen.getByRole('checkbox', { name: /CARLOS/ }) as HTMLInputElement).checked).toBe(true)
})

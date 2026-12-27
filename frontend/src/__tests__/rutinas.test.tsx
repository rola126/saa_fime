import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { abrirArchivo } from '../api/pdf'
import type { Perfil, RutinaDetalle } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import Rutinas from '../pages/Rutinas'

vi.mock('../api/pdf', async () => {
  const real = await vi.importActual<typeof import('../api/pdf')>('../api/pdf')
  return { ...real, abrirArchivo: vi.fn().mockResolvedValue(undefined) }
})

let perfil: Partial<Perfil>
vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))

const TORNO: RutinaDetalle = {
  id: 4,
  titulo: 'Cuidar la máquina',
  lugar: 'Taller de máquinas',
  equipo: 7,
  equipo_nombre: 'Torno',
  categoria: 'laboratorio',
  puntos: 'Limpia\nGuarda puesta\nSin fugas',
  cada: 7,
  cada_texto: 'Cada semana',
  toca: '2026-01-05',
  quien: 3,
  quien_nombre: 'Laura',
  activa: true,
  fallas: [{ punto: 'Sin fugas', folio: 'M-0012' }],
  revisiones: [
    {
      id: 1,
      tocaba: '2025-12-29',
      fecha: '2025-12-30T16:00:00Z',
      usuario: 'Laura',
      mal: 'Sin fugas',
      nota: '',
    },
  ],
}
const RESUMEN = [{ lugar: 'Taller de máquinas', total: 4, atrasadas: 1, a_tiempo: 75 }]
const permisos = (mantenimiento: boolean) =>
  ({ es_admin: false, permisos: { mantenimiento } }) as Partial<Perfil>

let pedidas: { ruta: string; cuerpo?: unknown }[]

function abrir(ruta: string) {
  pedidas = []
  vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
    const url = String(entrada)
    pedidas.push({ ruta: url, cuerpo: init?.body && JSON.parse(String(init.body)) })
    const datos = url.includes('resumen')
      ? RESUMEN
      : url.includes('personas')
        ? [{ id: 3, nombre: 'Laura' }]
        : url.includes('hacer')
          ? { ...TORNO, toca: '2026-01-12', reportadas: ['M-0013'] }
          : url.includes('/rutinas/4/')
            ? TORNO
            : { count: 1, results: [TORNO] }
    return Promise.resolve(new Response(JSON.stringify(datos)))
  })
  render(
    <Avisos>
      <MemoryRouter initialEntries={[ruta]}>
        <Routes>
          <Route path="rutinas/:id?" element={<Rutinas />} />
        </Routes>
      </MemoryRouter>
    </Avisos>,
  )
}
const enviado = () => pedidas.find((p) => p.cuerpo)

beforeEach(() => {
  perfil = permisos(true)
})
afterEach(() => vi.restoreAllMocks())

it('abre con lo que falta hacer y dice qué tanto se hace a tiempo en cada lugar', async () => {
  abrir('/rutinas')
  const lugar = await screen.findByRole('button', { name: 'Taller de máquinas' })
  expect(within(lugar.closest('tr') as HTMLElement).getByText('75 %')).toBeInTheDocument()
  expect(await screen.findByText('Atrasada')).toBeInTheDocument()
  expect(pedidas[0].ruta).toContain('estado=tocan')
  fireEvent.click(lugar)
  expect(pedidas.at(-1)?.ruta).toContain('lugar=Taller+de+m%C3%A1quinas')
})

it('quien la hace marca cada punto, y de lo que está mal dice qué tiene', async () => {
  perfil = permisos(false)
  abrir('/rutinas/4')
  const forma = await screen.findByRole('form', { name: 'Hacerla' })
  expect(pedidas.some((p) => p.ruta.includes('resumen'))).toBe(false)
  expect(screen.queryByRole('button', { name: 'Editar' })).not.toBeInTheDocument()
  expect(screen.getByText(/Tocaba el 29 dic 2025/)).toBeInTheDocument()

  const punto = (nombre: string) => within(within(forma).getByRole('radiogroup', { name: nombre }))
  expect(punto('Limpia').getByLabelText('Bien')).toBeRequired()
  fireEvent.click(punto('Limpia').getByLabelText('Bien'))
  fireEvent.click(punto('Guarda puesta').getByLabelText('Mal'))
  fireEvent.change(punto('Guarda puesta').getByLabelText('¿Qué tiene?'), {
    target: { value: 'Falta la guarda' },
  })
  fireEvent.click(punto('Guarda puesta').getByLabelText('Es urgente'))
  // Lo que ya está reportado no se vuelve a escribir.
  fireEvent.click(punto('Sin fugas').getByLabelText('Mal'))
  expect(punto('Sin fugas').getByText('Ya está reportado: M-0012.')).toBeInTheDocument()
  expect(punto('Sin fugas').queryByLabelText('¿Qué tiene?')).not.toBeInTheDocument()

  fireEvent.click(within(forma).getByRole('button', { name: 'Quedó hecha' }))
  await screen.findByText('Quedó hecha. Vuelve a tocar el 12 ene 2026. Se reportó: M-0013.')
  expect(enviado()).toEqual({
    ruta: '/api/mantenimiento/rutinas/4/hacer/',
    cuerpo: {
      toca: '2026-01-05',
      mal: [
        { punto: 'Guarda puesta', falla: 'Falta la guarda', urgente: true },
        { punto: 'Sin fugas', falla: '', urgente: false },
      ],
      nota: '',
    },
  })
})

it('se programa a partir de una propuesta y se le encarga a alguien', async () => {
  abrir('/rutinas/nueva')
  const forma = await screen.findByRole('form', { name: 'Programar una rutina' })
  await within(forma).findByRole('option', { name: 'Laura' })
  const poner = (campo: string | RegExp, value: string) =>
    fireEvent.change(within(forma).getByLabelText(campo), { target: { value } })
  poner('Empezar con', '1')
  expect(within(forma).getByLabelText('¿Qué se hace?')).toHaveValue('Dejar en orden el taller (5S)')
  poner('¿Dónde?', 'Laboratorio 1')
  poner('Quién la hace', '3')
  fireEvent.click(within(forma).getByRole('button', { name: 'Guardar' }))
  await screen.findByText('Se guardó «Dejar en orden el taller (5S)».')
  expect(enviado()).toMatchObject({
    ruta: '/api/mantenimiento/rutinas/',
    cuerpo: { lugar: 'Laboratorio 1', categoria: 'laboratorio', cada: '7', quien: '3' },
  })
})
it('descarga la hoja imprimible de revisión TPM', async () => {
  abrir('/rutinas/4')
  fireEvent.click(await screen.findByRole('button', { name: 'Hoja para taller' }))
  expect(abrirArchivo).toHaveBeenCalledWith('/mantenimiento/rutinas/4/hoja/')
})

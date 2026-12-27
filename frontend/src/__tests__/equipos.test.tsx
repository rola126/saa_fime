import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { abrirArchivo } from '../api/pdf'
import type { EquipoDetalle, Perfil } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import Equipos from '../pages/Equipos'
import Mantenimiento from '../pages/Mantenimiento'

vi.mock('../api/pdf', async () => {
  const real = await vi.importActual<typeof import('../api/pdf')>('../api/pdf')
  return { ...real, abrirArchivo: vi.fn().mockResolvedValue(undefined) }
})

let perfil: Partial<Perfil>
vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))

const TORNO: EquipoDetalle = {
  id: 7,
  nombre: 'Torno',
  lugar: 'Taller de máquinas',
  numero: 'UA-100',
  marca: '',
  materias: 'Manufactura',
  por_reparar: true,
  gastado: '450.50',
  baja: null,
  motivo_baja: '',
  fallas: [],
}
const RESUMEN = [{ lugar: 'Taller de máquinas', total: 4, por_reparar: 1, gastado: '450.50' }]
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
      : url.includes('/equipos/7/')
        ? TORNO
        : { count: 1, results: url.includes('equipos') ? [TORNO] : [], folio: 'M-0009' }
    return Promise.resolve(new Response(JSON.stringify(datos)))
  })
  render(
    <Avisos>
      <MemoryRouter initialEntries={[ruta]}>
        <Routes>
          <Route path="equipos/:id?" element={<Equipos />} />
          <Route path="mantenimiento/:id?" element={<Mantenimiento />} />
        </Routes>
      </MemoryRouter>
    </Avisos>,
  )
}
const enviado = () => pedidas.find((p) => p.cuerpo)
const escribir = (campo: RegExp, value: string) =>
  fireEvent.change(screen.getByLabelText(campo), { target: { value } })

beforeEach(() => {
  perfil = permisos(true)
})
afterEach(() => vi.restoreAllMocks())

it('dice cuánto hay en cada taller y tocar uno deja solo lo suyo', async () => {
  abrir('/equipos')
  const taller = await screen.findByRole('button', { name: 'Taller de máquinas' })
  const fila = taller.closest('tr') as HTMLElement
  expect(within(fila).getByText('$450.50')).toBeInTheDocument()
  fireEvent.click(taller)
  expect(taller).toHaveAttribute('aria-pressed', 'true')
  expect(pedidas.at(-1)?.ruta).toContain('lugar=Taller+de+m%C3%A1quinas')
})

it('agrega un equipo y de una vez lo que tiene', async () => {
  abrir('/equipos/nuevo')
  escribir(/Qué es/, 'Fresadora')
  escribir(/Taller o laboratorio/, 'Taller de máquinas')
  escribir(/alguna falla/, 'No prende')
  fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
  await screen.findByText('Se guardó «Fresadora».')
  expect(enviado()).toMatchObject({
    ruta: '/api/mantenimiento/equipos/',
    cuerpo: { nombre: 'Fresadora', lugar: 'Taller de máquinas', falla: 'No prende' },
  })
})

it('quien solo reporta no lo administra; reporta desde el equipo y ya sabe cuál es', async () => {
  perfil = permisos(false)
  abrir('/equipos/7')
  const reportar = await screen.findByRole('link', { name: 'Reportar una falla' })
  expect(pedidas.some((p) => p.ruta.includes('resumen'))).toBe(false)
  for (const name of ['Agregar equipo', 'Editar', 'Dar de baja'])
    expect(screen.queryByText(name)).not.toBeInTheDocument()

  fireEvent.click(reportar)
  expect(await screen.findByLabelText('¿Dónde?')).toHaveValue('Taller de máquinas')
  expect(screen.getByText('Torno')).toBeInTheDocument()
  escribir(/Qué falla/, 'No gira')
  fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
  await screen.findByText(/M-0009/)
  expect(enviado()).toMatchObject({
    ruta: '/api/mantenimiento/',
    cuerpo: { titulo: 'No gira', lugar: 'Taller de máquinas', equipo: 7 },
  })
})

it('para darlo de baja hay que decir por qué', async () => {
  abrir('/equipos/7')
  fireEvent.click(await screen.findByRole('button', { name: 'Dar de baja' }))
  expect(screen.getByLabelText(/Por qué ya no se usa/)).toBeRequired()
  escribir(/Por qué ya no se usa/, 'Sale más caro repararlo')
  fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
  await screen.findByText('«Torno» quedó de baja.')
  expect(enviado()).toEqual({
    ruta: '/api/mantenimiento/equipos/7/baja/',
    cuerpo: { motivo: 'Sale más caro repararlo' },
  })
})
it('descarga el cartel QR imprimible del equipo', async () => {
  abrir('/equipos/7')
  fireEvent.click(await screen.findByRole('button', { name: 'QR para reportar' }))
  expect(abrirArchivo).toHaveBeenCalledWith('/mantenimiento/equipos/7/qr/')
})

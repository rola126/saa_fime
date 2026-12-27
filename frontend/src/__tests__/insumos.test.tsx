import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { InsumoDetalle, Perfil } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import Insumos from '../pages/Insumos'
import Requisiciones from '../pages/Requisiciones'
import { cuanto } from '../utils/pesos'

let perfil: Partial<Perfil>
vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))

const CLORO: InsumoDetalle = {
  id: 4,
  nombre: 'Cloro',
  tipo: 'limpieza',
  unidad: 'litro',
  almacen: 'Bodega A',
  minimo: '5.00',
  deseado: '20.00',
  activo: true,
  hay: '4.00',
  por_llegar: '0.00',
  falta: '16.00',
  almacenes: [
    { almacen: 'Bodega A', hay: '1.00' },
    { almacen: 'Bodega B', hay: '3.00' },
  ],
  usado: '8.00',
  movimientos: [
    {
      id: 1,
      tipo: 'salida',
      cantidad: '-2.00',
      almacen: 'Bodega A',
      nota: 'Baños',
      usuario: 'Raúl',
      fecha: '2026-12-27T16:00:00Z',
    },
  ],
}

let pedidas: { ruta: string; cuerpo?: unknown }[]

function abrir(ruta: string) {
  pedidas = []
  vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
    const url = String(entrada)
    pedidas.push({ ruta: url, cuerpo: init?.body && JSON.parse(String(init.body)) })
    const datos = url.includes('resumen')
      ? { almacenes: ['Bodega A', 'Bodega B'], por_pedir: [CLORO] }
      : url.includes('inventario')
        ? [
            { id: 4, nombre: 'Cloro', unidad: 'litro', hay: '1.00' },
            { id: 5, nombre: 'Foco', unidad: 'pieza', hay: '9.00' },
          ]
        : url.includes('productos')
          ? []
          : url.includes('/insumos/4/')
            ? CLORO
            : { count: 1, results: url.includes('insumos') ? [CLORO] : [] }
    return Promise.resolve(new Response(JSON.stringify(datos)))
  })
  render(
    <Avisos>
      <MemoryRouter initialEntries={[ruta]}>
        <Routes>
          <Route path="insumos/:id?" element={<Insumos />} />
          <Route path="requisiciones/:id?" element={<Requisiciones />} />
        </Routes>
      </MemoryRouter>
    </Avisos>,
  )
}
const enviado = () => pedidas.find((p) => p.cuerpo)

beforeEach(() => {
  perfil = { modulos: ['mantenimiento', 'compras'], permisos: { mantenimiento: true } as never }
})
afterEach(() => vi.restoreAllMocks())

it.each([
  ['1.00', 'litro', '1 litro'],
  ['12.00', 'litro', '12 litros'],
  ['2.00', 'costal', '2 costales'],
  ['2.00', 'galón', '2 galones'],
  ['2.50', 'kg', '2.5 kg'],
  ['3.00', 'caja de 12', '3 caja de 12'],
  ['4.00', '', '4'],
])('escribe bien cuánto: %s %s', (n, unidad, texto) => expect(cuanto(n, unidad)).toBe(texto))

it('avisa lo que se acaba y lleva a la solicitud de compra ya llena', async () => {
  abrir('/insumos')
  expect(await screen.findByText('Quedan pocos')).toBeInTheDocument()
  fireEvent.click(await screen.findByRole('link', { name: 'Pedir lo que falta' }))
  const forma = await screen.findByRole('dialog', { name: 'Pedir una compra' })
  expect(within(forma).getByLabelText('Qué se necesita')).toHaveValue('Cloro')
  expect(within(forma).getByLabelText('Cantidad')).toHaveValue(16)
  expect(within(forma).getByLabelText('Unidad')).toHaveValue('litro')
})

it('quien no entra a Compras sabe qué falta, pero no la pide aquí', async () => {
  perfil = { ...perfil, modulos: ['mantenimiento'] }
  abrir('/insumos')
  expect(await screen.findByText(/Conviene pedir Cloro.*quien hace las compras/)).toBeVisible()
  expect(screen.queryByRole('link', { name: 'Pedir lo que falta' })).not.toBeInTheDocument()
})

it('lo que sale dice de qué almacén y para qué', async () => {
  abrir('/insumos/4')
  const forma = await screen.findByRole('form', { name: 'Anotar un movimiento' })
  const poner = (campo: string, value: string) =>
    fireEvent.change(within(forma).getByLabelText(campo), { target: { value } })
  expect(screen.getByText(/^Salió: -2, Bodega A/)).toBeInTheDocument()
  poner('Cuánto (litro)', '2')
  poner('Almacén', 'Bodega B')
  expect(within(forma).getByLabelText('Para qué o quién se lo llevó')).toBeRequired()
  poner('Para qué o quién se lo llevó', 'Baños')
  fireEvent.click(within(forma).getByRole('button', { name: 'Guardar movimiento' }))
  await screen.findByText('Cloro: hay 4 litros.')
  expect(enviado()).toEqual({
    ruta: '/api/mantenimiento/insumos/4/mover/',
    cuerpo: { tipo: 'salida', cantidad: '2', almacen: 'Bodega B', destino: '', nota: 'Baños' },
  })
})

it('en el inventario solo cuenta lo que se escribió, aunque sea cero', async () => {
  abrir('/insumos/inventario')
  const forma = await screen.findByRole('dialog', { name: 'Hacer inventario' })
  const guardar = within(forma).getByRole('button', { name: 'Guardar' })
  expect(guardar).toBeDisabled()
  fireEvent.change(await within(forma).findByLabelText('Cloro'), { target: { value: '0' } })
  fireEvent.click(guardar)
  await screen.findByText('Quedó el inventario de Bodega A. Se contaron: 1.')
  expect(enviado()).toEqual({
    ruta: '/api/mantenimiento/insumos/inventario/',
    cuerpo: { almacen: 'Bodega A', contados: [{ insumo: 4, cantidad: '0' }] },
  })
})

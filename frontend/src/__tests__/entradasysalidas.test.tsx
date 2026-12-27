import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import type { EntradasYSalidas as Estado, Perfil } from '../api/types'
import EntradasYSalidas from '../pages/EntradasYSalidas'

const pedidas: string[] = []
let respuestas: Record<string, unknown>
let perfil: Partial<Perfil>
vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))
vi.mock('../api/client', async (original) => ({
  ...(await original<object>()),
  api: {
    get: (ruta: string) => {
      pedidas.push(ruta)
      const suya = Object.keys(respuestas).find((r) => ruta.startsWith(r))!
      return Promise.resolve(respuestas[suya])
    },
  },
}))
afterEach(() => {
  cleanup()
  pedidas.length = 0
})

const permisos = { emite: false, cancela: false, ve_reportes: false, mantenimiento: false }
const SECRETARIO = {
  es_admin: false,
  modulos: ['pagos', 'compras'],
  permisos: { ...permisos, ve_cuentas: true, autoriza_compras: true },
}
const NADA = { pagos: 0, total: '0.00', desde: null }
const ESTADO: Estado = {
  ultimo: '2027-01-20',
  entro: {
    pagos: 3,
    total: '880.00',
    por_conciliar: { pagos: 1, total: '400.00' },
    de_que: [{ nombre: 'Constancia', total: '480.00' }],
  },
  salio: {
    pagos: 1,
    total: '730.80',
    por_conciliar: { pagos: 0, total: '0.00' },
    de_que: [{ nombre: 'Aceros del Norte', total: '730.80' }],
  },
  no_cuadra: {
    depositos: { pagos: 1, total: '400.00', desde: '2027-01-08' },
    validados: NADA,
    sin_recibo: { pagos: 6, total: '480.00', desde: '2027-01-05' },
    salidas: NADA,
    pagados: NADA,
    sin_factura: { pagos: 2 },
    sin_vigencia: { pagos: 0 },
    sin_complemento: { pagos: 0 },
  },
}
const ORDEN = {
  id: 4,
  folio: 'OC-0004',
  proveedor: { nombre: 'Papelera Centro' },
  total: '1160.00',
  creada: '2027-01-19T16:00:00Z',
}

function abrir(quien: Partial<Perfil>, estado: Estado = ESTADO) {
  perfil = quien
  respuestas = {
    '/pagos/entradas-y-salidas/': estado,
    '/compras/ordenes/?estado=por_autorizar': { count: 1, results: [ORDEN] },
  }
  render(
    <MemoryRouter>
      <EntradasYSalidas />
    </MemoryRouter>,
  )
}
const fila = (texto: string | RegExp) => screen.getByText(texto).closest('tr')!

it('dice qué falta autorizar, qué entró, qué salió y qué no cuadra', async () => {
  abrir(SECRETARIO)
  const orden = await screen.findByRole('link', { name: 'OC-0004, Papelera Centro' })
  expect(orden).toHaveAttribute('href', '/compras/4')
  expect(await screen.findByText('Entró: 3 movimientos')).toBeInTheDocument()
  expect(screen.getByText('Salió: 1 movimiento')).toBeInTheDocument()
  expect(within(fila('Aceros del Norte')).getByText('$730.80')).toBeInTheDocument()
  // Solo de un lado falta conciliar.
  expect(within(fila('Falta conciliar')).getByText('$400.00')).toBeInTheDocument()

  // Lo que está en cero no sale, y solo lleva a donde puede entrar.
  expect(screen.queryByText(/Pagos validados que no están/)).toBeNull()
  expect(fila(/no se sabe de quién son/)).toHaveTextContent(/1.*\$400\.00.*Desde el/)
  expect(screen.queryByRole('link', { name: /no se sabe de quién son/ })).toBeNull()
  expect(screen.getByRole('link', { name: /sin su recibo oficial/ })).toHaveAttribute(
    'href',
    '/pagos?estado=sin_recibo',
  )
  expect(screen.getByRole('link', { name: /sin factura/ })).toHaveAttribute(
    'href',
    '/compras?estado=sin_factura',
  )
  expect(pedidas[1]).toMatch(/entradas-y-salidas\/\?desde=\d{4}-\d\d-01&hasta=/)
  fireEvent.click(screen.getByRole('button', { name: 'Todo' }))
  await vi.waitFor(() => expect(pedidas.at(-1)).toBe('/pagos/entradas-y-salidas/'))
})

it('sin compras ni movimientos del banco, lo dice y no inventa ceros', async () => {
  const { depositos, validados } = ESTADO.no_cuadra
  const vacio = { ...NADA, por_conciliar: NADA, de_que: [] }
  abrir(
    { ...SECRETARIO, modulos: ['pagos'] },
    {
      ultimo: null,
      entro: vacio,
      salio: null,
      no_cuadra: { depositos: { ...depositos, ...NADA }, validados, sin_recibo: NADA },
    },
  )
  expect(await screen.findByText(/Todavía no se sube ningún movimiento/)).toBeInTheDocument()
  expect(screen.getByText('Todo cuadra.')).toBeInTheDocument()
  expect(screen.queryByText('Por autorizar')).toBeNull()
  expect(screen.queryByText(/Entró:/)).toBeNull()
  expect(pedidas.some((r) => r.startsWith('/compras'))).toBe(false)
})

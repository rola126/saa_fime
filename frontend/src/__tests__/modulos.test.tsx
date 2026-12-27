import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { FallaDetalle, Perfil } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import Layout from '../components/Layout'
import Inicio from '../pages/Inicio'
import Mantenimiento from '../pages/Mantenimiento'
import { haceCuanto } from '../utils/fecha'

let perfil: Partial<Perfil>
vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))

const FALLA: FallaDetalle = {
  id: 1,
  folio: 'M-0001',
  titulo: 'Fuga de agua',
  lugar: 'Edificio B',
  categoria: 'agua',
  urgente: true,
  detalle: '',
  responsable: '',
  estado: 'en_proceso',
  reportada_por: 'sec1',
  fecha: '2026-12-01T12:00:00Z',
  equipo: null,
  equipo_nombre: null,
  avances: [
    {
      id: 1,
      estado: 'en_proceso',
      nota: 'Se cerró la llave.',
      usuario: 'tec1',
      fecha: '2026-12-02T12:00:00Z',
    },
  ],
}
const TODOS = ['tramites', 'mantenimiento']
const PERMISOS = { emite: true, cancela: false, ve_reportes: false, mantenimiento: true }

function abrir(ruta: string) {
  const pedidas: { ruta: string; cuerpo?: unknown }[] = []
  vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
    const url = String(entrada)
    pedidas.push({ ruta: url, cuerpo: init?.body && JSON.parse(String(init.body)) })
    const datos = /mantenimiento\/1\//.test(url)
      ? FALLA
      : url.includes('mantenimiento')
        ? { count: 1, results: [FALLA] }
        : { count: 0, results: [] }
    return Promise.resolve(new Response(JSON.stringify(datos)))
  })
  render(
    <Avisos>
      <MemoryRouter initialEntries={[ruta]}>
        <Routes>
          <Route index element={<Inicio />} />
          <Route path="mantenimiento/:id?" element={<Mantenimiento />} />
        </Routes>
      </MemoryRouter>
    </Avisos>,
  )
  return pedidas
}

afterEach(() => vi.restoreAllMocks())

describe('Inicio', () => {
  it('junta lo pendiente de cada módulo y lleva a él', async () => {
    perfil = { modulos: TODOS, permisos: PERMISOS }
    abrir('/')
    const cifra = await screen.findByRole('link', { name: /1 ?Fallas y limpieza ?Hay urgentes/ })
    expect(cifra).toHaveAttribute('href', '/mantenimiento')
    expect(await screen.findByText('Todo al corriente')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Fuga de agua' })).toBeInTheDocument()
  })

  it('a quien no emite documentos no le habla de cobros', async () => {
    perfil = { modulos: TODOS, permisos: { ...PERMISOS, emite: false } }
    const pedidas = abrir('/')
    await screen.findByText('Fallas y limpieza', { selector: 'h2' })
    expect(screen.queryByText('No pagados')).not.toBeInTheDocument()
    expect(pedidas.some((p) => p.ruta.includes('/documentos/'))).toBe(false)
  })

  it('a caja sí, aunque no emita', async () => {
    perfil = { modulos: TODOS, permisos: { ...PERMISOS, emite: false, registra_pagos: true } }
    abrir('/')
    expect(await screen.findByText('Documentos no pagados')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Nuevo documento' })).not.toBeInTheDocument()
  })

  it('a quien valida pagos le dice cuántos faltan', async () => {
    perfil = { modulos: ['pagos'], permisos: { ...PERMISOS, confirma_pagos: true } }
    const pedidas = abrir('/')
    const cifra = await screen.findByRole('link', { name: /0 ?Pagos por validar/ })
    expect(cifra).toHaveAttribute('href', '/pagos?estado=por_rastrear')
    expect(pedidas.map((p) => p.ruta)).toEqual([
      '/api/pagos/fichas/?estado=por_rastrear',
      '/api/pagos/fichas/?estado=por_entregar',
    ])
  })

  it('quien solo pide una compra no ve las órdenes', async () => {
    perfil = { modulos: ['compras'], permisos: PERMISOS }
    const pedidas = abrir('/')
    expect(await screen.findByText('Compras pedidas')).toBeInTheDocument()
    expect(screen.queryByText('Compras por autorizar')).not.toBeInTheDocument()
    expect(pedidas.map((p) => p.ruta)).toEqual(['/api/compras/requisiciones/?estado=por_atender'])
  })

  it('no pregunta nada de un módulo apagado', () => {
    perfil = { es_admin: true, modulos: [], permisos: PERMISOS }
    const pedidas = abrir('/')
    expect(pedidas.map((p) => p.ruta.split('?')[0])).toEqual([
      '/api/gestion/alumnos/resumen/',
      '/api/gestion/bitacora/',
      '/api/gestion/arranque/',
    ])
    expect(screen.queryByRole('link', { name: 'Nuevo documento' })).not.toBeInTheDocument()
  })

  it.each([
    [undefined, /0 ?Respaldos del sistema ?Todavía no hay ninguno/, 'abierto'],
    [0, /0 ?Días sin respaldo ?El último, hoy/, 'cerrado'],
    [1, /1 ?Días sin respaldo ?El último, ayer/, 'cerrado'],
    [3, /3 ?Días sin respaldo ?El último, hace 3 días/, 'abierto'],
  ])('le dice al administrador hace cuánto se respaldó: %s días', async (hace, dice, estado) => {
    perfil = { es_admin: true, modulos: [], permisos: PERMISOS }
    const fecha = new Date()
    fecha.setDate(fecha.getDate() - (hace ?? 0))
    const results = hace === undefined ? [] : [{ fecha: fecha.toISOString() }]
    vi.spyOn(globalThis, 'fetch').mockImplementation((ruta) =>
      Promise.resolve(
        String(ruta).includes('/bitacora/')
          ? new Response(JSON.stringify({ count: results.length, results }))
          : new Response('{}', { status: 404 }),
      ),
    )
    render(
      <MemoryRouter>
        <Inicio />
      </MemoryRouter>,
    )
    const ramal = await screen.findByRole('link', { name: dice })
    expect(ramal.closest('li')).toHaveClass(estado)
  })
})

describe('Mantenimiento', () => {
  it('muestra el recorrido de la falla y exige decir qué se hizo para cerrarla', async () => {
    perfil = { modulos: TODOS, permisos: PERMISOS }
    const pedidas = abrir('/mantenimiento/1')
    const panel = await screen.findByRole('dialog', { name: 'M-0001 Fuga de agua' })
    const pasos = within(panel).getAllByRole('listitem')
    expect(pasos.map((li) => li.className)).toEqual(['cerrado', 'cerrado', 'abierto', 'apagado'])
    expect(pasos[1]).toHaveTextContent('Se cerró la llave.')

    expect(within(panel).getByLabelText('Nota (opcional)')).not.toBeRequired()
    fireEvent.change(within(panel).getByLabelText('Estado'), { target: { value: 'terminada' } })
    const nota = within(panel).getByLabelText('Qué se hizo o por qué se descarta')
    expect(nota).toBeRequired()
    fireEvent.change(nota, { target: { value: 'Empaque nuevo' } })
    fireEvent.click(within(panel).getByRole('button', { name: 'Guardar avance' }))
    await screen.findByText('M-0001: terminada.')
    expect(pedidas.find((p) => p.cuerpo)).toEqual({
      ruta: '/api/mantenimiento/1/atender/',
      cuerpo: { estado: 'terminada', responsable: '', nota: 'Empaque nuevo', costo: null },
    })
  })

  it('la limpieza se pide con lo indispensable, y se puede ver sola', async () => {
    perfil = { modulos: ['mantenimiento'], permisos: { ...PERMISOS, mantenimiento: false } }
    const pedidas = abrir('/mantenimiento')
    fireEvent.change(screen.getByRole('combobox', { name: 'Filtrar por tipo' }), {
      target: { value: 'limpieza' },
    })
    await screen.findByText('Fuga de agua')
    expect(pedidas.at(-1)?.ruta).toContain('?estado=abiertas&tipo=limpieza&')

    fireEvent.click(screen.getByRole('link', { name: 'Pedir limpieza' }))
    const forma = screen.getByRole('dialog', { name: 'Pedir limpieza' })
    expect(within(forma).queryByLabelText('Tipo de falla')).toBeNull()
    fireEvent.change(within(forma).getByLabelText('¿Qué hay que limpiar?'), {
      target: { value: 'El piso' },
    })
    fireEvent.change(within(forma).getByLabelText('¿Dónde?'), { target: { value: 'Aula 12' } })
    fireEvent.click(within(forma).getByRole('button', { name: 'Guardar' }))
    expect(await screen.findByText(/^Se pidió la limpieza con el folio/)).toBeInTheDocument()
    expect(pedidas.find((p) => p.cuerpo)?.cuerpo).toMatchObject({
      titulo: 'El piso',
      lugar: 'Aula 12',
      categoria: 'limpieza',
    })
  })

  it('al reportar una falla, la limpieza no es un tipo de falla', () => {
    perfil = { modulos: TODOS, permisos: PERMISOS }
    abrir('/mantenimiento/nueva')
    const tipo = screen.getByLabelText('Tipo de falla')
    expect(within(tipo).queryByRole('option', { name: 'Limpieza' })).toBeNull()
    expect(within(tipo).getByRole('option', { name: 'Clima' })).toBeInTheDocument()
  })

  it('quien no atiende ve su falla, pero no la mueve', async () => {
    perfil = { modulos: TODOS, permisos: { ...PERMISOS, mantenimiento: false } }
    abrir('/mantenimiento/1')
    await screen.findByText('Se cerró la llave.')
    expect(screen.queryByRole('button', { name: 'Guardar avance' })).not.toBeInTheDocument()
  })
})

describe('Trámites: qué pestañas ve cada quien', () => {
  const RUTAS = {
    '/documentos': 'Documentos',
    '/emitir': 'Nuevo documento',
    '/reportes': 'Reportes',
    '/administracion/tipos': 'Tipos de documento',
    '/administracion/vacaciones': 'Vacaciones',
    '/administracion/puestos': 'Puestos y firmas',
  }
  const NADA = { emite: false, cancela: false, ve_reportes: false, mantenimiento: false }

  const entrarA = (ruta: string) =>
    render(
      <MemoryRouter initialEntries={[ruta]}>
        <Routes>
          <Route element={<Layout />}>
            <Route path="*" element={<p>Pantalla abierta</p>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    )

  it.each(['/administracion/usuarios', '/Administracion/Alumnos', '/REPORTES'])(
    'configurar Trámites no abre %s',
    (ruta) => {
      const permisos = { ...NADA, configura: true }
      perfil = { username: 'x', es_admin: false, modulos: ['tramites'], permisos }
      entrarA(ruta)
      expect(screen.queryByText('Pantalla abierta')).not.toBeInTheDocument()
    },
  )

  it.each([
    ['el administrador', { es_admin: true, permisos: PERMISOS }, 6],
    ['quien emite y ve reportes', { permisos: { ...NADA, emite: true, ve_reportes: true } }, 3],
    [
      'quien además configura',
      { permisos: { ...PERMISOS, ve_reportes: true, configura: true } },
      6,
    ],
    ['quien solo consulta', { permisos: NADA }, 1],
    ['quien no entra al módulo', { modulos: [], permisos: NADA }, 0],
  ])('%s: ni en el menú ni escribiendo la dirección', (_, suyo, cuantas) => {
    perfil = { username: 'x', es_admin: false, modulos: ['tramites'], ...suyo }
    Object.entries(RUTAS).forEach(([ruta, pestana], i) => {
      const { unmount } = entrarA(ruta)
      const menu = within(screen.getByRole('navigation', { name: 'Principal' }))
      const ve = i < cuantas
      expect(menu.queryAllByRole('link', { name: pestana })).toHaveLength(ve ? 1 : 0)
      expect(screen.queryAllByText('Pantalla abierta')).toHaveLength(ve ? 1 : 0)
      expect(screen.queryAllByText(/No tienes permiso/)).toHaveLength(ve ? 0 : 1)
      unmount()
    })
  })
})

it('haceCuanto cuenta días de calendario', () => {
  const hoy = new Date(2026, 11, 26, 0, 30)
  expect(haceCuanto(new Date(2026, 11, 25, 23, 50).toISOString(), hoy)).toBe('ayer')
  expect(haceCuanto(new Date(2026, 11, 26, 0, 5).toISOString(), hoy)).toBe('hoy')
})

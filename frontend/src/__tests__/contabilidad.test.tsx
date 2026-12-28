import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { Perfil } from '../api/types'
import ClasificacionContable from '../pages/ClasificacionContable'
import Contabilidad from '../pages/Contabilidad'
import GastosContables from '../pages/GastosContables'

const getMock = vi.fn()
const postMock = vi.fn()
const patchMock = vi.fn()
const postFormMock = vi.fn()
const blobMock = vi.fn()

vi.mock('../api/client', () => ({
  api: {
    get: (...args: unknown[]) => getMock(...args),
    post: (...args: unknown[]) => postMock(...args),
    patch: (...args: unknown[]) => patchMock(...args),
    postForm: (...args: unknown[]) => postFormMock(...args),
    blob: (...args: unknown[]) => blobMock(...args),
  },
}))

const PERFIL: Perfil = {
  username: 'conta',
  es_admin: false,
  modulos: ['contabilidad'],
  correo_configurado: false,
  correo_dominio: '',
  permisos: {
    emite: false,
    cancela: false,
    ve_reportes: false,
    mantenimiento: false,
    maneja_contabilidad: true,
    autoriza_contabilidad: true,
  },
}

vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil: PERFIL }) }))

beforeEach(() => {
  getMock.mockReset()
  postMock.mockReset()
  patchMock.mockReset()
  postFormMock.mockReset()
  blobMock.mockReset()
})

afterEach(cleanup)

it('muestra estado financiero por rubro, centro y cierres mensuales', async () => {
  getMock.mockImplementation((url: string) => {
    if (url.startsWith('/contabilidad/estado/?')) {
      return Promise.resolve({
        desde: '2026-12-01',
        hasta: '2026-12-27',
        ingresos_total: '1000.00',
        egresos_compras: '300.00',
        egresos_directos: '100.00',
        egresos_total: '400.00',
        resultado_neto: '600.00',
        ingresos_banco: '1000.00',
        egresos_banco: '400.00',
        depositos_por_conciliar: 0,
        salidas_por_conciliar: 1,
        por_rubro_ingreso: [
          { codigo: '4100', nombre: 'Cuotas internas y trámites', total: '1000.00' },
        ],
        por_rubro_egreso: [{ codigo: '5400', nombre: 'Comisiones bancarias', total: '100.00' }],
        por_centro: [{ clave: 'DIR', nombre: 'Dirección', total: '100.00' }],
        por_mes: [{ mes: '2026-12', ingresos: '1000.00', egresos: '400.00', neto: '600.00' }],
        gastos_por_autorizar: 1,
        conceptos_sin_rubro: 0,
        ordenes_sin_rubro: 0,
      })
    }
    if (url === '/contabilidad/cierres/') {
      return Promise.resolve([])
    }
    return Promise.resolve({})
  })
  postMock.mockResolvedValue({ id: 1 })

  render(
    <MemoryRouter>
      <Contabilidad />
    </MemoryRouter>,
  )

  expect(await screen.findByText('Cuotas internas y trámites')).toBeVisible()
  expect(screen.getByText('Comisiones bancarias')).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Cerrar mes' }))
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar cierre' }))
  await waitFor(() =>
    expect(postMock).toHaveBeenCalledWith(
      '/contabilidad/cierres/cerrar/',
      expect.objectContaining({ anio: expect.any(Number), mes: expect.any(Number) }),
    ),
  )
})

it('permite registrar comisión bancaria y conciliarla con salida libre', async () => {
  const gasto = {
    id: 7,
    folio: 'GD-0007',
    tipo: 'comision',
    tipo_texto: 'Comisión bancaria',
    rubro: 7,
    rubro_codigo: '5400',
    rubro_nombre: 'Comisiones bancarias',
    centro: 1,
    centro_clave: 'DIR',
    centro_nombre: 'Dirección',
    fecha: '2026-12-27',
    monto: '250.00',
    medio: 'cargo_banco',
    medio_texto: 'Cargo automático del banco',
    descripcion: 'Comisión manejo cuenta',
    beneficiario: 'Banorte',
    rfc: '',
    folio_fiscal: '',
    folio_factura: '',
    clave: '',
    notas: '',
    estado: 'autorizado',
    estado_texto: 'Autorizado',
    con_comprobante: false,
    comprobante_nombre: '',
    salida: null,
    conciliado: false,
    salida_info: null,
    creado_por: 1,
    creado_por_username: 'conta',
    creado_por_nombre: 'Laura Diaz',
    autorizado_por: 1,
    autorizado_por_nombre: 'Laura Diaz',
    autorizado_en: '2026-12-27T10:00:00Z',
    motivo_anulacion: '',
    anulado_por: null,
    anulado_por_nombre: '',
    anulado_en: null,
    creado: '2026-12-27T10:00:00Z',
    actualizado: '2026-12-27T10:00:00Z',
  }
  getMock.mockImplementation((url: string) => {
    if (url.startsWith('/contabilidad/gastos/?')) {
      return Promise.resolve({ count: 1, next: null, previous: null, results: [gasto] })
    }
    if (url === '/contabilidad/gastos/7/') return Promise.resolve(gasto)
    if (url.startsWith('/contabilidad/rubros/')) {
      return Promise.resolve([
        {
          id: 7,
          codigo: '5400',
          nombre: 'Comisiones bancarias',
          tipo: 'egreso',
          tipo_texto: 'Egreso',
          descripcion: '',
          orden: 4,
          activo: true,
        },
      ])
    }
    if (url.startsWith('/contabilidad/centros/')) {
      return Promise.resolve([{ id: 1, clave: 'DIR', nombre: 'Dirección', orden: 1, activo: true }])
    }
    if (url.startsWith('/contabilidad/salidas-libres/')) {
      return Promise.resolve([
        { id: 99, fecha: '2026-12-27', monto: '250.00', descripcion: 'CARGO BANCO' },
      ])
    }
    return Promise.resolve({})
  })
  postMock.mockResolvedValue({
    ...gasto,
    salida: 99,
    conciliado: true,
    salida_info: { id: 99, fecha: '2026-12-27', monto: '250.00', descripcion: 'CARGO BANCO' },
  })

  render(
    <MemoryRouter>
      <GastosContables />
    </MemoryRouter>,
  )

  expect(await screen.findByText('GD-0007')).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'GD-0007' }))
  const select = await screen.findByLabelText('Salida bancaria del mismo monto')
  fireEvent.change(select, { target: { value: '99' } })
  fireEvent.click(screen.getByRole('button', { name: 'Conciliar con salida' }))
  await waitFor(() =>
    expect(postMock).toHaveBeenCalledWith('/contabilidad/gastos/7/conciliar-salida/', {
      salida: 99,
    }),
  )
})

it('permite clasificar órdenes de compra por rubro y centro de costo', async () => {
  getMock.mockImplementation((url: string) => {
    if (url === '/contabilidad/clasificacion/') {
      return Promise.resolve({
        conceptos: [
          {
            id: 1,
            nombre: 'Cuota interna',
            clave: 1,
            rubro: null,
            rubro_codigo: '',
            rubro_nombre: '',
          },
        ],
        ordenes: [
          {
            id: 12,
            folio: 'OC-0012',
            proveedor: 'Proveedor SA',
            total: '500.00',
            creada: '2026-12-27',
            rubro: null,
            rubro_codigo: '',
            centro: null,
            centro_clave: '',
          },
        ],
      })
    }
    if (url === '/contabilidad/rubros/') {
      return Promise.resolve([
        {
          id: 2,
          codigo: '5100',
          nombre: 'Materiales',
          tipo: 'egreso',
          tipo_texto: 'Egreso',
          descripcion: '',
          orden: 1,
          activo: true,
        },
        {
          id: 1,
          codigo: '4100',
          nombre: 'Cuotas',
          tipo: 'ingreso',
          tipo_texto: 'Ingreso',
          descripcion: '',
          orden: 1,
          activo: true,
        },
      ])
    }
    if (url === '/contabilidad/centros/') {
      return Promise.resolve([
        { id: 3, clave: 'LABS', nombre: 'Laboratorios', orden: 1, activo: true },
      ])
    }
    return Promise.resolve({})
  })
  postMock.mockResolvedValue({ orden: 12 })

  render(
    <MemoryRouter>
      <ClasificacionContable />
    </MemoryRouter>,
  )

  expect(await screen.findByText('OC-0012')).toBeVisible()
  fireEvent.change(screen.getByLabelText('Rubro de OC-0012'), { target: { value: '2' } })
  fireEvent.change(screen.getByLabelText('Centro de OC-0012'), { target: { value: '3' } })
  fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
  await waitFor(() =>
    expect(postMock).toHaveBeenCalledWith('/contabilidad/clasificacion/orden/', {
      orden: 12,
      rubro: 2,
      centro: 3,
    }),
  )
})

it('permite conciliar manualmente un gasto autorizado sin salidas del banco', async () => {
  const gasto = {
    id: 8,
    folio: 'GD-0008',
    tipo: 'comision',
    tipo_texto: 'Comisión bancaria',
    rubro: 7,
    rubro_codigo: '5400',
    rubro_nombre: 'Comisiones bancarias',
    centro: 1,
    centro_clave: 'DIR',
    centro_nombre: 'Dirección',
    fecha: '2026-12-27',
    monto: '150.00',
    medio: 'cargo_banco',
    medio_texto: 'Cargo automático del banco',
    descripcion: 'Comisión banca en línea',
    beneficiario: 'Banorte',
    rfc: '',
    folio_fiscal: '',
    folio_factura: '',
    clave: 'REF-1',
    notas: '',
    estado: 'autorizado',
    estado_texto: 'Autorizado',
    con_comprobante: false,
    comprobante_nombre: '',
    salida: null,
    salida_info: null,
    conciliado: false,
    creado_por: 1,
    creado_por_nombre: 'conta',
    autorizado_por: 1,
    autorizado_por_nombre: 'conta',
    autorizado_en: '2026-12-27T10:00:00Z',
    motivo_anulacion: '',
    anulado_por: null,
    anulado_por_nombre: '',
    anulado_en: null,
    creado: '2026-12-27T10:00:00Z',
    actualizado: '2026-12-27T10:00:00Z',
  }
  getMock.mockImplementation((url: string) => {
    if (url.startsWith('/contabilidad/gastos/?')) {
      return Promise.resolve({ count: 1, next: null, previous: null, results: [gasto] })
    }
    if (url === '/contabilidad/gastos/8/') return Promise.resolve(gasto)
    if (url.startsWith('/contabilidad/rubros/')) return Promise.resolve([])
    if (url.startsWith('/contabilidad/centros/')) return Promise.resolve([])
    if (url.startsWith('/contabilidad/salidas-libres/')) return Promise.resolve([])
    return Promise.resolve({})
  })
  postMock.mockResolvedValue({
    ...gasto,
    salida: 50,
    conciliado: true,
    salida_info: { id: 50, fecha: '2026-12-27', monto: '150.00', descripcion: 'REF-1' },
  })

  render(
    <MemoryRouter>
      <GastosContables />
    </MemoryRouter>,
  )

  fireEvent.click(await screen.findByRole('button', { name: 'GD-0008' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Conciliar manual' }))
  fireEvent.change(screen.getByLabelText('Referencia o nota del banco (opcional)'), {
    target: { value: 'Cargo visto en banca' },
  })
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar conciliación manual' }))
  await waitFor(() =>
    expect(postMock).toHaveBeenCalledWith('/contabilidad/gastos/8/conciliar-manual/', {
      fecha: '2026-12-27',
      descripcion: 'Cargo visto en banca',
    }),
  )
})

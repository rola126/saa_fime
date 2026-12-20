import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { consultaReporte, fechaISO, nombreExcel, periodoDe } from '../api/reportes'
import type { ResumenReporte } from '../api/types'
import Administracion from '../pages/administracion/Administracion'
import Reportes from '../pages/administracion/Reportes'

let esAdmin = true
vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ perfil: { username: 'admin', es_admin: esAdmin, sin_login: false } }),
}))

const tipos = [{ id: 1, clave: '01', nombre: 'Constancia de Estudios', campos: [] }]

const resumen: ResumenReporte = {
  desde: null,
  hasta: null,
  tipo: null,
  total: 5,
  vigentes: 4,
  cancelados: 1,
  por_pago: [
    { clave: 'pagado', nombre: 'Pagado', total: 2 },
    { clave: 'pendiente', nombre: 'No pagado', total: 1 },
    { clave: 'beca', nombre: 'Beca', total: 1 },
    { clave: 'gratis', nombre: 'Sin costo', total: 0 },
  ],
  por_tipo: [{ nombre: 'Constancia de Estudios', total: 5, cancelados: 1 }],
  por_emisor: [
    { nombre: 'Ana López', total: 3, cancelados: 0 },
    { nombre: 'sec2', total: 2, cancelados: 1 },
  ],
  por_carrera: [{ nombre: 'IMTC', total: 4 }],
  serie: {
    agrupar: 'dia',
    puntos: [
      { fecha: '2026-12-01', total: 0 },
      { fecha: '2026-12-02', total: 3 },
      { fecha: '2026-12-03', total: 2 },
    ],
  },
}

function json(cuerpo: unknown): Response {
  return new Response(JSON.stringify(cuerpo), { status: 200 })
}

function simular(datos: ResumenReporte = resumen) {
  return vi.spyOn(globalThis, 'fetch').mockImplementation((entrada) => {
    const url = String(entrada)
    if (url.includes('/tipos/')) return Promise.resolve(json(tipos))
    if (url.includes('/reportes/documentos.xlsx'))
      return Promise.resolve(new Response('contenido-xlsx', { status: 200 }))
    return Promise.resolve(json(datos))
  })
}

const urlsResumen = (f: ReturnType<typeof simular>) =>
  f.mock.calls.map((c) => String(c[0])).filter((u) => u.includes('/reportes/resumen/'))

afterEach(() => {
  vi.restoreAllMocks()
  vi.useRealTimers()
  esAdmin = true
})

describe('periodos del reporte', () => {
  it('usa la fecha local, no la de UTC', () => {
    expect(fechaISO(new Date(2026, 0, 5, 23, 59))).toBe('2026-01-05')
  })

  it('«este mes» va del día 1 a hoy', () => {
    expect(periodoDe('mes', new Date(2026, 11, 20))).toEqual({
      desde: '2026-12-01',
      hasta: '2026-12-20',
    })
  })

  it('«mes anterior» cubre el mes completo, también en enero y en febrero bisiesto', () => {
    expect(periodoDe('mes-anterior', new Date(2026, 11, 20))).toEqual({
      desde: '2026-11-01',
      hasta: '2026-11-30',
    })
    expect(periodoDe('mes-anterior', new Date(2027, 0, 10))).toEqual({
      desde: '2026-12-01',
      hasta: '2026-12-31',
    })
    expect(periodoDe('mes-anterior', new Date(2028, 2, 3))).toEqual({
      desde: '2028-02-01',
      hasta: '2028-02-29',
    })
  })

  it('«este año» y «todo»', () => {
    expect(periodoDe('anio', new Date(2026, 11, 20))).toEqual({
      desde: '2026-01-01',
      hasta: '2026-12-20',
    })
    expect(periodoDe('todo')).toEqual({ desde: '', hasta: '' })
  })

  it('la consulta solo lleva lo que tiene valor', () => {
    expect(consultaReporte('', '', '')).toBe('')
    expect(consultaReporte('2026-12-01', '', '3')).toBe('?desde=2026-12-01&tipo=3')
  })

  it('el archivo se nombra con el periodo', () => {
    expect(nombreExcel('', '')).toBe('documentos.xlsx')
    expect(nombreExcel('2026-12-01', '2026-12-31')).toBe('documentos_2026-12-01_2026-12-31.xlsx')
    expect(nombreExcel('2026-12-01', '')).toBe('documentos_2026-12-01_hoy.xlsx')
  })
})

describe('Reportes', () => {
  const pintar = () =>
    render(
      <MemoryRouter>
        <Reportes />
      </MemoryRouter>,
    )

  it('abre con el mes en curso y muestra los conteos, sin dinero', async () => {
    const f = simular()
    pintar()
    expect(await screen.findByText('Vigentes')).toBeInTheDocument()
    const hoy = new Date()
    const primero = fechaISO(new Date(hoy.getFullYear(), hoy.getMonth(), 1))
    expect(urlsResumen(f)[0]).toContain(`desde=${primero}`)
    expect(urlsResumen(f)[0]).toContain(`hasta=${fechaISO(hoy)}`)
    const cifras = within(document.querySelector('.cifras') as HTMLElement)
    expect(cifras.getByText('Vigentes').previousSibling).toHaveTextContent('4')
    expect(screen.getByText('Ana López')).toBeInTheDocument()
    expect(screen.getByText('IMTC')).toBeInTheDocument()
    expect(screen.queryByText(/monto|cobrado|costo \$|\$/i)).not.toBeInTheDocument()
  })

  it('dibuja la tendencia y las barras con sus cantidades', async () => {
    simular()
    pintar()
    expect(
      await screen.findByRole('img', { name: 'Documentos emitidos por día' }),
    ).toBeInTheDocument()
    expect(screen.getByText('Máximo 3 por día')).toBeInTheDocument()
    expect(
      screen.getByRole('img', { name: /Pagado: 2, No pagado: 1, Beca: 1/ }),
    ).toBeInTheDocument()
    expect(screen.getAllByText('(1 cancelado)', { exact: false }).length).toBeGreaterThan(0)
  })

  it('en periodos largos la tendencia va por mes', async () => {
    simular({
      ...resumen,
      serie: {
        agrupar: 'mes',
        puntos: [
          { fecha: '2026-11-01', total: 4 },
          { fecha: '2026-12-01', total: 1 },
        ],
      },
    })
    pintar()
    expect(
      await screen.findByRole('img', { name: 'Documentos emitidos por mes' }),
    ).toBeInTheDocument()
  })

  it('se refresca sola y dice a qué hora se actualizó', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
    const f = simular()
    pintar()
    expect(await screen.findByText(/Actualizado a las/)).toBeInTheDocument()
    expect(urlsResumen(f)).toHaveLength(1)
    vi.advanceTimersByTime(30_000)
    await waitFor(() => expect(urlsResumen(f)).toHaveLength(2))
  })

  it('el botón Actualizar vuelve a consultar', async () => {
    const f = simular()
    pintar()
    await screen.findByText('Vigentes')
    fireEvent.click(screen.getByRole('button', { name: 'Actualizar' }))
    await waitFor(() => expect(urlsResumen(f)).toHaveLength(2))
  })

  it('al volver a la pestaña se actualiza', async () => {
    const f = simular()
    pintar()
    await screen.findByText('Vigentes')
    document.dispatchEvent(new Event('visibilitychange'))
    await waitFor(() => expect(urlsResumen(f)).toHaveLength(2))
  })

  it('resalta los documentos «No pagado» para cobrarlos', async () => {
    simular()
    pintar()
    const etiqueta = await screen.findByText('No pagado')
    expect(etiqueta.parentElement).toHaveClass('alerta')
    expect(screen.getByText('Pagado').parentElement).not.toHaveClass('alerta')
  })

  it('al cambiar el periodo o el tipo vuelve a consultar con esos filtros', async () => {
    const f = simular()
    pintar()
    await screen.findByText('Vigentes')
    fireEvent.change(screen.getByLabelText('Desde'), { target: { value: '2026-01-01' } })
    fireEvent.change(screen.getByLabelText('Hasta'), { target: { value: '2026-01-31' } })
    await screen.findByRole('option', { name: '01 · Constancia de Estudios' })
    fireEvent.change(screen.getByLabelText('Tipo de documento'), { target: { value: '1' } })
    await waitFor(() =>
      expect(urlsResumen(f).at(-1)).toContain('?desde=2026-01-01&hasta=2026-01-31&tipo=1'),
    )
  })

  it('«Todo» consulta sin fechas', async () => {
    const f = simular()
    pintar()
    await screen.findByText('Vigentes')
    fireEvent.click(screen.getByRole('button', { name: 'Todo' }))
    await waitFor(() => expect(urlsResumen(f).at(-1)).toMatch(/\/reportes\/resumen\/$/))
    expect(screen.getByLabelText('Desde')).toHaveValue('')
  })

  it('un periodo al revés avisa y no consulta ni deja descargar', async () => {
    const f = simular()
    pintar()
    await screen.findByText('Vigentes')
    fireEvent.change(screen.getByLabelText('Desde'), { target: { value: '2026-12-31' } })
    fireEvent.change(screen.getByLabelText('Hasta'), { target: { value: '2026-12-01' } })
    expect(await screen.findByText('La fecha final es anterior a la inicial.')).toBeInTheDocument()
    // El periodo al revés nunca llega al servidor.
    expect(urlsResumen(f).some((u) => u.includes('desde=2026-12-31&hasta=2026-12-01'))).toBe(false)
    expect(screen.queryByRole('button', { name: 'Descargar Excel' })).not.toBeInTheDocument()
  })

  it('sin documentos lo dice y no ofrece un Excel vacío', async () => {
    simular({ ...resumen, total: 0, vigentes: 0, cancelados: 0, por_tipo: [], por_emisor: [] })
    pintar()
    expect(await screen.findByText('No hay documentos en este periodo.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Descargar Excel' })).toBeDisabled()
  })

  it('si falla la consulta avisa', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation((entrada) =>
      String(entrada).includes('/tipos/')
        ? Promise.resolve(json(tipos))
        : Promise.resolve(new Response('{}', { status: 500 })),
    )
    pintar()
    expect(await screen.findByText('No se pudo cargar el reporte.')).toBeInTheDocument()
  })

  it('descarga el Excel con la sesión y el mismo periodo', async () => {
    const f = simular()
    const crear = vi.fn(() => 'blob:reporte')
    const revocar = vi.fn()
    Object.assign(URL, { createObjectURL: crear, revokeObjectURL: revocar })
    const clic = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      expect(this.download).toBe('documentos_2026-01-01_2026-01-31.xlsx')
      expect(this.href).toBe('blob:reporte')
    })
    pintar()
    await screen.findByText('Vigentes')
    fireEvent.change(screen.getByLabelText('Desde'), { target: { value: '2026-01-01' } })
    fireEvent.change(screen.getByLabelText('Hasta'), { target: { value: '2026-01-31' } })
    fireEvent.click(await screen.findByRole('button', { name: 'Descargar Excel' }))
    await waitFor(() => expect(clic).toHaveBeenCalledTimes(1))
    const descarga = f.mock.calls.map((c) => String(c[0])).find((u) => u.includes('.xlsx'))
    expect(descarga).toContain('/reportes/documentos.xlsx?desde=2026-01-01&hasta=2026-01-31')
    expect(crear).toHaveBeenCalledTimes(1)
  })

  it('si la descarga falla muestra el motivo del servidor', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation((entrada) => {
      const url = String(entrada)
      if (url.includes('/tipos/')) return Promise.resolve(json(tipos))
      if (url.includes('.xlsx'))
        return Promise.resolve(
          new Response(JSON.stringify({ detail: 'Sin permiso.' }), { status: 403 }),
        )
      return Promise.resolve(json(resumen))
    })
    pintar()
    fireEvent.click(await screen.findByRole('button', { name: 'Descargar Excel' }))
    expect(await screen.findByText('Sin permiso.')).toBeInTheDocument()
  })
})

describe('Administración', () => {
  const pintar = () =>
    render(
      <MemoryRouter initialEntries={['/administracion/reportes']}>
        <Routes>
          <Route path="administracion" element={<Administracion />}>
            <Route path="reportes" element={<p>pantalla de reportes</p>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    )

  it('el administrador ve sus secciones y el enlace al panel avanzado', () => {
    pintar()
    expect(screen.getByRole('link', { name: 'Reportes' })).toHaveAttribute(
      'href',
      '/administracion/reportes',
    )
    expect(screen.getByRole('link', { name: /Panel avanzado/ })).toHaveAttribute('href', '/admin/')
    expect(screen.getByText('pantalla de reportes')).toBeInTheDocument()
  })

  it('una secretaria no ve nada de administración', () => {
    esAdmin = false
    pintar()
    expect(screen.getByText('Solo el administrador puede entrar aquí.')).toBeInTheDocument()
    expect(screen.queryByText('pantalla de reportes')).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Panel avanzado/ })).not.toBeInTheDocument()
  })
})

import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Detalle from '../pages/Detalle'

let permisos: object | undefined
let modulos: string[] = []
vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ perfil: { username: 'sec1', es_admin: false, permisos, modulos } }),
}))

function documento(extra: Record<string, unknown>) {
  return {
    folio: 'CE-2026-00001',
    codigo: 'ABCDEFGHJKMN',
    tipo: 'Justificante de Faltas',
    tipo_clave: '04',
    destinatario: 'JUAN PEREZ',
    alumno: { matricula: '1234567', nombre: 'JUAN PEREZ', carrera: 'IME', plan: '966' },
    detalles: [],
    fecha: '2026-12-12T18:00:00Z',
    emitido_por: 'sec1',
    recibo: '',
    observaciones: '',
    cancelado: false,
    motivo_cancelacion: '',
    tiene_foto: false,
    pdf_disponible: true,
    ...extra,
  }
}

function abrir(doc: unknown) {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify(doc)))
  render(
    <MemoryRouter initialEntries={['/documento/CE-2026-00001']}>
      <Routes>
        <Route path="/documento/:folio" element={<Detalle />} />
      </Routes>
    </MemoryRouter>,
  )
}

afterEach(() => {
  vi.restoreAllMocks()
  permisos = undefined
  modulos = []
})

describe('Detalle', () => {
  it('un documento que siempre es gratis no muestra el control de pago', async () => {
    abrir(documento({ lleva_pago: false, estado_pago: 'gratis' }))
    expect(await screen.findByText('Sin costo')).toBeInTheDocument()
    expect(screen.queryByText('Control de pago')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Estado de pago')).not.toBeInTheDocument()
  })

  it('un documento con pago muestra el control de pago', async () => {
    abrir(documento({ tipo: 'Constancia de Estudios', lleva_pago: true, estado_pago: 'pendiente' }))
    expect(await screen.findByText('Control de pago')).toBeInTheDocument()
    expect(screen.getByLabelText('Estado de pago')).toBeInTheDocument()
  })

  it.each([
    ['sin ficha', [], '/pagos/nueva?documento=CE-2026-00001', true],
    ['vencida', [{ id: 7, situacion: 'vencida' }], '/pagos/nueva?documento=CE-2026-00001', true],
    [
      'por rastrear',
      [{ id: 7, situacion: 'por_rastrear', referencia: '26052' }],
      '/pagos/7',
      false,
    ],
  ])('quien usa Pagos cobra con ficha: %s', async (_, results, enlace, aMano) => {
    modulos = ['pagos']
    const doc = documento({ lleva_pago: true, estado_pago: 'pendiente' })
    const pedidas = vi.spyOn(globalThis, 'fetch').mockImplementation((ruta) => {
      const cuerpo = String(ruta).includes('/pagos/fichas/') ? { count: 1, results } : doc
      return Promise.resolve(new Response(JSON.stringify(cuerpo)))
    })
    render(
      <MemoryRouter initialEntries={['/documento/CE-2026-00001']}>
        <Routes>
          <Route path="/documento/:folio" element={<Detalle />} />
        </Routes>
      </MemoryRouter>,
    )
    const boton = await screen.findByRole('link', { name: /ficha/ })
    expect(boton).toHaveAttribute('href', enlace)
    expect(String(pedidas.mock.calls[1][0])).toContain('/pagos/fichas/?documento=ABCDEFGHJKMN')
    // Con una ficha viva se confirma allá: marcarlo aquí la dejaría sin pagar.
    expect(screen.queryByText('Control de pago') !== null).toBe(aMano)
  })

  it('el pago de lo que emitió otra persona solo lo registra caja', async () => {
    const ajeno = documento({ emitido_por: 'sec2', lleva_pago: true, estado_pago: 'pendiente' })
    abrir(ajeno)
    expect(await screen.findByText('No pagado')).toBeInTheDocument()
    expect(screen.queryByText('Control de pago')).not.toBeInTheDocument()
    cleanup()

    permisos = { registra_pagos: true }
    abrir(ajeno)
    fireEvent.change(await screen.findByLabelText('Estado de pago'), {
      target: { value: 'pagado' },
    })
    fireEvent.change(screen.getByLabelText('Folio de recibo'), { target: { value: 'R-9' } })
    vi.mocked(fetch).mockClear()
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
    await waitFor(() => expect(fetch).toHaveBeenCalled())
    // solo lo que cambió: no pisa lo que otra persona haya registrado mientras tanto
    expect(JSON.parse(String(vi.mocked(fetch).mock.calls[0][1]?.body))).toEqual({
      estado_pago: 'pagado',
      recibo: 'R-9',
    })
  })

  it('un documento no pagado no deja descargar el PDF y explica por qué', async () => {
    abrir(
      documento({
        tipo: 'Constancia de Estudios',
        lleva_pago: true,
        estado_pago: 'pendiente',
        pdf_disponible: false,
      }),
    )
    const boton = await screen.findByRole('button', { name: 'Descargar PDF' })
    expect(boton).toBeDisabled()
    expect(screen.getByText(/cuando el documento esté pagado/)).toBeInTheDocument()
    expect(screen.queryByText('Enviar el documento')).not.toBeInTheDocument()
  })

  it('un documento pagado deja descargar el PDF', async () => {
    abrir(documento({ tipo: 'Constancia de Estudios', lleva_pago: true, estado_pago: 'pagado' }))
    expect(await screen.findByRole('button', { name: 'Descargar PDF' })).toBeEnabled()
    expect(screen.queryByText(/cuando el documento esté pagado/)).not.toBeInTheDocument()
    expect(screen.getByText('Enviar el documento')).toBeInTheDocument()
  })

  it('si el servidor rechaza el PDF, muestra su motivo', async () => {
    const motivo =
      'El documento no está pagado: el PDF se podrá descargar cuando se registre el pago.'
    const doc = documento({ lleva_pago: true, estado_pago: 'pagado' }) // la pantalla aún no lo sabe
    vi.spyOn(window, 'open').mockReturnValue(null)
    vi.spyOn(globalThis, 'fetch').mockImplementation((url) =>
      Promise.resolve(
        String(url).includes('/pdf/')
          ? new Response(JSON.stringify({ detail: motivo }), { status: 402 })
          : new Response(JSON.stringify(doc)),
      ),
    )
    render(
      <MemoryRouter initialEntries={['/documento/CE-2026-00001']}>
        <Routes>
          <Route path="/documento/:folio" element={<Detalle />} />
        </Routes>
      </MemoryRouter>,
    )
    fireEvent.click(await screen.findByRole('button', { name: 'Descargar PDF' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(motivo)
  })

  it('de un cancelado se puede hacer otro con los mismos datos', async () => {
    abrir(documento({ lleva_pago: false, estado_pago: 'gratis' }))
    await screen.findByText('Sin costo')
    expect(screen.queryByText('Hacer otro con estos datos')).not.toBeInTheDocument()
    cleanup()
    abrir(documento({ lleva_pago: false, estado_pago: 'gratis', cancelado: true }))
    expect(await screen.findByRole('link', { name: 'Hacer otro con estos datos' })).toHaveAttribute(
      'href',
      '/emitir?de=CE-2026-00001',
    )
  })
})

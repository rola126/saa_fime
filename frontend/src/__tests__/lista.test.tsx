import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { Link, MemoryRouter, Route, Routes, useNavigate } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Lista from '../pages/Lista'

const tipos = [
  { id: 1, clave: '01', nombre: 'Constancia de Estudios', campos: [] },
  { id: 2, clave: '02', nombre: 'Constancia de Terminación de Estudios', campos: [] },
]

const documento = {
  folio: 'SACAD-2026-00001',
  codigo: 'ABCDEFGHJKMN',
  tipo: 'Constancia de Terminación de Estudios',
  tipo_clave: '02',
  destinatario: 'JUAN PEREZ',
  alumno: { matricula: '1234567', nombre: 'JUAN PEREZ', carrera: 'IME', plan: '966' },
  detalles: [],
  fecha: '2026-12-12T18:00:00Z',
  emitido_por: 'sec1',
  lleva_pago: true,
  pdf_disponible: true,
  estado_pago: 'pagado',
  recibo: 'R-1',
  observaciones: '',
  cancelado: false,
  motivo_cancelacion: '',
}

function json(cuerpo: unknown): Response {
  return new Response(JSON.stringify(cuerpo), { status: 200 })
}

function simular(documentos: unknown[] = [documento]) {
  return vi.spyOn(globalThis, 'fetch').mockImplementation((entrada) => {
    const url = String(entrada)
    if (url.includes('/tipos/')) return Promise.resolve(json(tipos))
    return Promise.resolve(
      json({ count: documentos.length, next: null, previous: null, results: documentos }),
    )
  })
}

afterEach(() => vi.restoreAllMocks())

describe('Lista', () => {
  it('muestra el número de tipo junto al nombre del documento', async () => {
    simular()
    render(
      <MemoryRouter>
        <Lista />
      </MemoryRouter>,
    )
    expect(await screen.findByText('SACAD-2026-00001')).toBeInTheDocument()
    expect(screen.getByText('02')).toHaveClass('clave')
  })

  it('muestra el conteo de documentos y nada de dinero', async () => {
    simular()
    render(
      <MemoryRouter>
        <Lista />
      </MemoryRouter>,
    )
    expect(await screen.findByText('1 documento(s)')).toBeInTheDocument()
    expect(screen.queryByText(/total cobrado/i)).not.toBeInTheDocument()
    expect(screen.queryByRole('columnheader', { name: 'Monto' })).not.toBeInTheDocument()
  })

  it('el PDF de un documento no pagado no se puede descargar', async () => {
    const pendiente = {
      ...documento,
      folio: 'SACAD-2026-00002',
      estado_pago: 'pendiente',
      pdf_disponible: false,
    }
    simular([documento, pendiente])
    render(
      <MemoryRouter>
        <Lista />
      </MemoryRouter>,
    )
    await screen.findByText('SACAD-2026-00002')
    const botones = screen.getAllByRole('button', { name: 'PDF' })
    expect(botones[0]).toBeEnabled() // pagado
    expect(botones[1]).toBeDisabled() // no pagado
    expect(botones[1]).toHaveAttribute('title', expect.stringContaining('esté pagado'))
  })

  it('filtra por tipo de documento', async () => {
    const fetchMock = simular()
    render(
      <MemoryRouter>
        <Lista />
      </MemoryRouter>,
    )
    const filtro = await screen.findByLabelText('Filtrar por tipo de documento')
    expect(
      await screen.findByRole('option', { name: '02 · Constancia de Terminación de Estudios' }),
    ).toBeInTheDocument()
    fireEvent.change(filtro, { target: { value: '2' } })
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([u]) => String(u).includes('tipo=2'))).toBe(true),
    )
  })

  it('los filtros siguen ahí al volver de un documento, y el menú los quita', async () => {
    const pedidas = simular()
    const ultima = () =>
      pedidas.mock.calls.map(([u]) => String(u)).findLast((u) => u.includes('/documentos/'))
    const Volver = () => {
      const ir = useNavigate()
      return <button onClick={() => void ir(-1)}>Volver</button>
    }
    render(
      <MemoryRouter initialEntries={['/documentos?pago=pendiente&pagina=3']}>
        <Link to="/documentos">Menú</Link>
        <Volver />
        <Routes>
          <Route path="documentos" element={<Lista />} />
          <Route path="documento/:folio" element={<p>Detalle</p>} />
        </Routes>
      </MemoryRouter>,
    )
    const abrir = () => screen.findByRole('link', { name: 'SACAD-2026-00001' })
    await abrir()
    expect(ultima()).toBe('/api/documentos/?page=3&estado_pago=pendiente')
    // buscar vuelve a la primera página y conserva el otro filtro
    fireEvent.change(screen.getByLabelText('Buscar'), { target: { value: 'ana ' } })
    await waitFor(() =>
      expect(ultima()).toBe('/api/documentos/?page=1&q=ana&estado_pago=pendiente'),
    )
    expect(screen.getByLabelText('Buscar')).toHaveValue('ana ') // no se come lo que se escribe

    fireEvent.click(await abrir())
    await screen.findByText('Detalle')
    fireEvent.click(screen.getByText('Volver'))
    await abrir()
    expect(screen.getByLabelText('Buscar')).toHaveValue('ana')
    expect(screen.getByLabelText('Filtrar por pago')).toHaveValue('pendiente')

    fireEvent.click(screen.getByText('Menú'))
    await waitFor(() => expect(screen.getByLabelText('Buscar')).toHaveValue(''))
    await waitFor(() => expect(ultima()).toBe('/api/documentos/?page=1'))
    fireEvent.click(screen.getByText('Volver'))
    await waitFor(() => expect(screen.getByLabelText('Buscar')).toHaveValue('ana'))
  })

  it('sin folio se identifica por su código', async () => {
    simular([{ ...documento, folio: null }])
    render(
      <MemoryRouter>
        <Lista />
      </MemoryRouter>,
    )
    const enlace = await screen.findByRole('link', { name: 'ABCD-EFGH-JKMN' })
    expect(enlace).toHaveAttribute('href', '/documento/ABCDEFGHJKMN')
  })
})

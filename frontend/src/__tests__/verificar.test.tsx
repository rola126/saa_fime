import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Verificacion } from '../api/types'
import { normalizarCodigo } from '../api/codigo'
import Verificar from '../pages/Verificar'

const documento = {
  tipo: 'Constancia de Estudios',
  folio: 'FIME-2026-000001',
  codigo: 'ABCD-EFGH-JKMN',
  nombre: 'JUAN PEREZ',
  emisor: 'Facultad de Ingeniería Mecánica y Eléctrica, Unidad Norte',
  fecha: '2026-12-12T18:00:00Z',
  huella_pdf: 'a'.repeat(64),
  detalles: [
    { etiqueta: 'Matrícula', valor: '1234567' },
    { etiqueta: 'Periodo escolar (ej. Agosto – diciembre 2026)', valor: 'Enero-Mayo 2027' },
  ],
}

function respuesta(r: Partial<Verificacion>): Response {
  const base: Verificacion = {
    encontrado: true,
    estado: 'vigente',
    valido: true,
    documento,
    huella: null,
    ...r,
  }
  return new Response(JSON.stringify(base), { status: 200 })
}

function pagina(ruta = '/verificar/abcd-efgh-jkmn') {
  return render(
    <MemoryRouter initialEntries={[ruta]}>
      <Routes>
        <Route path="/verificar" element={<Verificar />} />
        <Route path="/verificar/:codigo" element={<Verificar />} />
      </Routes>
    </MemoryRouter>,
  )
}

afterEach(() => vi.restoreAllMocks())

describe('normalizarCodigo', () => {
  it('acepta guiones, espacios y minúsculas', () => {
    expect(normalizarCodigo(' abcd-efgh jkmn ')).toBe('ABCDEFGHJKMN')
  })
})

describe('Verificar', () => {
  it('consulta el código de la URL y muestra los datos del documento', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(respuesta({}))
    pagina()
    expect(await screen.findByText(/Documento emitido y vigente/)).toBeInTheDocument()
    expect(String(fetchMock.mock.calls[0][0])).toContain('/verificar/ABCDEFGHJKMN/')
    expect(screen.getByText('JUAN PEREZ')).toBeInTheDocument()
    expect(screen.getByText('1234567')).toBeInTheDocument()
    expect(screen.getByText('Periodo escolar')).toBeInTheDocument() // sin el ejemplo del formulario
    expect(screen.getByText('a'.repeat(64))).toBeInTheDocument()
    expect(screen.getByLabelText('Documento original')).toBeInTheDocument()
  })

  it('un código que no existe lo dice sin mostrar datos', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      respuesta({ encontrado: false, estado: 'no_encontrado', valido: false, documento: null }),
    )
    pagina()
    expect(await screen.findByText(/Código no encontrado/)).toBeInTheDocument()
    expect(screen.queryByText('JUAN PEREZ')).toBeNull()
  })

  it('un documento cancelado no es válido ni muestra el original', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      respuesta({ estado: 'cancelado', valido: false }),
    )
    pagina()
    expect(await screen.findByText(/Documento cancelado/)).toBeInTheDocument()
    expect(screen.queryByLabelText('Documento original')).toBeNull()
  })

  it('al subir el PDF original lo reconoce como idéntico', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(respuesta({ huella: 'a'.repeat(64) }))
    const { container } = pagina('/verificar')
    const campo = container.querySelector('input[type=file]') as HTMLInputElement
    const archivo = new File(['%PDF-1.4'], 'constancia.pdf', { type: 'application/pdf' })
    fireEvent.change(campo, { target: { files: [archivo] } })
    expect(await screen.findByText(/el archivo es idéntico al original/)).toBeInTheDocument()
    const [url, init] = fetchMock.mock.calls[0]
    expect(String(url)).toContain('/verificar-archivo/')
    const cuerpo = init?.body as FormData
    expect(cuerpo.get('archivo')).toBeInstanceOf(File)
  })

  it('un PDF modificado no se reconoce y muestra su huella', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      respuesta({
        encontrado: false,
        estado: 'no_encontrado',
        valido: false,
        documento: null,
        huella: 'b'.repeat(64),
      }),
    )
    const { container } = pagina('/verificar')
    const campo = container.querySelector('input[type=file]') as HTMLInputElement
    fireEvent.change(campo, {
      target: { files: [new File(['x'], 'otro.pdf', { type: 'application/pdf' })] },
    })
    expect(await screen.findByText(/Archivo no reconocido/)).toBeInTheDocument()
    await waitFor(() => expect(screen.getByText('b'.repeat(64))).toBeInTheDocument())
  })

  it('avisa si no se pudo consultar', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new Error('sin red'))
    pagina()
    expect(await screen.findByText(/No se pudo consultar/)).toBeInTheDocument()
  })
})

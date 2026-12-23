import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Verificacion } from '../api/types'
import { normalizarCodigo } from '../api/codigo'
import Verificar from '../pages/Verificar'

const documento = {
  tipo: 'Constancia de Estudios',
  folio: 'SACAD-2026-00001',
  codigo: 'ABCD-EFGH-JKMN',
  nombre: 'JUAN PEREZ',
  emisor: 'Facultad de Ingeniería Mecánica y Eléctrica, Unidad Norte',
  fecha: '2026-12-12T18:00:00Z',
  detalles: [
    { etiqueta: 'Matrícula', valor: '1234567' },
    { etiqueta: 'Periodo escolar (ej. Agosto – diciembre 2026)', valor: 'Enero-Mayo 2027' },
  ],
  tiene_foto: false,
}

function respuesta(r: Partial<Verificacion>): Response {
  const base: Verificacion = { encontrado: true, estado: 'vigente', valido: true, documento, ...r }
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
    // El portal muestra datos, no el archivo: ni enlace ni visor del PDF.
    expect(screen.queryByLabelText('Documento original')).toBeNull()
    expect(screen.queryByRole('link')).toBeNull()
  })

  it('si el documento lleva foto, el portal la muestra para comparar', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      respuesta({ documento: { ...documento, tiene_foto: true } }),
    )
    pagina()
    const foto = await screen.findByAltText(/Fotografía de la persona/)
    expect(foto).toHaveAttribute('src', expect.stringContaining('/verificar/ABCDEFGHJKMN/foto/'))
    expect(screen.getByText(/Compare esta fotografía/)).toBeInTheDocument()
    expect(screen.queryByRole('link')).toBeNull() // sigue sin enlace al archivo
  })

  it('sin foto no se muestra ninguna', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(respuesta({}))
    pagina()
    await screen.findByText(/Documento emitido y vigente/)
    expect(screen.queryByAltText(/Fotografía/)).toBeNull()
  })

  it('un documento cancelado con foto no la muestra', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      respuesta({
        estado: 'cancelado',
        valido: false,
        documento: { ...documento, tiene_foto: true },
      }),
    )
    pagina()
    await screen.findByText(/Documento cancelado/)
    expect(screen.queryByAltText(/Fotografía/)).toBeNull()
  })

  it('al escribir el código lo consulta aunque lleve guiones y minúsculas', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(respuesta({}))
    pagina('/verificar')
    fireEvent.change(screen.getByLabelText('Código de verificación'), {
      target: { value: 'abcd-efgh-jkmn' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Verificar' }))
    expect(await screen.findByText(/Documento emitido y vigente/)).toBeInTheDocument()
    expect(String(fetchMock.mock.calls[0][0])).toContain('/verificar/ABCDEFGHJKMN/')
  })

  it('ya no se puede cargar un archivo para verificar', () => {
    const { container } = pagina('/verificar')
    expect(container.querySelector('input[type=file]')).toBeNull()
  })

  it('un código que no existe lo dice sin mostrar datos', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      respuesta({ encontrado: false, estado: 'no_encontrado', valido: false, documento: null }),
    )
    pagina()
    expect(await screen.findByText(/Código no encontrado/)).toBeInTheDocument()
    expect(screen.queryByText('JUAN PEREZ')).toBeNull()
  })

  it('un documento cancelado se muestra como no válido', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      respuesta({ estado: 'cancelado', valido: false }),
    )
    pagina()
    expect(await screen.findByText(/Documento cancelado/)).toBeInTheDocument()
  })

  it('avisa si no se pudo consultar', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new Error('sin red'))
    pagina()
    expect(await screen.findByText(/No se pudo consultar/)).toBeInTheDocument()
  })
})

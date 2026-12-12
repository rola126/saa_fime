import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { FOTO_CALIDAD, FOTO_LADO_MAX, MENSAJE_FOTO_ILEGIBLE, reducirFoto } from '../api/foto'
import FotoCampo from '../components/FotoCampo'

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

function archivo(tipo = 'image/jpeg', nombre = 'foto.jpg') {
  return new File(['contenido'], nombre, { type: tipo })
}

describe('reducirFoto', () => {
  function prepararLienzo(ancho: number, alto: number) {
    const cerrar = vi.fn()
    vi.stubGlobal(
      'createImageBitmap',
      vi.fn().mockResolvedValue({ width: ancho, height: alto, close: cerrar }),
    )
    const ctx = { fillRect: vi.fn(), drawImage: vi.fn(), fillStyle: '' }
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(
      ctx as unknown as CanvasRenderingContext2D,
    )
    const aDataUrl = vi
      .spyOn(HTMLCanvasElement.prototype, 'toDataURL')
      .mockReturnValue('data:image/jpeg;base64,AAAA')
    return { ctx, aDataUrl, cerrar }
  }

  it('reduce una foto grande al lado máximo y la convierte a JPEG', async () => {
    const { ctx, aDataUrl, cerrar } = prepararLienzo(4000, 3000)
    const salida = await reducirFoto(archivo('image/png', 'foto.png'))
    expect(salida).toBe('data:image/jpeg;base64,AAAA')
    const [, , , ancho, alto] = ctx.drawImage.mock.calls[0]
    expect([ancho, alto]).toEqual([FOTO_LADO_MAX, 750]) // 4:3 conservado
    expect(aDataUrl).toHaveBeenCalledWith('image/jpeg', FOTO_CALIDAD)
    expect(ctx.fillRect).toHaveBeenCalled() // fondo blanco antes de dibujar
    expect(cerrar).toHaveBeenCalled()
  })

  it('una foto ya chica no se agranda', async () => {
    const { ctx } = prepararLienzo(600, 800)
    await reducirFoto(archivo())
    const [, , , ancho, alto] = ctx.drawImage.mock.calls[0]
    expect([ancho, alto]).toEqual([600, 800])
  })

  it('rechaza lo que no es una imagen', async () => {
    await expect(reducirFoto(archivo('application/pdf', 'a.pdf'))).rejects.toThrow(
      MENSAJE_FOTO_ILEGIBLE,
    )
  })

  it('si el navegador no puede abrirla, avisa con un mensaje claro', async () => {
    vi.stubGlobal('createImageBitmap', vi.fn().mockRejectedValue(new Error('x')))
    vi.stubGlobal('URL', { ...URL, createObjectURL: () => 'blob:x', revokeObjectURL: () => {} })
    class ImagenRota {
      onerror: (() => void) | null = null
      set src(_: string) {
        queueMicrotask(() => this.onerror?.())
      }
    }
    vi.stubGlobal('Image', ImagenRota)
    await expect(reducirFoto(archivo())).rejects.toThrow(MENSAJE_FOTO_ILEGIBLE)
  })
})

describe('FotoCampo', () => {
  it('sin foto muestra el marco vacío y no ofrece quitar', () => {
    render(<FotoCampo valor="" onChange={() => {}} />)
    expect(screen.getByText('Sin foto')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Quitar/ })).toBeNull()
    expect(screen.getByLabelText(/Fotografía del alumno/)).toHaveAttribute('accept', 'image/*')
  })

  it('con foto la muestra y permite quitarla', () => {
    const onChange = vi.fn()
    render(<FotoCampo valor="data:image/jpeg;base64,AAAA" onChange={onChange} />)
    expect(screen.getByAltText('Vista previa de la fotografía')).toHaveAttribute(
      'src',
      'data:image/jpeg;base64,AAAA',
    )
    fireEvent.click(screen.getByRole('button', { name: 'Quitar fotografía' }))
    expect(onChange).toHaveBeenCalledWith('')
  })

  it('al elegir un archivo entrega la foto ya reducida', async () => {
    vi.stubGlobal('createImageBitmap', vi.fn().mockResolvedValue({ width: 900, height: 1200 }))
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
      fillRect: vi.fn(),
      drawImage: vi.fn(),
    } as unknown as CanvasRenderingContext2D)
    vi.spyOn(HTMLCanvasElement.prototype, 'toDataURL').mockReturnValue(
      'data:image/jpeg;base64,QQ==',
    )
    const onChange = vi.fn()
    render(<FotoCampo valor="" onChange={onChange} />)
    fireEvent.change(screen.getByLabelText(/Fotografía del alumno/), {
      target: { files: [archivo()] },
    })
    await waitFor(() => expect(onChange).toHaveBeenCalledWith('data:image/jpeg;base64,QQ=='))
  })

  it('si el archivo no sirve, avisa y no cambia la foto', async () => {
    const onChange = vi.fn()
    render(<FotoCampo valor="" onChange={onChange} />)
    fireEvent.change(screen.getByLabelText(/Fotografía del alumno/), {
      target: { files: [archivo('application/pdf', 'a.pdf')] },
    })
    expect(await screen.findByRole('alert')).toHaveTextContent(MENSAJE_FOTO_ILEGIBLE)
    expect(onChange).not.toHaveBeenCalled()
  })

  it('muestra el error que devuelve el servidor', () => {
    render(<FotoCampo valor="" error="La fotografía es muy pequeña" onChange={() => {}} />)
    expect(screen.getByRole('alert')).toHaveTextContent('La fotografía es muy pequeña')
  })
})

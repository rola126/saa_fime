import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  FOTO_CALIDAD,
  FOTO_LADO_MAX,
  MENSAJE_CAMARA_SIN_IMAGEN,
  MENSAJE_FOTO_ILEGIBLE,
  TICKET_LADO_MAX,
  fotoDeVideo,
  reducirFoto,
  reducirPapel,
} from '../api/foto'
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

  it('la foto de un papel va reducida; un PDF va tal cual', async () => {
    const { ctx } = prepararLienzo(8000, 6000)
    const chica = new Blob(['chica'], { type: 'image/jpeg' })
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation((listo) => listo(chica))
    expect(await reducirPapel(archivo())).toBe(chica)
    const [, , , ancho, alto] = ctx.drawImage.mock.calls[0]
    expect([ancho, alto]).toEqual([TICKET_LADO_MAX, 1200])
    const pdf = archivo('application/pdf', 'a.pdf')
    expect(await reducirPapel(pdf)).toBe(pdf)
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

function videoDe(ancho: number, alto: number) {
  const video = document.createElement('video')
  Object.defineProperty(video, 'videoWidth', { value: ancho })
  Object.defineProperty(video, 'videoHeight', { value: alto })
  return video
}

function prepararLienzoDeCamara() {
  const ctx = { drawImage: vi.fn() }
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(
    ctx as unknown as CanvasRenderingContext2D,
  )
  const aDataUrl = vi
    .spyOn(HTMLCanvasElement.prototype, 'toDataURL')
    .mockReturnValue('data:image/jpeg;base64,CAM=')
  return { ctx, aDataUrl }
}

describe('fotoDeVideo', () => {
  it('cámara horizontal (4:3): recorta al centro con proporción 5:6', () => {
    const { ctx, aDataUrl } = prepararLienzoDeCamara()
    const salida = fotoDeVideo(videoDe(640, 480))
    expect(salida).toBe('data:image/jpeg;base64,CAM=')
    expect(ctx.drawImage.mock.calls[0].slice(1)).toEqual([120, 0, 400, 480, 0, 0, 400, 480])
    expect(aDataUrl).toHaveBeenCalledWith('image/jpeg', FOTO_CALIDAD)
  })

  it('cámara panorámica (16:9): recorta a lo ancho y reduce al lado máximo', () => {
    const { ctx } = prepararLienzoDeCamara()
    fotoDeVideo(videoDe(1920, 1080))
    const [, sx, sy, sw, sh, , , dw, dh] = ctx.drawImage.mock.calls[0]
    expect([sx, sy, sw, sh]).toEqual([510, 0, 900, 1080])
    expect(Math.max(dw, dh)).toBe(FOTO_LADO_MAX)
    expect(dw / dh).toBeCloseTo(5 / 6, 2)
  })

  it('cámara vertical (celular): conserva más arriba, donde está el rostro', () => {
    const { ctx } = prepararLienzoDeCamara()
    fotoDeVideo(videoDe(480, 640))
    const [, sx, sy, sw, sh] = ctx.drawImage.mock.calls[0]
    expect([sx, sw, sh]).toEqual([0, 480, 576])
    expect(sy).toBeCloseTo(22.4, 1) // 35 % del sobrante (64 px)
  })

  it('sin imagen todavía avisa', () => {
    expect(() => fotoDeVideo(videoDe(0, 0))).toThrow(MENSAJE_CAMARA_SIN_IMAGEN)
  })
})

describe('FotoCampo con cámara', () => {
  function instalarCamara(getUserMedia: () => Promise<unknown>) {
    vi.stubGlobal('navigator', { ...navigator, mediaDevices: { getUserMedia } })
    vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue(undefined)
  }

  function flujoFalso() {
    const detener = vi.fn()
    return { detener, flujo: { getTracks: () => [{ stop: detener }] } }
  }

  /** Avisa que la cámara ya tiene imagen (jsdom no reproduce video de verdad). */
  function conImagen(ancho = 640, alto = 480) {
    const video = screen.getByLabelText('Vista de la cámara')
    Object.defineProperty(video, 'videoWidth', { value: ancho })
    Object.defineProperty(video, 'videoHeight', { value: alto })
    fireEvent.loadedMetadata(video)
  }

  it('sin cámara disponible (conexión no segura) explica por qué y no muestra el botón', () => {
    vi.stubGlobal('navigator', { ...navigator, mediaDevices: undefined })
    render(<FotoCampo valor="" onChange={() => {}} />)
    expect(screen.queryByRole('button', { name: 'Usar cámara' })).toBeNull()
    expect(screen.getByText(/La cámara no está disponible aquí/)).toBeInTheDocument()
    expect(screen.getByLabelText(/Fotografía del alumno/)).toBeInTheDocument() // el archivo sigue
  })

  it('toma la foto con la cámara, la entrega y apaga la cámara', async () => {
    const { detener, flujo } = flujoFalso()
    instalarCamara(() => Promise.resolve(flujo))
    prepararLienzoDeCamara()
    const onChange = vi.fn()
    render(<FotoCampo valor="" onChange={onChange} />)
    fireEvent.click(screen.getByRole('button', { name: 'Usar cámara' }))
    const tomar = await screen.findByRole('button', { name: 'Tomar foto' })
    expect(tomar).toBeDisabled() // todavía sin imagen
    conImagen()
    expect(tomar).toBeEnabled()
    fireEvent.click(tomar)
    expect(onChange).toHaveBeenCalledWith('data:image/jpeg;base64,CAM=')
    await waitFor(() => expect(detener).toHaveBeenCalled())
    expect(screen.queryByLabelText('Vista de la cámara')).toBeNull()
    expect(screen.getByRole('button', { name: 'Usar cámara' })).toBeInTheDocument()
  })

  it('cancelar cierra y apaga la cámara sin cambiar la foto', async () => {
    const { detener, flujo } = flujoFalso()
    instalarCamara(() => Promise.resolve(flujo))
    const onChange = vi.fn()
    render(<FotoCampo valor="" onChange={onChange} />)
    fireEvent.click(screen.getByRole('button', { name: 'Usar cámara' }))
    await screen.findByRole('button', { name: 'Tomar foto' })
    await waitFor(() => expect(screen.getByLabelText('Vista de la cámara')).toBeInTheDocument())
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }))
    expect(onChange).not.toHaveBeenCalled()
    await waitFor(() => expect(detener).toHaveBeenCalled())
  })

  it('si el usuario niega el permiso, lo explica y deja elegir un archivo', async () => {
    instalarCamara(() => Promise.reject(new DOMException('no', 'NotAllowedError')))
    render(<FotoCampo valor="" onChange={() => {}} />)
    fireEvent.click(screen.getByRole('button', { name: 'Usar cámara' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('La cámara está bloqueada')
    expect(screen.queryByRole('button', { name: 'Tomar foto' })).toBeNull()
    expect(screen.getByLabelText(/Fotografía del alumno/)).toBeInTheDocument()
  })

  it('sin cámara en el equipo avisa con un mensaje claro', async () => {
    instalarCamara(() => Promise.reject(new DOMException('no', 'NotFoundError')))
    render(<FotoCampo valor="" onChange={() => {}} />)
    fireEvent.click(screen.getByRole('button', { name: 'Usar cámara' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('No se encontró ninguna cámara')
  })
})

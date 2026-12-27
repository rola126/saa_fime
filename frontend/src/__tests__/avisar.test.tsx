import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { AvisoDePago } from '../api/types'
import Avisar from '../pages/Avisar'

vi.mock('../api/foto', () => ({
  TICKET_LADO_MAX: 1600,
  MENSAJE_FOTO_ILEGIBLE: 'No es una imagen.',
  reducirFoto: (archivo: File, lado: number) =>
    archivo.type === 'image/jpeg'
      ? Promise.resolve(`data:image/jpeg;base64,${archivo.name}${lado}`)
      : Promise.reject(new Error()),
}))

const FICHA: AvisoDePago = {
  referencia: '260525059812013',
  concepto: 'Constancia',
  monto: '80.00',
  vence: '2026-12-23T16:00:00Z',
  avisada: null,
  situacion: 'por_pagar',
  documento: null,
  rechazo: '',
  revisada: '2026-12-20T16:00:00Z',
  objecion: '',
  recibo: false,
  por_entregar: [],
}
const AVISADA: AvisoDePago = {
  ...FICHA,
  avisada: '2026-12-21T16:00:00Z',
  situacion: 'por_rastrear',
}

const respuesta = (cuerpo: object, status = 200) => new Response(JSON.stringify(cuerpo), { status })

/** Abre la página; el servidor contesta la ficha y, al avisar, `alAvisar`. */
function abrir(ruta: string, ficha: Response, alAvisar = respuesta(AVISADA)) {
  const enviados: unknown[] = []
  const pedidas: string[] = []
  vi.spyOn(globalThis, 'fetch').mockImplementation((url, init) => {
    if (String(url).includes('/privacidad/')) return Promise.resolve(respuesta({ aviso: null }))
    pedidas.push(String(url))
    if (init?.method !== 'POST') return Promise.resolve(ficha)
    enviados.push(JSON.parse(init.body as string))
    return Promise.resolve(alAvisar)
  })
  render(
    <MemoryRouter initialEntries={[ruta]}>
      <Routes>
        <Route path="/avisar/:codigo?" element={<Avisar />} />
      </Routes>
    </MemoryRouter>,
  )
  return { enviados, pedidas }
}

afterEach(() => vi.restoreAllMocks())

describe('El alumno avisa que ya pagó', () => {
  it('con el código escrito llega a su ficha y dice que fue por SPEI', async () => {
    const { enviados, pedidas } = abrir('/avisar', respuesta(FICHA))
    fireEvent.change(screen.getByLabelText('Código de tu ficha de pago'), {
      target: { value: 'abcd-efgh-jkmn' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Buscar mi ficha' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Por SPEI, ya transferí' }))
    expect(screen.getByLabelText('Clave de rastreo')).toBeRequired()
    expect(screen.queryByLabelText('Foto de enfrente')).toBeNull()
    fireEvent.change(screen.getByLabelText('Clave de rastreo'), { target: { value: 'MBAN01' } })
    expect(screen.getByLabelText('¿Qué día pagaste?')).toBeRequired()
    fireEvent.change(screen.getByLabelText('¿Qué día pagaste?'), {
      target: { value: '2026-12-20' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Avisar que ya pagué' }))
    // En revisión no es pagada, y ya no se puede avisar otra vez.
    expect(await screen.findByText(/En revisión.*Todavía no es un comprobante/)).toBeInTheDocument()
    expect(screen.queryByText('La Facultad revisó tu pago')).toBeNull()
    expect(screen.queryByRole('heading', { name: '¿Cómo pagaste?' })).toBeNull()
    expect(enviados).toEqual([{ forma: 'spei', folio: 'MBAN01', fecha: '2026-12-20' }])
    expect(pedidas.every((p) => p.endsWith('/pagos/avisos/ABCDEFGHJKMN/'))).toBe(true)
  })

  it('sube su ticket con el folio; si algo está mal, se dice y no se pierde', async () => {
    const { enviados } = abrir(
      '/avisar/ABCDEFGHJKMN',
      respuesta(FICHA),
      respuesta({ folio: ['Escribe solo letras, números y guiones.'] }, 400),
    )
    fireEvent.click(
      await screen.findByRole('button', { name: 'En ventanilla o practicaja, subo mi ticket' }),
    )
    const elegir = (campo: HTMLElement, nombre: string, type: string) =>
      fireEvent.change(campo, { target: { files: [new File(['x'], nombre, { type })] } })
    const enfrente = screen.getByLabelText('Foto de enfrente')
    expect(enfrente).toHaveAccessibleDescription(/por atrás.*matrícula.*por enfrente/)
    elegir(enfrente, 'a', 'application/pdf')
    expect(await screen.findByText('No es una imagen.')).toBeInTheDocument()
    elegir(enfrente, 'a', 'image/jpeg')
    elegir(screen.getByLabelText(/^Foto de atrás/), 'b', 'image/jpeg')
    expect(await screen.findAllByRole('img', { name: /^Vista previa/ })).toHaveLength(2)
    fireEvent.change(screen.getByLabelText('Folio del ticket'), { target: { value: 'T/45' } })
    fireEvent.change(screen.getByLabelText('¿Qué día pagaste?'), {
      target: { value: '2026-12-21' },
    })
    fireEvent.submit(screen.getByRole('form', { name: 'Avisar que ya pagué' }))
    expect(await screen.findByText(/solo letras, números y guiones/)).toBeInTheDocument()
    expect(screen.getByLabelText('Folio del ticket')).toHaveValue('T/45')
    expect(enviados).toEqual([
      {
        forma: 'ticket',
        folio: 'T/45',
        fecha: '2026-12-21',
        fotos: ['data:image/jpeg;base64,a1600', 'data:image/jpeg;base64,b1600'],
      },
    ])
  })

  it('si se rechazó, lee por qué y puede avisar otra vez', async () => {
    abrir('/avisar/ABCDEFGHJKMN', respuesta({ ...FICHA, rechazo: 'La foto no se lee.' }))
    expect(await screen.findByText('La foto no se lee.')).toBeInTheDocument()
    expect(screen.getByText('No pudimos validar tu pago')).toBeInTheDocument()
    expect(screen.getByText('Avísanos otra vez')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: '¿Cómo pagaste?' })).toBeInTheDocument()
    expect(screen.getByText(/ventanilla de tu secretaria/)).toBeInTheDocument()
  })

  it('una pagada ya no pide avisar', async () => {
    abrir('/avisar/ABCDEFGHJKMN', respuesta({ ...FICHA, situacion: 'pagada' }))
    expect(await screen.findByText('La Facultad revisó tu pago')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Tu pago')
    expect(screen.queryByText('Avisaste que ya pagaste')).toBeNull() // la confirmaron sin aviso
    expect(screen.queryByRole('heading', { name: '¿Cómo pagaste?' })).toBeNull()
  })

  it('ya pagó y falta su documento: se le dice, y que lo descarga aquí', async () => {
    const debe = { ...FICHA, situacion: 'pagada', por_entregar: ['Constancia', 'Constancia'] }
    abrir('/avisar/ABCDEFGHJKMN', respuesta(debe))
    expect(await screen.findByText(/Falta entregarte: Constancia \(2\)/)).toHaveTextContent(
      'aquí la vas a descargar',
    )
    cleanup()
    // con su código solo se descarga uno: el otro se le da en ventanilla
    const uno = { nombre: 'Constancia', listo: true }
    abrir(
      '/avisar/ABCDEFGHJKMN',
      respuesta({ ...debe, documento: uno, por_entregar: ['Constancia'] }),
    )
    expect(await screen.findByText(/Falta entregarte: Constancia/)).toHaveTextContent('ventanilla')
  })

  it('descarga su documento solo cuando ya está listo', async () => {
    const documento = { nombre: 'Constancia de estudios', listo: false }
    abrir('/avisar/ABCDEFGHJKMN', respuesta({ ...AVISADA, documento }))
    expect(await screen.findByText(/Aquí vas a descargar: Constancia/)).toBeInTheDocument()
    expect(screen.queryByRole('link')).toBeNull()
    cleanup()
    const listo = {
      ...AVISADA,
      situacion: 'pagada',
      documento: { ...documento, listo: true },
      recibo: true,
    }
    abrir('/avisar/ABCDEFGHJKMN', respuesta(listo))
    const enlace = await screen.findByRole('link', { name: 'Descargar Constancia de estudios' })
    expect(enlace.getAttribute('href')).toMatch(/\/pagos\/avisos\/ABCDEFGHJKMN\/documento\/$/)
    const recibo = screen.getByRole('link', { name: 'Descargar tu recibo oficial' })
    expect(recibo.getAttribute('href')).toMatch(/\/pagos\/avisos\/ABCDEFGHJKMN\/recibo\/$/)
  })

  it('primero valida lo que le cargó otra persona, o dice qué está mal', async () => {
    const mal = respuesta({ ...FICHA, objecion: 'Yo no pedí esto' })
    const { enviados, pedidas } = abrir(
      '/avisar/ABCDEFGHJKMN',
      respuesta({ ...FICHA, revisada: null }),
      mal,
    )
    expect(await screen.findByText('Falta que valides tu ficha')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: '¿Cómo pagaste?' })).toBeNull()
    expect(screen.queryByRole('link')).toBeNull() // la ficha, cuando esté bien
    fireEvent.click(screen.getByRole('button', { name: 'Algo está mal' }))
    fireEvent.change(screen.getByLabelText('¿Qué está mal?'), {
      target: { value: 'Yo no pedí esto' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Avisar a la Facultad' }))
    expect(await screen.findByText('Nos dijiste que algo está mal')).toBeInTheDocument()
    expect(screen.getByText('Yo no pedí esto')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: '¿Cómo pagaste?' })).toBeNull()
    expect(enviados).toEqual([{ objecion: 'Yo no pedí esto' }])
    expect(pedidas[1]).toMatch(/\/pagos\/avisos\/ABCDEFGHJKMN\/revision\/$/)

    cleanup()
    const bien = respuesta(FICHA)
    const otra = abrir('/avisar/ABCDEFGHJKMN', respuesta({ ...FICHA, revisada: null }), bien)
    fireEvent.click(await screen.findByRole('button', { name: 'Sí, está bien' }))
    expect(await screen.findByRole('heading', { name: '¿Cómo pagaste?' })).toBeInTheDocument()
    expect(otra.enviados).toEqual([{ objecion: '' }])
    const hoja = screen.getByRole('link', { name: 'Ver mi ficha para pagar' })
    expect(hoja.getAttribute('href')).toMatch(/\/pagos\/avisos\/ABCDEFGHJKMN\/ficha\/$/)
  })

  it('un código que no existe se dice, y se puede corregir', async () => {
    abrir('/avisar/ABCD', respuesta({ detail: 'No encontrado.' }, 404))
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent(/No encontramos/))
    expect(screen.getByLabelText('Código de tu ficha de pago')).toHaveValue('ABCD')
  })
})

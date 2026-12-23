import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import EnviarDocumento from '../components/EnviarDocumento'
import type { Documento } from '../api/types'

const doc = {
  folio: 'SACAD-2026-00001',
  tipo: 'Constancia de Estudios',
  pdf_disponible: true,
} as Documento

function respuesta(cuerpo: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(cuerpo), { status }))
}

afterEach(() => vi.restoreAllMocks())

describe('EnviarDocumento · correo', () => {
  const campo = () => screen.getByLabelText('Correo del destinatario')
  const escribir = (valor: string) => fireEvent.change(campo(), { target: { value: valor } })
  const enviar = () => fireEvent.click(screen.getByRole('button', { name: 'Enviar por correo' }))

  it('solo se escribe lo de antes del @: el dominio va fijo y se ve a quién se manda', () => {
    render(<EnviarDocumento doc={doc} correoConfigurado />)
    expect(screen.getByText('@uadec.edu.mx')).toBeInTheDocument()
    expect(campo()).toHaveAttribute('placeholder', 'nombre.apellido')
    escribir('Juan.Perez')
    expect(screen.getByText('Se enviará a juan.perez@uadec.edu.mx')).toBeInTheDocument()
  })

  it('manda el correo completo al servidor y confirma', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockImplementation(() => respuesta({ detail: 'Se envió el documento a a@uadec.edu.mx.' }))
    render(<EnviarDocumento doc={doc} correoConfigurado />)
    escribir(' Juan.Perez ')
    enviar()
    expect(await screen.findByRole('status')).toHaveTextContent('Se envió el documento a')
    const [url, init] = fetchMock.mock.calls[0]
    expect(String(url)).toContain('/documentos/SACAD-2026-00001/correo/')
    expect(JSON.parse(String(init?.body))).toEqual({ correo: 'juan.perez@uadec.edu.mx' })
    expect(campo()).toHaveValue('')
  })

  it('si pegan la dirección completa del dominio, no se duplica el dominio', () => {
    render(<EnviarDocumento doc={doc} correoConfigurado />)
    escribir('juan.perez@uadec.edu.mx')
    expect(campo()).toHaveValue('juan.perez')
  })

  it('una dirección de otro dominio pegada no se cambia en silencio ni se envía', () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch')
    render(<EnviarDocumento doc={doc} correoConfigurado />)
    for (const ajena of [
      'a@gmail.com',
      'a@uadec.edu.mx.evil.com',
      'a@mail.uadec.edu.mx',
      'uadec.edu.mx@gmail.com',
    ]) {
      escribir(ajena)
      expect(campo(), ajena).toHaveValue(ajena)
      fireEvent.submit(campo().closest('form')!)
      expect(screen.getByRole('alert'), ajena).toHaveTextContent('antes del @')
    }
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('usa el dominio que indique el servidor', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockImplementation(() => respuesta({ detail: 'Se envió el documento a x@fime.test.' }))
    render(<EnviarDocumento doc={doc} correoConfigurado dominioCorreo="fime.test" />)
    expect(screen.getByText('@fime.test')).toBeInTheDocument()
    escribir('X')
    enviar()
    expect(await screen.findByRole('status')).toBeInTheDocument()
    expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toEqual({ correo: 'x@fime.test' })
  })

  it('si el servidor lo rechaza, muestra su motivo', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(() =>
      respuesta({ detail: 'No se pudo enviar el correo. Revisa la dirección.' }, 502),
    )
    render(<EnviarDocumento doc={doc} correoConfigurado />)
    escribir('juan')
    enviar()
    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo enviar el correo')
  })

  it('si la dirección no es válida para el servidor, muestra ese error', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(() =>
      respuesta({ correo: ['Introduzca una dirección de correo electrónico válida.'] }, 400),
    )
    render(<EnviarDocumento doc={doc} correoConfigurado />)
    escribir('juan')
    enviar()
    expect(await screen.findByRole('alert')).toHaveTextContent('dirección de correo')
  })

  it('sin correo configurado en el servidor lo explica y no ofrece el envío', () => {
    render(<EnviarDocumento doc={doc} correoConfigurado={false} />)
    expect(screen.queryByRole('button', { name: 'Enviar por correo' })).toBeNull()
    expect(screen.getByText(/El envío por correo no está activado/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Abrir WhatsApp' })).toBeInTheDocument()
  })
})

describe('EnviarDocumento · WhatsApp', () => {
  it('abre la conversación con el mensaje escrito (sin pasar por el servidor)', () => {
    const abrir = vi.spyOn(window, 'open').mockReturnValue(null)
    const fetchMock = vi.spyOn(globalThis, 'fetch')
    render(<EnviarDocumento doc={doc} correoConfigurado />)
    fireEvent.change(screen.getByLabelText('Número de WhatsApp'), {
      target: { value: '866 123 4567' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Abrir WhatsApp' }))
    const [url, destino, opciones] = abrir.mock.calls[0]
    expect(String(url)).toMatch(/^https:\/\/wa\.me\/528661234567\?text=/)
    expect(decodeURIComponent(String(url))).toContain('SACAD-2026-00001')
    expect(destino).toBe('_blank')
    expect(opciones).toContain('noopener')
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('con un número inválido avisa y no abre nada', () => {
    const abrir = vi.spyOn(window, 'open').mockReturnValue(null)
    render(<EnviarDocumento doc={doc} correoConfigurado />)
    fireEvent.change(screen.getByLabelText('Número de WhatsApp'), { target: { value: '12345' } })
    fireEvent.click(screen.getByRole('button', { name: 'Abrir WhatsApp' }))
    expect(screen.getByRole('alert')).toHaveTextContent('10 dígitos')
    expect(abrir).not.toHaveBeenCalled()
  })
})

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
  it('manda el correo al servidor y confirma', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockImplementation(() => respuesta({ detail: 'Se envió el documento a a@uadec.edu.mx.' }))
    render(<EnviarDocumento doc={doc} correoConfigurado />)
    fireEvent.change(screen.getByLabelText('Correo del destinatario'), {
      target: { value: ' a@uadec.edu.mx ' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Enviar por correo' }))
    expect(await screen.findByRole('status')).toHaveTextContent(
      'Se envió el documento a a@uadec.edu.mx.',
    )
    const [url, init] = fetchMock.mock.calls[0]
    expect(String(url)).toContain('/documentos/SACAD-2026-00001/correo/')
    expect(JSON.parse(String(init?.body))).toEqual({ correo: 'a@uadec.edu.mx' })
    expect(screen.getByLabelText('Correo del destinatario')).toHaveValue('')
  })

  it('no deja enviar a una dirección de otro dominio ni llama al servidor', () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch')
    render(<EnviarDocumento doc={doc} correoConfigurado />)
    for (const ajeno of [
      'a@gmail.com',
      'a@uadec.edu.mx.evil.com',
      'a@mail.uadec.edu.mx',
      'uadec.edu.mx@gmail.com',
    ]) {
      fireEvent.change(screen.getByLabelText('Correo del destinatario'), {
        target: { value: ajeno },
      })
      fireEvent.submit(screen.getByLabelText('Correo del destinatario').closest('form')!)
      expect(screen.getByRole('alert'), ajeno).toHaveTextContent('@uadec.edu.mx')
    }
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('acepta mayúsculas y usa el dominio que indique el servidor', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockImplementation(() => respuesta({ detail: 'Se envió el documento a x@fime.test.' }))
    render(<EnviarDocumento doc={doc} correoConfigurado dominioCorreo="fime.test" />)
    expect(screen.getByLabelText('Correo del destinatario')).toHaveAttribute(
      'placeholder',
      'nombre@fime.test',
    )
    fireEvent.change(screen.getByLabelText('Correo del destinatario'), {
      target: { value: 'X@FIME.TEST' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Enviar por correo' }))
    expect(await screen.findByRole('status')).toBeInTheDocument()
    expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toEqual({ correo: 'X@FIME.TEST' })
  })

  it('si el servidor lo rechaza, muestra su motivo', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(() =>
      respuesta({ detail: 'No se pudo enviar el correo. Revisa la dirección.' }, 502),
    )
    render(<EnviarDocumento doc={doc} correoConfigurado />)
    fireEvent.change(screen.getByLabelText('Correo del destinatario'), {
      target: { value: 'a@uadec.edu.mx' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Enviar por correo' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo enviar el correo')
  })

  it('si la dirección no es válida para el servidor, muestra ese error', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(() =>
      respuesta({ correo: ['Introduzca una dirección de correo electrónico válida.'] }, 400),
    )
    render(<EnviarDocumento doc={doc} correoConfigurado />)
    fireEvent.change(screen.getByLabelText('Correo del destinatario'), {
      target: { value: 'a@uadec.edu.mx' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Enviar por correo' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('dirección de correo')
  })

  it('sin correo configurado en el servidor lo explica y no ofrece el envío', () => {
    render(<EnviarDocumento doc={doc} correoConfigurado={false} />)
    expect(screen.queryByRole('button', { name: 'Enviar por correo' })).toBeNull()
    expect(screen.getByText(/no está configurado en el servidor/)).toBeInTheDocument()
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

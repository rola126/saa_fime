import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import Avisos from '../components/administracion/Avisos'
import CuentaDeBanco from '../pages/administracion/CuentaDeBanco'

const CUENTA = { beneficiario: 'FACULTAD FICTICIA', numero: '0000000000', clabe: '1' }
const NUEVA = { ...CUENTA, clabe: '072000000000000009' }

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

function escribir(etiqueta: string | RegExp, value: string) {
  fireEvent.change(screen.getByLabelText(etiqueta), { target: { value } })
}

it('pide el código para cambiar la cuenta, y avisa mientras falte', async () => {
  let guardada = false
  const enviadas: unknown[] = []
  vi.spyOn(globalThis, 'fetch').mockImplementation((_, init) => {
    let [cuerpo, status]: [object, number] = guardada
      ? [{ ...NUEVA, lista: true, puesta: '2026-12-28T18:00:00Z', puesta_por: 'jefe' }, 200]
      : [{ ...CUENTA, lista: false, puesta: null, puesta_por: null }, 200]
    if (init?.method === 'POST') {
      const enviado = JSON.parse(String(init.body)) as { codigo: string }
      enviadas.push(enviado)
      guardada = enviado.codigo === '123456'
      if (!guardada) [cuerpo, status] = [{ codigo: 'El código no es correcto.' }, 400]
    }
    return Promise.resolve(new Response(JSON.stringify(cuerpo), { status }))
  })
  render(
    <Avisos>
      <CuentaDeBanco />
    </Avisos>,
  )
  expect(await screen.findByText(/Falta la cuenta, o tiene un dato mal/)).toBeInTheDocument()
  const guardar = () => screen.getByRole('button', { name: 'Guardar' })
  expect(guardar()).toBeDisabled() // no ha cambiado nada
  escribir('CLABE', NUEVA.clabe)
  escribir(/^Código de 6 dígitos/, '000000')
  fireEvent.click(guardar())
  expect(await screen.findByText('El código no es correcto.')).toBeInTheDocument()
  expect(screen.getByLabelText('CLABE')).toHaveValue(NUEVA.clabe) // no se pierde lo escrito
  escribir(/^Código de 6 dígitos/, '123456')
  fireEvent.click(guardar())
  expect(await screen.findByText('jefe')).toBeInTheDocument()
  expect(enviadas[1]).toEqual({ ...NUEVA, codigo: '123456' })
  expect(screen.queryByText(/Falta la cuenta/)).not.toBeInTheDocument()
  expect(screen.getByLabelText(/^Código de 6 dígitos/)).toHaveValue('')
})

import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import Servicios from '../pages/Servicios'

function abrir(cuerpo: object, status = 200) {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify(cuerpo), { status }))
  render(
    <MemoryRouter>
      <Servicios />
    </MemoryRouter>,
  )
}

afterEach(() => vi.restoreAllMocks())

it('cada quien ve solo los servicios de su perfil, y a dónde ir por ellos', async () => {
  abrir({
    servicios: {
      externo: [{ id: 1, nombre: 'Curso de soldadura', precio: '500.00' }],
      exalumno: [],
    },
    direccion: ['Calle Inventada 1', 'Tel. 000 000 0000'],
  })
  expect(await screen.findByText('Curso de soldadura')).toBeInTheDocument()
  expect(screen.getByText('$500.00')).toBeInTheDocument()
  expect(screen.getByText('Tel. 000 000 0000')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Soy exalumno' }))
  expect(screen.queryByText('Curso de soldadura')).toBeNull()
  expect(screen.getByText('Por ahora no hay servicios publicados aquí.')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Soy alumno' })).toHaveAttribute('href', '/alumnos')
})

it('con el módulo apagado dice que está cerrada', async () => {
  abrir({ detail: 'Cerrada' }, 404)
  expect(await screen.findByRole('alert')).toHaveTextContent('cerrada por ahora')
})

import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { borrarSesion, guardarSesion } from '../api/client'
import { AuthProvider } from '../auth/AuthContext'
import Layout from '../components/Layout'
import Emitir from '../pages/Emitir'
import Login from '../pages/Login'

const json = (cuerpo: unknown, status = 200) => new Response(JSON.stringify(cuerpo), { status })

/** Servidor con sesión que se puede vencer; entrar de nuevo la vuelve a abrir. */
function servidor() {
  const estado = { vencida: false, login: 200, usuario: 'sec1' }
  vi.spyOn(globalThis, 'fetch').mockImplementation((entrada) => {
    const url = String(entrada)
    if (url.includes('/auth/login/')) {
      if (estado.login !== 200) return Promise.resolve(json({}, estado.login))
      estado.vencida = false
      return Promise.resolve(json({ access: 'a', refresh: 'r' }))
    }
    if (estado.vencida) return Promise.resolve(json({ code: 'token_not_valid' }, 401))
    if (url.includes('/auth/yo/')) return Promise.resolve(json({ username: estado.usuario }))
    if (url.includes('/tipos/'))
      return Promise.resolve(json([{ id: 1, clave: '01', nombre: 'Constancia', campos: [] }]))
    if (url.includes('/carreras/')) return Promise.resolve(json([]))
    return Promise.resolve(json({}, 404))
  })
  return estado
}

function abrir(ruta: string) {
  render(
    <MemoryRouter initialEntries={[ruta]}>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route element={<Layout />}>
            <Route index element={<p>Inicio</p>} />
            <Route path="emitir" element={<Emitir />} />
          </Route>
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  )
}

function entrar() {
  fireEvent.change(screen.getByLabelText('Usuario'), { target: { value: 'sec1' } })
  fireEvent.change(screen.getByLabelText('Contraseña'), { target: { value: 'x' } })
  fireEvent.click(screen.getByRole('button', { name: 'Entrar' }))
}

afterEach(() => {
  vi.restoreAllMocks()
  borrarSesion()
})

describe('sesión caducada', () => {
  it('pide entrar de nuevo sin perder lo escrito', async () => {
    guardarSesion('a', 'r')
    const estado = servidor()
    abrir('/emitir')
    await screen.findByText('Constancia', {}, { timeout: 5000 })
    const nombre = screen.getByLabelText('Nombre completo')
    fireEvent.change(nombre, { target: { value: 'Juan Perez' } })

    estado.vencida = true
    fireEvent.change(screen.getByLabelText('Matrícula'), { target: { value: '1' } })
    fireEvent.blur(screen.getByLabelText('Matrícula'))
    expect(await screen.findByText(/Tu sesión terminó/)).toBeInTheDocument()

    entrar()
    await waitFor(() => expect(screen.queryByText(/Tu sesión terminó/)).not.toBeInTheDocument())
    expect(screen.getByLabelText('Nombre completo')).toBe(nombre)
    expect(nombre).toHaveValue('Juan Perez')
  })

  it('otra persona que entra no hereda lo escrito', async () => {
    guardarSesion('a', 'r')
    const estado = servidor()
    abrir('/emitir')
    await screen.findByText('Constancia', {}, { timeout: 5000 })
    fireEvent.change(screen.getByLabelText('Nombre completo'), { target: { value: 'Juan' } })
    estado.vencida = true
    fireEvent.change(screen.getByLabelText('Matrícula'), { target: { value: '1' } })
    fireEvent.blur(screen.getByLabelText('Matrícula'))
    await screen.findByText(/Tu sesión terminó/)

    estado.usuario = 'sec2'
    entrar()
    await screen.findByText('sec2')
    expect(screen.getByLabelText('Nombre completo')).toHaveValue('')
  })

  it('si no había nada escrito, la pantalla se vuelve a cargar al entrar', async () => {
    guardarSesion('a', 'r')
    const estado = servidor()
    abrir('/')
    await screen.findByText('Inicio')
    estado.vencida = true
    fireEvent.click(screen.getByRole('link', { name: 'Nuevo documento' }))
    expect(await screen.findByText(/Tu sesión terminó/)).toBeInTheDocument()

    entrar()
    expect(await screen.findByText('Constancia', {}, { timeout: 5000 })).toBeInTheDocument()
    expect(screen.queryByText('No se pudieron cargar los catálogos.')).not.toBeInTheDocument()
  })
})

describe('Login', () => {
  it.each([
    [401, 'Usuario o contraseña incorrectos.'],
    [502, /No se pudo conectar con el sistema/],
  ])('con un %i dice lo que de verdad pasó', async (status, mensaje) => {
    const estado = servidor()
    estado.vencida = true
    estado.login = status
    abrir('/login')
    await screen.findByLabelText('Usuario')
    entrar()
    expect(await screen.findByText(mensaje)).toBeInTheDocument()
  })
})

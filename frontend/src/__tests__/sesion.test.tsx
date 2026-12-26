import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, borrarSesion, guardarSesion } from '../api/client'
import { AuthProvider } from '../auth/AuthContext'
import Layout from '../components/Layout'
import Emitir from '../pages/Emitir'
import Login from '../pages/Login'

const json = (cuerpo: unknown, status = 200) => new Response(JSON.stringify(cuerpo), { status })

/** Servidor con sesión que se puede vencer; entrar de nuevo la vuelve a abrir. */
function servidor() {
  const estado = {
    vencida: false,
    login: 200,
    /** Lo que contesta la renovación de la sesión; 0 = sin red. */
    renovacion: 200,
    usuario: 'sec1',
    es_admin: false,
    modulos: ['tramites', 'mantenimiento'],
    /** Lo que contesta la entrada mientras no llegue un código. */
    falta: null as object | null,
  }
  vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
    const url = String(entrada)
    if (url.includes('/auth/login/')) {
      if (estado.login !== 200) return Promise.resolve(json({}, estado.login))
      const { codigo } = JSON.parse(String(init?.body)) as { codigo: string }
      if (estado.falta && !codigo) return Promise.resolve(json(estado.falta))
      if (estado.falta && codigo !== '123456')
        return Promise.resolve(json({ codigo: ['El código no es correcto.'] }, 400))
      estado.vencida = false
      return Promise.resolve(json({ access: 'a', refresh: 'r' }))
    }
    if (url.includes('/auth/refresh/') && estado.renovacion === 0)
      return Promise.reject(new TypeError('Failed to fetch'))
    if (url.includes('/auth/refresh/') && estado.renovacion !== 200)
      return Promise.resolve(json({}, estado.renovacion))
    if (estado.vencida) return Promise.resolve(json({ code: 'token_not_valid' }, 401))
    if (url.includes('/auth/refresh/')) return Promise.resolve(json({ access: 'a' }))
    if (url.includes('/auth/yo/'))
      return Promise.resolve(
        json({ username: estado.usuario, es_admin: estado.es_admin, modulos: estado.modulos }),
      )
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
            <Route index element={<p>Pantalla de inicio</p>} />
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
    await screen.findByText('Pantalla de inicio')
    estado.vencida = true
    fireEvent.click(screen.getByRole('link', { name: 'Nuevo documento' }))
    expect(await screen.findByText(/Tu sesión terminó/)).toBeInTheDocument()

    entrar()
    expect(await screen.findByText('Constancia', {}, { timeout: 5000 })).toBeInTheDocument()
    expect(screen.queryByText('No se pudieron cargar los catálogos.')).not.toBeInTheDocument()
  })
})

describe('al recargar la página', () => {
  /** Como tras recargar: solo queda el token guardado, y sin renovarlo `/auth/yo/` da 401. */
  function recargarCon(renovacion: number) {
    sessionStorage.setItem('refresh_token', 'r')
    const estado = servidor()
    estado.vencida = true
    estado.renovacion = renovacion
    abrir('/')
    return estado
  }

  it.each([429, 500, 502, 0])(
    'si el servidor falla (%i) conserva la sesión y deja reintentar',
    async (status) => {
      const estado = recargarCon(status)
      const boton = await screen.findByRole('button', { name: 'Reintentar' })
      expect(screen.queryByText('Entra al sistema')).not.toBeInTheDocument()

      fireEvent.click(boton)
      expect(boton).toBeDisabled()
      await waitFor(() => expect(boton).toBeEnabled())
      expect(sessionStorage.getItem('refresh_token')).toBe('r')

      estado.vencida = false
      estado.renovacion = 200
      fireEvent.click(boton)
      expect(await screen.findByText('Pantalla de inicio')).toBeInTheDocument()
    },
  )

  it('con un 401 pide entrar de nuevo, también al reintentar', async () => {
    const estado = recargarCon(500)
    const boton = await screen.findByRole('button', { name: 'Reintentar' })
    estado.renovacion = 401
    fireEvent.click(boton)
    expect(await screen.findByText('Entra al sistema')).toBeInTheDocument()
    expect(sessionStorage.getItem('refresh_token')).toBeNull()
  })

  it('con un 401 desde el principio va directo a la entrada', async () => {
    recargarCon(401)
    expect(await screen.findByText('Entra al sistema')).toBeInTheDocument()
    expect(sessionStorage.getItem('refresh_token')).toBeNull()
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

  it('pide el código de la app y no entra con uno equivocado', async () => {
    const estado = servidor()
    estado.vencida = true
    estado.falta = { falta_codigo: true, configurar: null }
    abrir('/login')
    await screen.findByLabelText('Usuario')
    entrar()
    const escribir = async (codigo: string) => {
      fireEvent.change(await screen.findByLabelText('Código de 6 dígitos'), {
        target: { value: codigo },
      })
      fireEvent.click(screen.getByRole('button', { name: 'Entrar' }))
    }
    await escribir('000000')
    expect(await screen.findByText('El código no es correcto.')).toBeInTheDocument()
    expect(screen.getByLabelText('Código de 6 dígitos')).toHaveValue('')
    await escribir('123456')
    expect(await screen.findByText('Pantalla de inicio')).toBeInTheDocument()
  })

  it('la primera vez muestra cómo configurar la app', async () => {
    const estado = servidor()
    estado.vencida = true
    estado.falta = { falta_codigo: true, configurar: { clave: 'ABCDEFGH', qr: ['10', '01'] } }
    abrir('/login')
    await screen.findByLabelText('Usuario')
    entrar()
    expect(await screen.findByRole('img', { name: /Código QR/ })).toBeInTheDocument()
    expect(screen.getByText('ABCD EFGH')).toBeInTheDocument()
  })
})

describe('menú', () => {
  it.each([
    [true, 1],
    [false, 0],
  ])('la configuración solo la ve el administrador (%s)', async (es_admin, veces) => {
    guardarSesion('a', 'r')
    servidor().es_admin = es_admin
    abrir('/')
    await screen.findByText('Pantalla de inicio')
    const modulos = within(screen.getByRole('navigation', { name: 'Módulos' }))
    expect(modulos.getByRole('link', { name: 'Mantenimiento' })).toBeInTheDocument()
    expect(modulos.queryAllByRole('link', { name: 'Configuración' })).toHaveLength(veces)
    expect(screen.queryAllByRole('link', { name: 'Bitácora' })).toHaveLength(veces)
    expect(screen.queryAllByRole('link', { name: /Panel avanzado/ })).toHaveLength(veces)
  })

  it('un módulo apagado no sale en el menú ni abre su pantalla', async () => {
    guardarSesion('a', 'r')
    servidor().modulos = ['mantenimiento']
    abrir('/emitir')
    expect(await screen.findByText(/Este módulo está apagado/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Trámites' })).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Nombre completo')).not.toBeInTheDocument()
  })
})

describe('contraseña cambiada en otro lado', () => {
  it('si la sesión renovada tampoco sirve, pide entrar de nuevo', async () => {
    guardarSesion('a', 'r')
    servidor()
    abrir('/')
    await screen.findByText('Pantalla de inicio')
    vi.spyOn(globalThis, 'fetch').mockImplementation((entrada) =>
      Promise.resolve(
        String(entrada).includes('/auth/refresh/') ? json({ access: 'b' }) : json({}, 401),
      ),
    )
    await expect(api.get('/tipos/')).rejects.toThrow()
    expect(await screen.findByText(/Tu sesión terminó/)).toBeInTheDocument()
  })
})

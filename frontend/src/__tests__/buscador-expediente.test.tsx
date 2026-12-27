import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Perfil } from '../api/types'
import AvisoWhatsapp from '../components/AvisoWhatsapp'
import BuscadorGlobal from '../components/BuscadorGlobal'
import { NINGUNO } from '../modulos'
import Avisar from '../pages/Avisar'
import Expediente from '../pages/Expediente'

let perfil: Perfil = {
  username: 'admin',
  es_admin: true,
  modulos: ['tramites', 'pagos', 'solicitudes', 'laboratorios'],
  permisos: { ...NINGUNO, usa_tramites: true, usa_pagos: true },
} as unknown as Perfil

vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))

function json(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('BuscadorGlobal, Expediente, SPEI y WhatsApp', () => {
  it('busca tras pausa con Ctrl+K y muestra resultados agrupados', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input)
      if (url.includes('/api/buscar/')) {
        return json({
          resultados: [
            {
              grupo: 'Alumnos',
              titulo: 'ANA PEÑA RUIZ',
              detalle: '25059812 · ISC',
              ruta: '/expediente/25059812',
            },
          ],
        })
      }
      return json({})
    })

    render(
      <MemoryRouter>
        <BuscadorGlobal />
      </MemoryRouter>,
    )

    const entrada = screen.getByLabelText('Buscar en todo el sistema')
    fireEvent.keyDown(window, { key: 'k', ctrlKey: true })
    expect(document.activeElement).toBe(entrada)
    fireEvent.change(entrada, { target: { value: 'ana' } })
    expect(await screen.findByText('ANA PEÑA RUIZ')).toBeInTheDocument()
    expect(screen.getByText('Alumnos')).toBeInTheDocument()
    expect(fetchSpy).toHaveBeenCalled()

    // Al borrar menos de 2 caracteres, limpia resultados.
    fireEvent.change(entrada, { target: { value: 'a' } })
    expect(screen.queryByText('ANA PEÑA RUIZ')).not.toBeInTheDocument()
  })

  it('Expediente muestra pestañas según los módulos recibidos', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      json({
        alumno: {
          matricula: '25059812',
          nombre: 'ANA PEÑA RUIZ',
          carrera: 'ISC',
          plan: 'A14',
          semestre: 3,
          estado: 'activo',
          situacion: 'regular',
          correo: 'ana@uadec.edu.mx',
        },
        pagos: {
          total_debe: '400.00',
          revisado: true,
          pendientes: [
            {
              id: 1,
              concepto: 'Cuota interna',
              de: '2027-1',
              saldo: '400.00',
              limite: '2027-01-31',
              situacion: 'pendiente',
            },
          ],
          total_pagado: '0.00',
          conciliado: '0.00',
          ultimos_pagos: [],
          fichas_activas: [],
        },
        documentos: [],
        prestamos: [
          {
            id: 5,
            material: 'Multímetro Fluke',
            taller: 'Electrónica',
            cantidad: 1,
            fecha_prestamo: '2027-01-10T12:00:00Z',
            fecha_limite: '2027-01-15',
            estado: 'prestado',
          },
        ],
      }),
    )

    render(
      <MemoryRouter initialEntries={['/expediente/25059812']}>
        <Routes>
          <Route path="/expediente/:matricula" element={<Expediente />} />
        </Routes>
      </MemoryRouter>,
    )

    expect(await screen.findByText('ANA PEÑA RUIZ')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('tab', { name: 'Adeudos y pagos' }))
    expect(screen.getByText('Cuota interna')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('tab', { name: /Laboratorios/ }))
    expect(screen.getByText('Multímetro Fluke')).toBeInTheDocument()
  })

  it('Avisar ofrece botones para copiar CLABE y monto exacto', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText },
      configurable: true,
    })

    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      json({
        referencia: '270125059812015',
        pagador: 'ANA PEÑA',
        concepto: 'Constancia',
        renglones: [{ concepto: 'Constancia', cantidad: 1, precio: '80.00', importe: '80.00' }],
        monto: '80.00',
        vence: '2027-01-31T23:59:59Z',
        situacion: 'por_pagar',
        revisa: false,
        revisada: '2027-01-10T10:00:00Z',
        objecion: '',
        avisada: null,
        rechazo: '',
        documento: null,
        recibo: null,
        por_entregar: [],
        cuenta: {
          beneficiario: 'FIME PRUEBA',
          numero: '0123456789',
          clabe: '072000000000000009',
        },
      }),
    )

    render(
      <MemoryRouter initialEntries={['/avisar/ABCDEFGHJKMN']}>
        <Routes>
          <Route path="/avisar/:codigo" element={<Avisar />} />
        </Routes>
      </MemoryRouter>,
    )

    expect(await screen.findByText('Datos para transferir (SPEI)')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Copiar CLABE' }))
    fireEvent.click(screen.getByRole('button', { name: 'Copiar monto exacto' }))
    await waitFor(() => {
      expect(writeText).toHaveBeenCalledWith('072000000000000009')
      expect(writeText).toHaveBeenCalledWith('80.00')
    })
  })

  it('AvisoWhatsapp valida celular y arma el enlace sin guardarlo', () => {
    const openSpy = vi.spyOn(window, 'open').mockImplementation(() => null)
    render(<AvisoWhatsapp titulo="Avisar al alumno" mensaje="Tu ficha fue rechazada." />)
    fireEvent.click(screen.getByRole('button', { name: 'Avisar por WhatsApp' }))
    expect(screen.getByText('Escribe su celular a 10 dígitos.')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Su celular'), { target: { value: '8661234567' } })
    fireEvent.click(screen.getByRole('button', { name: 'Avisar por WhatsApp' }))
    expect(openSpy).toHaveBeenCalledWith(
      expect.stringContaining('https://wa.me/528661234567'),
      '_blank',
      'noopener,noreferrer',
    )
  })
})

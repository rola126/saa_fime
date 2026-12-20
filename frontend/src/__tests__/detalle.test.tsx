import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Detalle from '../pages/Detalle'

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ perfil: { username: 'sec1', es_admin: false, sin_login: false } }),
}))

function documento(extra: Record<string, unknown>) {
  return {
    folio: 'CE-2026-00001',
    codigo: 'ABCDEFGHJKMN',
    tipo: 'Justificante de Faltas',
    tipo_clave: '04',
    destinatario: 'JUAN PEREZ',
    alumno: { matricula: '1234567', nombre: 'JUAN PEREZ', carrera: 'IME', plan: '966' },
    detalles: [],
    fecha: '2026-12-12T18:00:00Z',
    emitido_por: 'sec1',
    recibo: '',
    observaciones: '',
    cancelado: false,
    motivo_cancelacion: '',
    tiene_foto: false,
    ...extra,
  }
}

function abrir(doc: unknown) {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify(doc)))
  render(
    <MemoryRouter initialEntries={['/documento/CE-2026-00001']}>
      <Routes>
        <Route path="/documento/:folio" element={<Detalle />} />
      </Routes>
    </MemoryRouter>,
  )
}

afterEach(() => vi.restoreAllMocks())

describe('Detalle', () => {
  it('un documento que siempre es gratis no muestra el control de pago', async () => {
    abrir(documento({ lleva_pago: false, estado_pago: 'gratis' }))
    expect(await screen.findByText('Sin costo')).toBeInTheDocument()
    expect(screen.queryByText('Control de pago')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Estado de pago')).not.toBeInTheDocument()
  })

  it('un documento con pago muestra el control de pago', async () => {
    abrir(documento({ tipo: 'Constancia de Estudios', lleva_pago: true, estado_pago: 'pendiente' }))
    expect(await screen.findByText('Control de pago')).toBeInTheDocument()
    expect(screen.getByLabelText('Estado de pago')).toBeInTheDocument()
  })
})

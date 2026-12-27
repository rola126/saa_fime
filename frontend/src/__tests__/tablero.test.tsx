import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { guardarArchivo } from '../api/reportes'
import type { TableroResumen } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import Tablero from '../pages/Tablero'

vi.mock('../api/reportes', async () => {
  const real = await vi.importActual<typeof import('../api/reportes')>('../api/reportes')
  return { ...real, guardarArchivo: vi.fn() }
})

const RESUMEN: TableroResumen = {
  desde: '2026-02-01',
  hasta: '2026-02-28',
  anterior_desde: '2026-01-04',
  anterior_hasta: '2026-01-31',
  secciones: {
    tramites: {
      emitidos: 42,
      emitidos_anterior: 30,
      pendientes_pago: 3,
      solicitudes_atendidas: 18,
      dias_promedio_solicitud: 1.5,
    },
    mantenimiento: {
      reportadas: 10,
      reportadas_anterior: 12,
      terminadas: 8,
      dias_promedio_resolucion: 2.1,
      gastado_periodo: '3500.00',
      por_taller: [{ lugar: 'Taller de máquinas', fallas: 4, gastado: '2500.00' }],
      cumplimiento_tpm_pct: 90,
    },
  },
}

afterEach(() => vi.restoreAllMocks())

describe('Tablero de la dirección', () => {
  it('muestra métricas, comparativo, tabla por taller y descarga el informe PDF', async () => {
    const pedidas: string[] = []
    vi.spyOn(globalThis, 'fetch').mockImplementation((entrada) => {
      const url = String(entrada)
      pedidas.push(url)
      if (url.includes('informe.pdf')) {
        return Promise.resolve(
          new Response('%PDF-1.4', {
            status: 200,
            headers: { 'Content-Type': 'application/pdf' },
          }),
        )
      }
      return Promise.resolve(new Response(JSON.stringify(RESUMEN)))
    })
    render(
      <Avisos>
        <Tablero />
      </Avisos>,
    )

    expect(await screen.findByText('Trámites y constancias')).toBeInTheDocument()
    expect(screen.getByText('+12 vs. previo (30)')).toBeInTheDocument()
    expect(screen.getByText(/del 4 ene 2026 al 31 ene 2026/)).toBeInTheDocument()
    expect(screen.getByText('Taller de máquinas')).toBeInTheDocument()
    expect(screen.getByText('$2,500.00')).toBeInTheDocument()
    expect(screen.getByText('90%')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Mes anterior' }))
    await waitFor(() => expect(pedidas.length).toBeGreaterThanOrEqual(2))

    fireEvent.click(screen.getByRole('button', { name: 'Descargar informe ejecutivo (PDF)' }))
    await waitFor(() => expect(guardarArchivo).toHaveBeenCalledTimes(1))
    expect(pedidas.some((u) => u.includes('/api/tablero/informe.pdf?'))).toBe(true)
  })
})

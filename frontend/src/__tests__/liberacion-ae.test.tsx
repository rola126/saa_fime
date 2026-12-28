import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type {
  AvanceAE,
  CandidatosRespuestaAE,
  LiberacionAE,
  Perfil,
  ResumenAE,
  RezagoAE,
} from '../api/types'
import LiberacionAEPage from '../pages/LiberacionAE'
import ReportesAE from '../pages/ReportesAE'

const RESUMEN: ResumenAE = {
  periodo: '2027-1',
  actividades_pendientes: 0,
  actividades_aprobadas: 1,
  inscripciones_activas: 1,
  liberaciones_periodo: 0,
  candidatos_liberacion: 1,
  en_rezago: 1,
  areas: [],
}

const CANDIDATOS: CandidatosRespuestaAE = {
  periodo: '2027-1',
  max_por_semestre: 2,
  total: 1,
  candidatos: [
    {
      alumno_id: 7,
      matricula: '25001122',
      nombre: 'Ana Torres',
      carrera: 'IMTC',
      semestre: 4,
      horas_validas_totales: 80,
      horas_perdidas_totales: 5,
      niveles_liberados: 0,
      liberadas_en_periodo: 0,
      cupo_semestre_restante: 2,
      liberables_ahora: 2,
      siguiente_clave: 'AE1',
      siguientes_claves: ['AE1', 'AE2'],
      areas: [],
    },
  ],
}

const HISTORIAL: LiberacionAE[] = []

const AVANCE: AvanceAE = {
  periodo: '2027-1',
  total_alumnos: 1,
  resumen_por_carrera: [
    {
      carrera: 'IMTC',
      alumnos: 1,
      con_horas: 1,
      horas_validas: 80,
      horas_perdidas: 5,
      promedio_horas: 80,
      liberaciones: 0,
      completos: 0,
      listos_liberar: 1,
    },
  ],
  resumen_por_area: [
    {
      area_id: 1,
      clave: 'salud_deporte',
      nombre: 'Salud y Deporte',
      tope_horas: 40,
      horas_validas: 40,
      horas_perdidas: 5,
      alumnos_cubiertos: 1,
    },
  ],
  alumnos: [],
}

const REZAGO: RezagoAE = {
  periodo: '2027-1',
  dias_umbral: 15,
  total: 1,
  por_carrera: [{ carrera: 'ISC', total: 1 }],
  alumnos: [
    {
      alumno_id: 9,
      matricula: '25003344',
      nombre: 'Luis Pérez',
      carrera: 'ISC',
      semestre: 2,
      horas_validas_totales: 0,
      niveles_liberados: 0,
      ultima_actividad: null,
      dias_inactivo: null,
      motivo: 'Sin horas acreditadas',
    },
  ],
}

const perfil: Perfil = {
  username: 'sec',
  es_admin: false,
  modulos: ['extracurriculares'],
  correo_configurado: false,
  correo_dominio: '',
  permisos: {
    emite: false,
    cancela: false,
    ve_reportes: false,
    mantenimiento: false,
    libera_extracurriculares: true,
  },
}

vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))

afterEach(() => vi.restoreAllMocks())

describe('LiberacionAE y ReportesAE', () => {
  it('libera candidatos seleccionados y muestra resultado', async () => {
    const llamadas: { url: string; body?: unknown }[] = []
    vi.spyOn(globalThis, 'fetch').mockImplementation((input, init) => {
      const url = String(input)
      const body = init?.body ? JSON.parse(String(init.body)) : undefined
      llamadas.push({ url, body })
      if (url.includes('/resumen/')) return Promise.resolve(new Response(JSON.stringify(RESUMEN)))
      if (url.includes('/candidatos/')) {
        return Promise.resolve(new Response(JSON.stringify(CANDIDATOS)))
      }
      if (url.includes('/liberaciones/')) {
        return Promise.resolve(new Response(JSON.stringify(HISTORIAL)))
      }
      if (url.includes('/liberar/')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              liberaciones: [{ id: 1, folio: 'AE-0001', clave: 'AE1' }],
            }),
          ),
        )
      }
      return Promise.resolve(new Response('{}'))
    })

    render(
      <MemoryRouter>
        <LiberacionAEPage />
      </MemoryRouter>,
    )

    const casilla = await screen.findByLabelText('Seleccionar a Ana Torres')
    fireEvent.click(casilla)
    fireEvent.click(screen.getByRole('button', { name: /Liberar seleccionadas/ }))
    await waitFor(() => expect(llamadas.some((l) => l.url.includes('/liberar/'))).toBe(true))
    expect(await screen.findByText(/Se emitieron 1 liberación/)).toBeInTheDocument()
  })

  it('muestra avance por área y cambia a rezago', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
      const url = String(input)
      if (url.includes('/resumen/')) return Promise.resolve(new Response(JSON.stringify(RESUMEN)))
      if (url.includes('/avance/')) return Promise.resolve(new Response(JSON.stringify(AVANCE)))
      if (url.includes('/rezago/')) return Promise.resolve(new Response(JSON.stringify(REZAGO)))
      return Promise.resolve(new Response('{}'))
    })

    render(
      <MemoryRouter>
        <ReportesAE />
      </MemoryRouter>,
    )

    expect(await screen.findByText('Salud y Deporte')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('tab', { name: /Rezago/ }))
    expect(await screen.findByText('Luis Pérez')).toBeInTheDocument()
  })
})

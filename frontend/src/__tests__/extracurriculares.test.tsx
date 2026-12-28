import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { ActividadAE, ActividadAEDetalle, AreaAE, Perfil, ResumenAE } from '../api/types'
import Extracurriculares from '../pages/Extracurriculares'

const AREAS: AreaAE[] = [
  {
    id: 1,
    clave: 'salud_deporte',
    nombre: 'Salud y Deporte',
    descripcion: '',
    tope_horas: 40,
    orden: 1,
    activa: true,
  },
]

const RESUMEN: ResumenAE = {
  periodo: '2027-1',
  actividades_pendientes: 1,
  actividades_aprobadas: 0,
  inscripciones_activas: 0,
  liberaciones_periodo: 0,
  candidatos_liberacion: 0,
  en_rezago: 2,
  areas: [
    {
      id: 1,
      clave: 'salud_deporte',
      nombre: 'Salud y Deporte',
      tope_horas: 40,
      activa: true,
      actividades_aprobadas: 0,
    },
  ],
}

const ACT: ActividadAE = {
  id: 10,
  area: 1,
  area_clave: 'salud_deporte',
  area_nombre: 'Salud y Deporte',
  nombre: 'Torneo de futbol',
  descripcion: 'Torneo semestral',
  periodo: '2027-1',
  horas_valor: '20.00',
  modalidad: 'presencial',
  ubicacion: 'Cancha',
  link_virtual: '',
  fecha_inicio: '2027-02-01',
  fecha_fin: '2027-02-10',
  fecha_limite_inscripcion: null,
  cupo_maximo: 20,
  requisitos: '',
  costo: '0.00',
  carreras: [],
  carreras_info: [],
  encargados: [],
  encargados_info: [],
  con_programa: false,
  programa_nombre: '',
  estado: 'pendiente',
  motivo_rechazo: '',
  inscritos_activos: 0,
  creada_por: 2,
  creada_por_nombre: 'enc',
  revisada_por: null,
  revisada_por_nombre: '',
  revisada_en: null,
  puede_editar: true,
  puede_operar: true,
  creada: '2027-01-10T10:00:00Z',
  actualizada: '2027-01-10T10:00:00Z',
}

const DETALLE: ActividadAEDetalle = { ...ACT, sesiones: [], inscripciones: [] }

let perfil: Perfil = {
  username: 'coord',
  es_admin: false,
  modulos: ['extracurriculares'],
  correo_configurado: false,
  correo_dominio: '',
  permisos: {
    emite: false,
    cancela: false,
    ve_reportes: false,
    mantenimiento: false,
    coordina_extracurriculares: true,
  },
}

vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))

afterEach(() => vi.restoreAllMocks())

function mockApi() {
  const llamadas: { url: string; method?: string; body?: unknown }[] = []
  vi.spyOn(globalThis, 'fetch').mockImplementation((input, init) => {
    const url = String(input)
    const body = init?.body && typeof init.body === 'string' ? JSON.parse(init.body) : undefined
    llamadas.push({ url, method: init?.method, body })
    if (url.includes('/areas/')) return Promise.resolve(new Response(JSON.stringify(AREAS)))
    if (url.includes('/resumen/')) return Promise.resolve(new Response(JSON.stringify(RESUMEN)))
    if (url.includes('/carreras/')) return Promise.resolve(new Response(JSON.stringify([])))
    if (url.includes('/personas/')) return Promise.resolve(new Response(JSON.stringify([])))
    if (url.includes('/aprobar/')) {
      return Promise.resolve(new Response(JSON.stringify({ ...ACT, estado: 'aprobada' })))
    }
    if (/\/actividades\/10\/$/.test(url)) {
      return Promise.resolve(new Response(JSON.stringify(DETALLE)))
    }
    if (url.includes('/actividades/')) {
      return Promise.resolve(
        new Response(JSON.stringify({ count: 1, next: null, previous: null, results: [ACT] })),
      )
    }
    return Promise.resolve(new Response(JSON.stringify({})))
  })
  return llamadas
}

describe('Extracurriculares', () => {
  it('coordinación ve actividades y puede aprobarlas', async () => {
    const llamadas = mockApi()
    render(
      <MemoryRouter>
        <Extracurriculares />
      </MemoryRouter>,
    )
    const boton = await screen.findByRole('button', { name: 'Torneo de futbol' })
    fireEvent.click(boton)
    const aprobar = await screen.findByRole('button', { name: 'Aprobar actividad' })
    fireEvent.click(aprobar)
    await waitFor(() =>
      expect(llamadas.some((l) => l.url.includes('/actividades/10/aprobar/'))).toBe(true),
    )
  })

  it('quien solo entra no ve botones de aprobación ni áreas', async () => {
    perfil = {
      ...perfil,
      permisos: {
        emite: false,
        cancela: false,
        ve_reportes: false,
        mantenimiento: false,
        coordina_extracurriculares: false,
      },
    }
    mockApi()
    render(
      <MemoryRouter>
        <Extracurriculares />
      </MemoryRouter>,
    )
    const boton = await screen.findByRole('button', { name: 'Torneo de futbol' })
    fireEvent.click(boton)
    await screen.findByRole('dialog', { name: 'Torneo de futbol' })
    expect(screen.queryByRole('button', { name: 'Aprobar actividad' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Áreas y topes' })).not.toBeInTheDocument()
  })
})

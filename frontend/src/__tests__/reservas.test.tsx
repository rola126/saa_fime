import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { Perfil } from '../api/types'
import EspaciosRecursos from '../pages/EspaciosRecursos'
import Reservas from '../pages/Reservas'

const getMock = vi.fn()
const postMock = vi.fn()
const patchMock = vi.fn()
const blobMock = vi.fn()

vi.mock('../api/client', () => ({
  api: {
    get: (...args: unknown[]) => getMock(...args),
    post: (...args: unknown[]) => postMock(...args),
    patch: (...args: unknown[]) => patchMock(...args),
    blob: (...args: unknown[]) => blobMock(...args),
  },
}))

const GESTOR: Perfil = {
  username: 'gestor',
  es_admin: false,
  modulos: ['reservas'],
  correo_configurado: false,
  correo_dominio: '',
  permisos: {
    emite: false,
    cancela: false,
    ve_reportes: false,
    mantenimiento: false,
    maneja_reservas: true,
  },
}

vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil: GESTOR }) }))

const RECURSO_BASE = {
  id: 1,
  nombre: 'Auditorio FIME',
  tipo: 'espacio',
  ubicacion: 'Edificio principal',
  capacidad: 200,
  salon: 10,
  salon_nombre: 'Aula Magna',
  equipo: null,
  equipo_nombre: null,
  requiere_autorizacion: true,
  responsable: null,
  responsable_nombre: '',
  notas: '',
  activo: true,
  en_uso_ahora: {
    id: 5,
    folio: 'RES-0005',
    quien: 'Ana Ruiz',
    fecha: '2026-12-28',
    hora_fin: '13:00',
    retrasada: false,
  },
}

const RESERVA_BASE = {
  id: 5,
  folio: 'RES-0005',
  recurso: 1,
  recurso_nombre: 'Auditorio FIME',
  recurso_tipo: 'espacio',
  recurso_ubicacion: 'Edificio principal',
  fecha: '2026-12-28',
  hora_inicio: '11:00:00',
  hora_fin: '13:00:00',
  motivo: 'Ceremonia de titulación',
  solicitante: 2,
  solicitante_username: 'docente',
  solicitante_nombre: 'Ana Ruiz',
  quien: 'Ana Ruiz',
  area: 'Dirección',
  asistentes: 120,
  estado: 'pendiente',
  estado_texto: 'Pendiente',
  retrasada: false,
  notas: '',
  autorizada_por: null,
  autorizada_por_nombre: '',
  autorizada_en: null,
  motivo_rechazo: '',
  entregada_por: null,
  entregada_por_nombre: '',
  entregada_en: null,
  devuelta_a: null,
  devuelta_a_nombre: '',
  devuelta_en: null,
  nota_devolucion: '',
  creada: '2026-12-27T10:00:00Z',
  actualizada: '2026-12-27T10:00:00Z',
}

beforeEach(() => {
  getMock.mockReset()
  postMock.mockReset()
  patchMock.mockReset()
  blobMock.mockReset()
})

afterEach(cleanup)

it('muestra reservas, disponibilidad con clase ocupada y permite crear y aprobar', async () => {
  getMock.mockImplementation((url: string) => {
    if (url.startsWith('/reservas/reservas/?')) {
      return Promise.resolve({ count: 1, next: null, previous: null, results: [RESERVA_BASE] })
    }
    if (url === '/reservas/resumen/') {
      return Promise.resolve({
        recursos_activos: 4,
        pendientes: 1,
        hoy_aprobadas: 0,
        en_uso: 0,
        retrasadas: 0,
        mis_activas: 0,
      })
    }
    if (url.startsWith('/reservas/recursos/')) {
      return Promise.resolve([RECURSO_BASE])
    }
    if (url.startsWith('/reservas/disponibilidad/')) {
      return Promise.resolve({
        recurso: 1,
        recurso_nombre: 'Auditorio FIME',
        fecha: '2026-12-28',
        es_inhabil: false,
        ocupados: [
          {
            tipo: 'clase',
            inicio: '07:50',
            fin: '08:40',
            detalle: 'Clase: Circuitos Eléctricos (IMTC 3.º A)',
          },
        ],
      })
    }
    if (url === '/reservas/reservas/5/') {
      return Promise.resolve(RESERVA_BASE)
    }
    if (url === '/reservas/reservas/6/') {
      return Promise.resolve({
        ...RESERVA_BASE,
        id: 6,
        folio: 'RES-0006',
        estado: 'aprobada',
        estado_texto: 'Aprobada',
      })
    }
    return Promise.resolve({})
  })
  postMock.mockResolvedValue({
    ...RESERVA_BASE,
    id: 6,
    folio: 'RES-0006',
    estado: 'aprobada',
    estado_texto: 'Aprobada',
  })

  render(
    <MemoryRouter>
      <Reservas />
    </MemoryRouter>,
  )

  expect(await screen.findByText('RES-0005')).toBeVisible()
  expect(screen.getByText('Ceremonia de titulación')).toBeVisible()

  // Abrir nueva reserva y verificar disponibilidad de clase
  fireEvent.click(screen.getByRole('button', { name: 'Nueva reserva' }))
  expect(await screen.findByText(/Circuitos Eléctricos/)).toBeVisible()
  fireEvent.change(screen.getByLabelText('Motivo o evento'), {
    target: { value: 'Junta de academia' },
  })
  fireEvent.click(screen.getByRole('button', { name: 'Guardar reserva' }))
  await waitFor(() => expect(postMock).toHaveBeenCalled())
  expect(postMock).toHaveBeenCalledWith(
    '/reservas/reservas/',
    expect.objectContaining({ recurso: 1, motivo: 'Junta de academia' }),
  )

  // Abrir RES-0005 y aprobar desde el panel de detalle
  fireEvent.click(screen.getByRole('button', { name: 'RES-0005' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Aprobar' }))
  await waitFor(() => expect(postMock).toHaveBeenCalledWith('/reservas/reservas/5/aprobar/', {}))
})

it('muestra catálogo con quién lo tiene en uso y permite agregar espacio', async () => {
  getMock.mockImplementation((url: string) => {
    if (url.startsWith('/reservas/recursos/')) return Promise.resolve([RECURSO_BASE])
    if (url === '/reservas/opciones/') {
      return Promise.resolve({
        salones: [{ id: 10, nombre: 'Aula Magna', tipo: 'aula', lugares: 200 }],
        equipos: [],
        usuarios: [],
      })
    }
    return Promise.resolve({})
  })
  postMock.mockResolvedValue({ ...RECURSO_BASE, id: 2, nombre: 'Sala de juntas 2' })

  render(
    <MemoryRouter>
      <EspaciosRecursos />
    </MemoryRouter>,
  )

  expect(await screen.findByText('Auditorio FIME')).toBeVisible()
  expect(screen.getByText(/Ana Ruiz/)).toBeVisible()
  expect(screen.getByText(/valida choques con clases/i)).toBeVisible()

  fireEvent.click(screen.getByRole('button', { name: 'Agregar espacio o recurso' }))
  fireEvent.change(screen.getByLabelText('Nombre'), {
    target: { value: 'Sala de juntas 2' },
  })
  fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
  await waitFor(() => expect(postMock).toHaveBeenCalled())
  expect(postMock).toHaveBeenCalledWith(
    '/reservas/recursos/',
    expect.objectContaining({ nombre: 'Sala de juntas 2', tipo: 'espacio' }),
  )
})

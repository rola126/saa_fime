import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type {
  Acuerdo,
  Minuta,
  MinutaDetalle,
  Oficio,
  OpcionesOficios,
  Perfil,
  ResumenOficios,
  SerieOficio,
} from '../api/types'
import Acuerdos from '../pages/Acuerdos'
import Minutas from '../pages/Minutas'
import Oficios from '../pages/Oficios'

const SERIES: SerieOficio[] = [
  { id: 1, prefijo: 'FIME/DIR', nombre: 'Dirección', orden: 1, activa: true },
]
const OPCIONES: OpcionesOficios = {
  series: SERIES,
  puestos: [{ id: 1, cargo: 'Director', nombre: 'Dr. Uno' }],
  personas: [{ id: 5, username: 'resp', nombre: 'Ana López' }],
}
const RESUMEN: ResumenOficios = {
  anio: 2026,
  oficios_anio: 1,
  oficios_pendientes_respuesta: 0,
  minutas_anio: 1,
  acuerdos_pendientes: 1,
  acuerdos_vencidos: 0,
  mis_acuerdos_pendientes: 1,
  mis_acuerdos_vencidos: 0,
}
const OFICIO: Oficio = {
  id: 1,
  serie: 1,
  serie_prefijo: 'FIME/DIR',
  serie_nombre: 'Dirección',
  tipo: 'emitido',
  anio: 2026,
  consecutivo: 1,
  folio: 'FIME/DIR/0001/2026',
  folio_externo: '',
  fecha: '2026-12-27',
  destinatario: 'Coordinación',
  cargo_destinatario: '',
  dependencia: 'UAdeC',
  asunto: 'Solicitud de espacio',
  cuerpo: 'Texto del oficio',
  con_copia: '',
  firmante: 1,
  firmante_cargo: 'Director',
  firmante_nombre: 'Dr. Uno',
  turnado_a: null,
  turnado_a_nombre: '',
  fecha_limite: null,
  estado: 'emitido',
  motivo_cancelacion: '',
  fecha_envio: null,
  con_acuse: false,
  acuse_nombre: '',
  creado_por_nombre: 'admin',
  creado: '2026-12-27T10:00:00Z',
  actualizado: '2026-12-27T10:00:00Z',
}
const ACUERDO: Acuerdo = {
  id: 3,
  minuta: 2,
  minuta_folio: 'MIN-0001/2026',
  minuta_titulo: 'Junta semanal',
  descripcion: 'Revisar calendario de exámenes',
  responsable: 5,
  responsable_nombre: 'Ana López',
  responsable_etiqueta: 'Ana López',
  fecha_limite: '2027-01-10',
  estado: 'pendiente',
  vencido: false,
  nota_avance: '',
  cumplido_en: null,
  creado: '2026-12-27T10:00:00Z',
  actualizado: '2026-12-27T10:00:00Z',
}
const MINUTA: Minuta = {
  id: 2,
  anio: 2026,
  consecutivo: 1,
  folio: 'MIN-0001/2026',
  titulo: 'Junta semanal',
  tipo: 'direccion',
  fecha: '2026-12-27',
  hora_inicio: null,
  hora_fin: null,
  lugar: 'Sala A',
  convoco: 'Dirección',
  asistentes: 'Ana López',
  orden_del_dia: '1. Inicio',
  resumen: 'Sin novedades',
  estado: 'borrador',
  acuerdos_total: 1,
  acuerdos_pendientes: 1,
  creada_por_nombre: 'admin',
  aprobada_por_nombre: '',
  aprobada_en: null,
  creada: '2026-12-27T10:00:00Z',
  actualizada: '2026-12-27T10:00:00Z',
}
const MINUTA_DETALLE: MinutaDetalle = { ...MINUTA, acuerdos: [ACUERDO] }

let perfil: Perfil = {
  username: 'gestor',
  es_admin: false,
  modulos: ['oficios'],
  correo_configurado: false,
  correo_dominio: '',
  permisos: {
    emite: false,
    cancela: false,
    ve_reportes: false,
    mantenimiento: false,
    maneja_oficios: true,
  },
}

vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))
afterEach(() => vi.restoreAllMocks())

describe('Oficios, Minutas y Acuerdos', () => {
  it('lista oficios, abre detalle y oculta gestión sin permiso', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
      const url = String(input)
      if (url.includes('/resumen/')) return Promise.resolve(new Response(JSON.stringify(RESUMEN)))
      if (url.includes('/opciones/')) {
        return Promise.resolve(new Response(JSON.stringify(OPCIONES)))
      }
      if (url.includes('/series/')) return Promise.resolve(new Response(JSON.stringify(SERIES)))
      if (/\/oficios\/1\/$/.test(url)) return Promise.resolve(new Response(JSON.stringify(OFICIO)))
      return Promise.resolve(
        new Response(JSON.stringify({ count: 1, next: null, previous: null, results: [OFICIO] })),
      )
    })

    const { unmount } = render(
      <MemoryRouter>
        <Oficios />
      </MemoryRouter>,
    )
    expect(await screen.findByRole('button', { name: 'Nuevo oficio' })).toBeInTheDocument()
    fireEvent.click(await screen.findByRole('button', { name: 'FIME/DIR/0001/2026' }))
    expect(await screen.findByRole('button', { name: 'Cancelar oficio' })).toBeInTheDocument()
    unmount()

    perfil = {
      ...perfil,
      permisos: {
        emite: false,
        cancela: false,
        ve_reportes: false,
        mantenimiento: false,
        maneja_oficios: false,
      },
    }
    render(
      <MemoryRouter>
        <Oficios />
      </MemoryRouter>,
    )
    await screen.findByRole('button', { name: 'FIME/DIR/0001/2026' })
    expect(screen.queryByRole('button', { name: 'Nuevo oficio' })).not.toBeInTheDocument()
  })

  it('abre minuta y muestra sus acuerdos', async () => {
    perfil = {
      ...perfil,
      permisos: {
        emite: false,
        cancela: false,
        ve_reportes: false,
        mantenimiento: false,
        maneja_oficios: true,
      },
    }
    vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
      const url = String(input)
      if (url.includes('/opciones/')) {
        return Promise.resolve(new Response(JSON.stringify(OPCIONES)))
      }
      if (/\/minutas\/2\/$/.test(url)) {
        return Promise.resolve(new Response(JSON.stringify(MINUTA_DETALLE)))
      }
      return Promise.resolve(
        new Response(JSON.stringify({ count: 1, next: null, previous: null, results: [MINUTA] })),
      )
    })
    render(
      <MemoryRouter>
        <Minutas />
      </MemoryRouter>,
    )
    fireEvent.click(await screen.findByRole('button', { name: 'MIN-0001/2026' }))
    expect(await screen.findByText('Revisar calendario de exámenes')).toBeInTheDocument()
  })

  it('el responsable actualiza el avance de su acuerdo', async () => {
    const llamadas: { url: string; body?: unknown }[] = []
    vi.spyOn(globalThis, 'fetch').mockImplementation((input, init) => {
      const url = String(input)
      const body = init?.body ? JSON.parse(String(init.body)) : undefined
      llamadas.push({ url, body })
      if (init?.method === 'PATCH') {
        return Promise.resolve(new Response(JSON.stringify({ ...ACUERDO, estado: 'cumplido' })))
      }
      return Promise.resolve(
        new Response(JSON.stringify({ count: 1, next: null, previous: null, results: [ACUERDO] })),
      )
    })
    render(
      <MemoryRouter>
        <Acuerdos />
      </MemoryRouter>,
    )
    fireEvent.click(await screen.findByRole('button', { name: 'Revisar calendario de exámenes' }))
    fireEvent.change(screen.getByLabelText('Estado'), { target: { value: 'cumplido' } })
    fireEvent.click(screen.getByRole('button', { name: 'Guardar avance' }))
    await waitFor(() => expect(llamadas.some((l) => l.url.includes('/acuerdos/3/'))).toBe(true))
  })
})

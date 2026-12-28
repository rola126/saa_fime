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
  PlantillaOficio,
  ResumenOficios,
  SerieOficio,
} from '../api/types'
import Acuerdos from '../pages/Acuerdos'
import Minutas from '../pages/Minutas'
import Oficios from '../pages/Oficios'
import { parseBloquesOficio } from '../utils/formatoOficio'

const SERIES: SerieOficio[] = [
  { id: 1, prefijo: 'FIME/DIR', nombre: 'Dirección', orden: 1, activa: true },
]
const PLANTILLAS: PlantillaOficio[] = [
  {
    id: 1,
    nombre: 'Comisión de evento',
    descripcion: 'Con 3 firmantes',
    serie: 1,
    asunto: 'Comisión académica',
    destinatario: 'Comunidad FIME',
    cargo_destinatario: '',
    dependencia: 'UAdeC',
    cuerpo: '## Integrantes\n\n| Nombre | Rol |\n| --- | --- |\n| Ana | Coord. |',
    con_copia: 'Archivo.',
    incluir_lema: true,
    con_validacion: false,
    firmantes_base: [
      {
        encabezado: 'Por la Comisión',
        puesto: null,
        nombre: 'Ana Uno',
        cargo: 'Coordinadora',
        usar_firma_digital: false,
      },
      {
        encabezado: 'Vo. Bo.',
        puesto: 1,
        nombre: 'Dr. Uno',
        cargo: 'Director',
        usar_firma_digital: false,
      },
    ],
    activa: true,
    orden: 1,
    creado: '2026-12-28T10:00:00Z',
    actualizado: '2026-12-28T10:00:00Z',
  },
]
const OPCIONES: OpcionesOficios = {
  series: SERIES,
  puestos: [{ id: 1, cargo: 'Director', nombre: 'Dr. Uno', con_firma: true }],
  juntas: [{ id: 1, nombre: 'MIN-0009/2025 · Junta pasada' }],
  empleados: [
    { id: 1, nombre: 'Ana López' },
    { id: 2, nombre: 'Beto Núñez' },
  ],
  personas: [{ id: 5, username: 'resp', nombre: 'Ana López' }],
  destinatarios_recientes: [
    {
      destinatario: 'Coordinación',
      cargo_destinatario: 'Titular',
      dependencia: 'UAdeC',
    },
  ],
  config_hoja: {
    institucion: 'Universidad Autónoma de Coahuila',
    dependencia: 'Facultad de Ingeniería Mecánica y Eléctrica',
    unidad: 'Unidad Norte',
    ciudad: 'Monclova, Coahuila',
    lema: 'En el bien fincamos el saber',
    pie_direccion: 'Barranquilla S/N|Monclova, Coah.',
  },
}
const RESUMEN: ResumenOficios = {
  anio: 2026,
  borradores: 1,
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
  lugar: 'Monclova, Coahuila',
  destinatario: 'Coordinación',
  cargo_destinatario: '',
  dependencia: 'UAdeC',
  asunto: 'Solicitud de espacio',
  cuerpo: 'Texto del oficio',
  con_copia: '',
  incluir_lema: true,
  con_validacion: false,
  codigo_visible: '',
  emitido_en: '2026-12-27T10:00:00Z',
  firmante: 1,
  firmante_cargo: 'Director',
  firmante_nombre: 'Dr. Uno',
  firmantes: [
    {
      id: 1,
      orden: 1,
      encabezado: '',
      puesto: 1,
      nombre: 'Dr. Uno',
      cargo: 'Director',
      usar_firma_digital: false,
    },
  ],
  turnado_a: null,
  turnado_a_nombre: '',
  fecha_limite: null,
  estado: 'emitido',
  motivo_cancelacion: '',
  fecha_envio: null,
  con_acuse: false,
  acuse_nombre: '',
  editable: true,
  creado_por_nombre: 'admin',
  creado: '2026-12-27T10:00:00Z',
  actualizado: '2026-12-27T10:00:00Z',
}
const BORRADOR: Oficio = {
  ...OFICIO,
  id: 9,
  consecutivo: null,
  folio: null,
  estado: 'borrador',
  emitido_en: null,
}
const ACUERDO: Acuerdo = {
  id: 3,
  minuta: 2,
  punto: 7,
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
  estado: 'borrador',
  acuerdos_total: 1,
  acuerdos_pendientes: 1,
  creada_por_nombre: 'admin',
  aprobada_por_nombre: '',
  aprobada_en: null,
  creada: '2026-12-27T10:00:00Z',
  actualizada: '2026-12-27T10:00:00Z',
}
const MINUTA_DETALLE: MinutaDetalle = {
  ...MINUTA,
  asunto: 'Arranque',
  comentarios: 'Traer su lista',
  continua_de: null,
  continua_de_texto: '',
  resumen: 'Sin novedades',
  asistentes: [
    { empleado: 1, nombre: 'Ana López', va: true, fue: true },
    { empleado: null, nombre: 'Invitado de fuera', va: null, fue: false },
  ],
  puntos: [
    { id: 7, titulo: 'Exámenes', desarrollo: 'Se revisó el calendario' },
    { id: 8, titulo: 'Avisos', desarrollo: '' },
  ],
  acuerdos: [ACUERDO],
  pendientes: [{ ...ACUERDO, id: 4, descripcion: 'De la junta pasada', punto: null }],
  de_academia: false,
}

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
  it('parsea formato rico sin interpretar HTML arbitrario', () => {
    const bloques = parseBloquesOficio(
      '[centro] Hola **mundo** *y* __sub__ <script>alert(1)</script>\n\n' +
        '## Sección\n\n- Uno\n- Dos\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n\n---\n\n[salto]',
    )
    expect(bloques.map((b) => b.tipo)).toEqual([
      'parrafo',
      'subtitulo',
      'lista',
      'tabla',
      'regla',
      'salto',
    ])
    const p = bloques[0]
    if (p.tipo === 'parrafo') {
      expect(p.alineacion).toBe('center')
      expect(p.lineas[0].some((r) => r.negrita && r.texto === 'mundo')).toBe(true)
      expect(p.lineas[0].some((r) => r.subrayado && r.texto === 'sub')).toBe(true)
      expect(p.lineas[0].some((r) => r.texto.includes('<script>'))).toBe(true)
    }
  })

  it('lista oficios, abre detalle, duplica y oculta gestión sin permiso', async () => {
    const llamadas: string[] = []
    vi.spyOn(globalThis, 'fetch').mockImplementation((input, init) => {
      const url = String(input)
      llamadas.push(`${init?.method ?? 'GET'} ${url}`)
      if (url.includes('/resumen/')) return Promise.resolve(new Response(JSON.stringify(RESUMEN)))
      if (url.includes('/opciones/')) {
        return Promise.resolve(new Response(JSON.stringify(OPCIONES)))
      }
      if (url.includes('/series/')) return Promise.resolve(new Response(JSON.stringify(SERIES)))
      if (url.includes('/plantillas/')) {
        return Promise.resolve(new Response(JSON.stringify(PLANTILLAS)))
      }
      if (url.includes('/duplicar/')) {
        return Promise.resolve(new Response(JSON.stringify(BORRADOR)))
      }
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
    expect(screen.getByRole('button', { name: 'Descargar Word (.docx)' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Duplicar como borrador' }))
    expect(await screen.findByText('Redactor: Borrador #9')).toBeInTheDocument()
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

  it('redactor carga machote, agrega Vo. Bo. e integrante de comisión y guarda borrador', async () => {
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
    const enviados: Record<string, unknown>[] = []
    vi.spyOn(globalThis, 'fetch').mockImplementation((input, init) => {
      const url = String(input)
      if (url.includes('/resumen/')) return Promise.resolve(new Response(JSON.stringify(RESUMEN)))
      if (url.includes('/opciones/')) {
        return Promise.resolve(new Response(JSON.stringify(OPCIONES)))
      }
      if (url.includes('/series/')) return Promise.resolve(new Response(JSON.stringify(SERIES)))
      if (url.includes('/plantillas/')) {
        return Promise.resolve(new Response(JSON.stringify(PLANTILLAS)))
      }
      if (init?.method === 'POST' && /\/oficios\/oficios\/$/.test(url)) {
        enviados.push(JSON.parse(String(init.body)) as Record<string, unknown>)
        return Promise.resolve(new Response(JSON.stringify(BORRADOR), { status: 201 }))
      }
      return Promise.resolve(
        new Response(JSON.stringify({ count: 1, next: null, previous: null, results: [OFICIO] })),
      )
    })

    render(
      <MemoryRouter>
        <Oficios />
      </MemoryRouter>,
    )
    fireEvent.click(await screen.findByRole('button', { name: 'Nuevo oficio' }))
    fireEvent.change(screen.getByLabelText(/Cargar machote/), { target: { value: '1' } })
    expect(await screen.findByText(/Machote «Comisión de evento» cargado/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: '+ Vo. Bo.' }))
    fireEvent.click(screen.getByRole('button', { name: '+ Integrante de comisión' }))
    fireEvent.click(screen.getByRole('button', { name: 'Guardar borrador' }))
    await waitFor(() => expect(enviados.length).toBe(1))
    expect(enviados[0].estado).toBe('borrador')
    expect(Array.isArray(enviados[0].firmantes) && enviados[0].firmantes.length).toBe(2)
  })

  function ponerMinutas(detalle: MinutaDetalle) {
    const enviados: { metodo: string; url: string; cuerpo: Record<string, unknown> }[] = []
    vi.spyOn(globalThis, 'fetch').mockImplementation((input, init) => {
      const url = String(input)
      const responder = (x: unknown) => Promise.resolve(new Response(JSON.stringify(x)))
      if (init?.method && init.method !== 'GET') {
        enviados.push({ metodo: init.method, url, cuerpo: JSON.parse(String(init.body)) })
        return responder(detalle)
      }
      if (url.includes('/opciones/')) return responder(OPCIONES)
      if (url.includes('/proximas/')) return responder([])
      if (/\/minutas\/2\/$/.test(url)) return responder(detalle)
      return responder({ count: 1, next: null, previous: null, results: [detalle] })
    })
    render(
      <MemoryRouter>
        <Minutas />
      </MemoryRouter>,
    )
    return enviados
  }
  const abrirMinuta = async () =>
    fireEvent.click(await screen.findByRole('button', { name: 'MIN-0001/2026' }))

  it('la minuta trae sus puntos, sus acuerdos y lo pendiente, y se corrige', async () => {
    const enviados = ponerMinutas(MINUTA_DETALLE)
    await abrirMinuta()
    expect(await screen.findByText('Revisar calendario de exámenes')).toBeInTheDocument()
    expect(screen.getByText('Comentarios: Traer su lista')).toBeInTheDocument()
    expect(screen.getByText('Se revisó el calendario')).toBeInTheDocument()
    expect(screen.getByText('No asistieron: Invitado de fuera.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Ya se cumplió: De la junta pasada' }))
    await waitFor(() => expect(enviados[0].url).toContain('/acuerdos/4/'))

    fireEvent.click(screen.getByRole('button', { name: 'Escribir o corregir' }))
    const buscar = screen.getByLabelText('Agregar a una persona')
    fireEvent.change(buscar, { target: { value: 'nunez' } })
    fireEvent.keyDown(buscar, { key: 'Enter' })
    fireEvent.click(screen.getByRole('checkbox', { name: 'Ana López' }))
    fireEvent.change(screen.getByLabelText(/Es continuación de/), { target: { value: '1' } })
    fireEvent.click(screen.getByRole('button', { name: 'Subir el punto 2' }))
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
    await waitFor(() => expect(enviados).toHaveLength(2))
    expect(enviados[1].metodo).toBe('PATCH')
    expect(enviados[1].cuerpo).toMatchObject({
      asunto: 'Arranque',
      comentarios: 'Traer su lista',
      continua_de: '1',
      asistentes: [
        { empleado: 1, fue: false },
        { empleado: null, fue: false },
        { empleado: 2, nombre: 'Beto Núñez', fue: true },
      ],
      puntos: [{ id: 8 }, { id: 7 }],
    })
  })

  it('ya aprobada no se corrige ni se le agregan acuerdos', async () => {
    ponerMinutas({ ...MINUTA_DETALLE, estado: 'aprobada', pendientes: [] })
    await abrirMinuta()
    expect(await screen.findByText(/solo se mueve el avance/)).toBeInTheDocument()
    for (const nombre of [/corregir/, /Agregar acuerdo/, /Quitar/, 'Aprobar']) {
      expect(screen.queryByRole('button', { name: nombre })).not.toBeInTheDocument()
    }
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

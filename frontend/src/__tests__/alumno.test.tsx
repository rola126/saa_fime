import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { FichaDeAlumno, PaginaDeAlumno, SolicitudDeAlumno } from '../api/types'
import Alumno from '../pages/Alumno'

const FICHA: FichaDeAlumno = {
  codigo: 'ABCDEFGHJKMN',
  referencia: '260525059812013',
  concepto: 'Credencial',
  monto: '60.00',
  vence: '2026-12-23T16:00:00Z',
  avisada: null,
  situacion: 'por_pagar',
  documento: null,
  rechazo: '',
  revisada: null,
  objecion: '',
  recibo: false,
  por_entregar: [],
}
const PEDIDA: SolicitudDeAlumno = {
  id: 1,
  tipo: 'Constancia de Estudios',
  lleva_pago: true,
  creada: new Date().toISOString(),
  situacion: 'pedida',
  rechazo: '',
  documento: null,
  ficha: null,
}
const PAGINA: PaginaDeAlumno = {
  alumno: { matricula: '25059812', nombre: 'ANA PEÑA RUIZ', estado: 'activo' },
  privacidad: null,
  duracion: 9,
  tipos: [
    {
      id: 1,
      nombre: 'Constancia de Estudios',
      lleva_pago: true,
      campos: [
        {
          clave: 'motivo',
          etiqueta: 'Motivo',
          tipo: 'texto',
          requerido: true,
          opciones: [],
          valor_inicial: '',
        },
      ],
    },
  ],
  solicitudes: [],
  debe: [],
  al_corriente: false,
  estado_de_cuenta: false,
  cuotas: [],
  fichas: [],
  servicios: [],
}
const SIN_ENTRAR = { alumno: null, correo: false }

/** Contesta en orden; guarda lo que se mandó. */
function abrir(...respuestas: [object, number?][]) {
  const enviadas: { ruta: string; cuerpo: unknown; csrf: string }[] = []
  vi.spyOn(globalThis, 'fetch').mockImplementation((url, init) => {
    if (String(url).includes('/privacidad/aviso/'))
      return Promise.resolve(new Response('{"aviso":null}'))
    if (init?.method === 'POST')
      enviadas.push({
        ruta: String(url),
        cuerpo: JSON.parse(init.body as string),
        csrf: new Headers(init.headers).get('X-CSRFToken') ?? '',
      })
    const [cuerpo, status = 200] = respuestas.shift() ?? [{}, 500]
    return Promise.resolve(new Response(JSON.stringify(cuerpo), { status }))
  })
  render(
    <MemoryRouter initialEntries={['/alumnos']}>
      <Routes>
        <Route path="/alumnos" element={<Alumno />} />
        <Route path="/avisar/:codigo" element={<p>Su ficha</p>} />
      </Routes>
    </MemoryRouter>,
  )
  return enviadas
}

const DEBIDO = {
  id: 1,
  concepto: 'Cuota interna',
  monto: '400.00',
  saldo: '400.00',
  parcialidades: false,
  limite: null,
}

const escribir = (etiqueta: string, value: string) =>
  fireEvent.change(screen.getByLabelText(etiqueta), { target: { value } })
const oprimir = (name: string) => fireEvent.click(screen.getByRole('button', { name }))

afterEach(() => vi.restoreAllMocks())

describe('La página de los alumnos', () => {
  it('la primera vez crea su contraseña con el código de ventanilla', async () => {
    document.cookie = 'csrftoken=sello123'
    const enviadas = abrir(
      [SIN_ENTRAR],
      [{ detail: 'El código no es correcto o ya venció. Pide otro.' }, 400],
      [PAGINA],
    )
    await screen.findByRole('heading', { name: 'Tu página de alumno' })
    oprimir('Es mi primera vez, o la olvidé')
    expect(screen.queryByRole('button', { name: /por correo/ })).toBeNull() // sin correo
    escribir('Matrícula', '25059812')
    escribir('Código de 8 números', '1234 5678') // así se lo dictan
    escribir('Tu contraseña nueva', 'circuito-azul-94')
    oprimir('Guardarla y entrar')
    expect(await screen.findByRole('alert')).toHaveTextContent('ya venció')
    oprimir('Guardarla y entrar')
    expect(await screen.findByText('ANA PEÑA RUIZ, matrícula 25059812')).toBeInTheDocument()
    expect(enviadas[1]).toEqual({
      ruta: '/api/portal/contrasena/',
      cuerpo: { matricula: '25059812', codigo: '12345678', contrasena: 'circuito-azul-94' },
      csrf: 'sello123',
    })
  })

  it('pide un documento y ve en qué va; si terminó su sesión, vuelve a entrar', async () => {
    const enviadas = abrir(
      [PAGINA],
      [{ ...PAGINA, solicitudes: [PEDIDA] }],
      [{}, 401],
      [SIN_ENTRAR],
    )
    fireEvent.change(await screen.findByLabelText('¿Qué necesitas?'), { target: { value: '1' } })
    expect(screen.getByText(/lleva la convocatoria de la beca/)).toBeInTheDocument()
    escribir('Motivo', 'Beca')
    oprimir('Pedirlo')
    const lista = within(await screen.findByRole('list'))
    expect(lista.getByText('Constancia de Estudios')).toBeInTheDocument()
    expect(lista.getByText('Ya lo tiene tu secretaria.')).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('Listo')
    expect(enviadas[0].cuerpo).toEqual({ tipo: 1, campos: { motivo: 'Beca' } })
    fireEvent.change(screen.getByLabelText('¿Qué necesitas?'), { target: { value: '1' } })
    escribir('Motivo', 'Otra')
    oprimir('Pedirlo')
    expect(await screen.findByRole('button', { name: 'Entrar' })).toBeInTheDocument()
    expect(screen.getByText(/Tu sesión terminó/)).toBeInTheDocument()
  })

  it('elige qué paga de lo que debe y se hace su ficha', async () => {
    const debe = [
      { ...DEBIDO, id: 7, concepto: 'Cuota interna, enero – junio 2027' },
      {
        id: 8,
        concepto: 'Quinta oportunidad, enero – junio 2027, Física',
        monto: '900.00',
        saldo: '900.00',
        parcialidades: true,
        limite: null,
      },
    ]
    const enviadas = abrir(
      [{ ...PAGINA, debe }],
      [{ adeudos: ['Algo de eso ya tiene ficha.'] }, 400],
      [{ ...PAGINA, debe: [debe[1]], fichas: [FICHA] }],
    )
    await screen.findByRole('heading', { name: 'Lo que debes' })
    expect(screen.queryByText(/Vas al corriente/)).toBeNull()
    expect(screen.getByRole('button', { name: 'Hacer mi ficha por $1,300.00' })).toBeEnabled()
    escribir('Cuánto se paga hoy de Quinta oportunidad, enero – junio 2027, Física', '250')
    expect(screen.getByRole('button', { name: 'Hacer mi ficha por $650.00' })).toBeEnabled()
    fireEvent.click(screen.getByLabelText(/^Quinta oportunidad/))
    oprimir('Hacer mi ficha por $400.00')
    expect(await screen.findByRole('alert')).toHaveTextContent('ya tiene ficha')
    oprimir('Hacer mi ficha por $400.00')
    expect(await screen.findByText('Su ficha')).toBeInTheDocument()
    expect(enviadas[1]).toMatchObject({
      ruta: '/api/portal/ficha/',
      cuerpo: { adeudos: [7], montos: {} },
    })
  })

  it('la cuota dice hasta cuándo, y mientras puede pedir', async () => {
    const cuota = { ...DEBIDO, limite: '2027-01-17' }
    abrir([{ ...PAGINA, debe: [cuota] }])
    expect(await screen.findByText('Tienes hasta el 17 ene 2027 para pagarla.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('tab', { name: /Mis trámites/ }))
    expect(screen.getByRole('button', { name: 'Pedirlo' })).toBeEnabled()
  })

  it('si se le pasó el plazo de su cuota, primero la paga y luego pide', async () => {
    abrir([{ ...PAGINA, cuotas: ['Cuota interna, enero – junio 2027'] }])
    expect(await screen.findByText(/^Primero paga lo que debes/)).toHaveTextContent(
      'Cuota interna, enero – junio 2027',
    )
    expect(screen.queryByRole('button', { name: 'Pedirlo' })).toBeNull()
  })

  it('abre su estado de cuenta, si se llevan los pagos aquí', async () => {
    abrir([{ ...PAGINA, estado_de_cuenta: true }])
    fireEvent.click(await screen.findByRole('tab', { name: /Por pagar/ }))
    expect(await screen.findByRole('link', { name: 'Abrir mi estado de cuenta' })).toHaveAttribute(
      'href',
      '/api/portal/cuenta/',
    )
  })

  it('si ya se revisó y no debe, se lo dice', async () => {
    abrir([{ ...PAGINA, al_corriente: true }])
    fireEvent.click(await screen.findByRole('tab', { name: /Por pagar/ }))
    expect(screen.queryByRole('link', { name: 'Abrir mi estado de cuenta' })).toBeNull()
    expect(await screen.findByText('Vas al corriente: no debes nada.')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Lo que debes' })).toBeNull()
  })

  it('abre su ficha para validarla y pagar, y descarga solo lo que ya está listo', async () => {
    const ficha = { ...FICHA, revisada: '2026-12-20T16:00:00Z', codigo: 'ZYXW' }
    abrir([
      {
        ...PAGINA,
        solicitudes: [
          { ...PEDIDA, id: 2, situacion: 'por_pagar', ficha },
          { ...PEDIDA, id: 3, situacion: 'lista', documento: 'QRST' },
          { ...PEDIDA, id: 4, situacion: 'rechazada', rechazo: 'Falta tu credencial.' },
        ],
        fichas: [FICHA],
        servicios: [{ id: 9, nombre: 'Curso de verano', precio: '500.00' }],
      },
    ])
    const destino = (name: string) => screen.getByRole('link', { name }).getAttribute('href')
    // lo que le cargó otra persona, primero lo valida (pestaña Por pagar)
    await screen.findByText('Falta que digas si está bien lo que se te cobra.')
    expect(destino('Credencial')).toBe('/avisar/ABCDEFGHJKMN')
    // sus trámites y servicios (pestaña Mis trámites)
    fireEvent.click(screen.getByRole('tab', { name: /Mis trámites/ }))
    await screen.findByText('Falta que la pagues.')
    expect(destino('Abrir mi ficha de pago')).toBe('/avisar/ZYXW')
    expect(destino('Descargarlo')).toBe('/api/portal/documentos/QRST/')
    expect(screen.getByText(/No se pudo hacer: Falta tu credencial/)).toBeInTheDocument()
    expect(screen.getByText('Curso de verano')).toBeInTheDocument()
  })

  it('con el módulo apagado dice que está cerrada', async () => {
    abrir([{ detail: 'Cerrada' }, 404])
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('cerrada por ahora'))
  })

  it('al entrar con ?reportar_equipo=7 precarga el equipo y envía el reporte', async () => {
    const enviadas: { ruta: string; cuerpo: unknown }[] = []
    const conMant: PaginaDeAlumno = { ...PAGINA, mantenimiento_activo: true, reportes: [] }
    vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
      const url = String(entrada)
      if (init?.method === 'POST') {
        enviadas.push({ ruta: url, cuerpo: JSON.parse(init.body as string) })
        return Promise.resolve(
          new Response(
            JSON.stringify({
              ...conMant,
              reportes: [
                {
                  id: 1,
                  folio: 'M-0010',
                  titulo: 'No gira el husillo',
                  lugar: 'Taller de máquinas',
                  equipo_nombre: 'Torno paralelo',
                  estado: 'nueva',
                  fecha: '2026-12-27T15:00:00Z',
                  ultimo_avance: '',
                },
              ],
            }),
          ),
        )
      }
      if (url.includes('/portal/equipo/7/')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: 7,
              nombre: 'Torno paralelo',
              lugar: 'Taller de máquinas',
              numero: 'UA-100',
            }),
          ),
        )
      }
      return Promise.resolve(new Response(JSON.stringify(conMant)))
    })
    render(
      <MemoryRouter initialEntries={['/alumnos?reportar_equipo=7']}>
        <Routes>
          <Route path="/alumnos" element={<Alumno />} />
        </Routes>
      </MemoryRouter>,
    )

    expect(await screen.findByText(/Torno paralelo/)).toBeInTheDocument()
    expect(screen.getByLabelText('¿Dónde está?')).toHaveValue('Taller de máquinas')
    escribir('¿Qué falla?', 'No gira el husillo')
    oprimir('Enviar reporte')
    expect(await screen.findByText('M-0010 · No gira el husillo')).toBeInTheDocument()
    expect(enviadas[0]).toMatchObject({
      ruta: '/api/portal/reportar-falla/',
      cuerpo: {
        titulo: 'No gira el husillo',
        lugar: 'Taller de máquinas',
        categoria: 'laboratorio',
        equipo: 7,
      },
    })
  })

  it('muestra aviso de la UAdeC y envía casos en la pestaña Atención', async () => {
    const conAtencion: PaginaDeAlumno = { ...PAGINA, atencion: { casos: [] } }
    const conCaso: PaginaDeAlumno = {
      ...PAGINA,
      atencion: {
        casos: [
          {
            id: 4,
            folio: 'AT-0004',
            tipo: 'duda',
            categoria: 'tramites',
            asunto: 'Duda de constancia',
            mensaje: '¿Cuándo sale?',
            estado: 'abierta',
            limite: '2027-01-05',
            creado: '2026-12-27T15:00:00Z',
            respuestas: [],
          },
        ],
      },
    }
    const enviadas = abrir([conAtencion], [conCaso])
    fireEvent.click(await screen.findByRole('tab', { name: 'Atención' }))
    expect(await screen.findByText(/Defensoría \/ Protocolo de la UAdeC/)).toBeInTheDocument()
    escribir('Asunto', 'Duda de constancia')
    escribir('Mensaje', '¿Cuándo sale?')
    oprimir('Enviar mensaje')
    expect(await screen.findByText('AT-0004 · Duda de constancia')).toBeInTheDocument()
    expect(enviadas[0]).toMatchObject({
      ruta: '/api/atencion/mis-casos/',
      cuerpo: {
        tipo: 'duda',
        categoria: 'tramites',
        asunto: 'Duda de constancia',
        mensaje: '¿Cuándo sale?',
      },
    })
  })

  it('le avisa arriba de las materias con costo, y luego de la que se abre', async () => {
    const encuesta = {
      id: 4,
      titulo: 'Materias intrasemestrales, enero – junio 2027',
      hasta: '2027-02-12',
      abierta: true,
      precio: '800.00',
      puede_apuntarse: true,
      apuntarse_hasta: null,
      empiezan: null,
      materias: [
        {
          id: 1,
          nombre: 'Física',
          semestre: 1,
          optativa: false,
          se_abre: false,
          marcada: false,
          situacion: '' as const,
          docente: '',
          horario: [],
        },
      ],
    }
    abrir([{ ...PAGINA, encuestas: [encuesta] }])
    expect(await screen.findByText(/Se van a abrir y tienen costo/)).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: 'Elegir materias' }))
    expect(screen.getByRole('checkbox', { name: 'Física' })).toBeInTheDocument()
    expect(screen.queryByText(/Se van a abrir y tienen costo/)).not.toBeInTheDocument()
    cleanup()
    const segura = { ...encuesta.materias[0], se_abre: true, marcada: true }
    abrir([{ ...PAGINA, encuestas: [{ ...encuesta, abierta: false, materias: [segura] }] }])
    expect(
      await screen.findByText(/seguro que se abre lo que elegiste: Física. Apúntate/),
    ).toBeVisible()
    cleanup()
    // Ya apuntado, no se le repite: lo ve en lo que debe.
    const suya = { ...segura, situacion: 'por_pagar' as const }
    abrir([{ ...PAGINA, encuestas: [{ ...encuesta, materias: [suya] }] }])
    fireEvent.click(await screen.findByRole('tab', { name: 'Materias' }))
    expect(screen.queryByText(/seguro que se abre lo que elegiste/)).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Ir a pagarla' }))
    expect(screen.getByRole('tab', { name: /Por pagar/ })).toHaveAttribute('aria-selected', 'true')
  })

  it('muestra Extracurriculares con área cubierta, avisa sin bloquear e inscribe', async () => {
    const aviso =
      'Ya cubriste las 40 horas de Salud y Deporte. Puedes inscribirte si gustas, pero estas horas adicionales no se contabilizarán.'
    const ae = {
      progreso: {
        periodo: '2027-1',
        horas_por_ae: 40,
        total_niveles: 6,
        max_horas_total: 240,
        max_liberaciones_por_semestre: 2,
        horas_asistidas_totales: 45,
        horas_validas_totales: 40,
        horas_perdidas_totales: 5,
        niveles_acreditables: 1,
        niveles_liberados: 0,
        liberadas_en_periodo: 0,
        cupo_semestre_restante: 2,
        pendientes_por_liberar: 1,
        liberables_ahora: 1,
        siguiente_nivel: 1,
        siguiente_clave: 'AE1',
        horas_para_siguiente: 0,
        areas: [
          {
            area_id: 1,
            clave: 'salud_deporte',
            nombre: 'Salud y Deporte',
            orden: 1,
            tope_horas: 40,
            horas_asistidas: 45,
            horas_validas: 40,
            horas_perdidas: 5,
            horas_restantes: 0,
            cubierta: true,
          },
        ],
        liberadas: [],
      },
      inscripciones: [],
      disponibles: [
        {
          id: 55,
          area_id: 1,
          area_nombre: 'Salud y Deporte',
          nombre: 'Torneo de futbol',
          descripcion: '',
          periodo: '2027-1',
          horas_valor: 10,
          modalidad: 'presencial' as const,
          ubicacion: 'Cancha',
          link_virtual: '',
          fecha_inicio: '2027-02-01',
          fecha_fin: '2027-02-10',
          fecha_limite_inscripcion: null,
          cupo_maximo: 20,
          cupo_disponible: 5,
          requisitos: '',
          costo: '0.00',
          con_programa: false,
          inscrito: false,
          inscripcion_abierta: true,
          aviso_tope: aviso,
        },
      ],
    }
    const conAE = { ...PAGINA, extracurriculares: ae }
    const trasInscribir = {
      ...conAE,
      aviso_ae: aviso,
      extracurriculares: {
        ...ae,
        disponibles: [{ ...ae.disponibles[0], inscrito: true }],
      },
    }
    const enviadas = abrir([conAE], [trasInscribir])
    fireEvent.click(await screen.findByRole('tab', { name: 'Extracurriculares' }))
    expect(await screen.findByText('Cubierta')).toBeInTheDocument()
    expect(screen.getByText(/Ya cubriste las 40 horas de Salud y Deporte/)).toBeInTheDocument()
    const boton = screen.getByRole('button', { name: 'Inscribirme a Torneo de futbol' })
    expect(boton).not.toBeDisabled()
    fireEvent.click(boton)
    expect(await screen.findByRole('status')).toHaveTextContent('no se contabilizarán')
    expect(enviadas[0]).toMatchObject({
      ruta: '/api/extracurriculares/portal/inscribirse/',
      cuerpo: { actividad: 55 },
    })
  })
})

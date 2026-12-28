import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import type { FichaDePago, Perfil } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import { areasDe } from '../modulos'
import Conceptos from '../pages/administracion/Conceptos'
import Conciliacion from '../pages/Conciliacion'
import Corte from '../pages/Corte'
import HistorialPagos from '../pages/HistorialPagos'
import Pagos from '../pages/Pagos'

let perfil: Partial<Perfil>
vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))

// Quien reduce la foto se prueba en foto.test.tsx: aquí solo importa a qué tamaño se pide.
vi.mock('../api/foto', () => ({
  TICKET_LADO_MAX: 1600,
  MENSAJE_FOTO_ILEGIBLE: 'No es una imagen.',
  reducirFoto: (archivo: File, lado: number) =>
    archivo.type === 'image/jpeg'
      ? Promise.resolve(`data:image/jpeg;base64,${lado}`)
      : Promise.reject(new Error()),
}))

const NADA = { emite: false, cancela: false, ve_reportes: false, mantenimiento: false }
const CAJA = { modulos: ['pagos'], permisos: { ...NADA, confirma_pagos: true } }
/** Valida y además concilia. */
const CONTA = { modulos: ['pagos'], permisos: { ...CAJA.permisos, concilia_pagos: true } }
const CONCEPTO = {
  id: 3,
  clave: 5,
  nombre: 'Constancia',
  precio: '80.00',
  es_inscripcion: false,
  para: ['alumno'],
  activo: true,
}
/** Lo que se manda al cobrar una sola cosa. */
const UNA = [{ concepto: 3, cantidad: 1 }]
const FICHA: FichaDePago = {
  id: 1,
  referencia: '260525059812013',
  codigo: 'ABCDEFGHJKMN',
  alumno: { matricula: '25059812', nombre: 'Ana Peña' },
  tercero: null,
  tipo: 'alumno',
  renglones: [
    {
      concepto: 'Constancia',
      cantidad: 1,
      precio: '80.00',
      importe: '80.00',
      en_parcialidades: false,
    },
  ],
  concepto: 'Constancia',
  monto: '80.00',
  creada: '2026-12-20T16:00:00Z',
  vence: '2026-12-23T16:00:00Z',
  avisada: null,
  folio_ticket: '',
  fecha_ticket: null,
  rechazo: '',
  revisada: null,
  objecion: '',
  documento: null,
  por_entregar: [],
  entregada: null,
  entregada_por: null,
  nota_de_entrega: '',
  situacion: 'por_pagar',
  creada_por: 'sec1',
  pagos: [],
  fotos: [],
}
const UNA_VEZ = FICHA.renglones[0]
const RECIBO = {
  folio: 'UA-7',
  con_pdf: true,
  guardado_por: 'caja',
  guardado: '2026-12-22T18:00:00Z',
}
const PAGADA: FichaDePago = {
  ...FICHA,
  situacion: 'pagada',
  avisada: '2026-12-22T10:00:00Z',
  pagos: [
    {
      id: 9,
      fecha: '2026-12-22',
      monto: '80.00',
      clave: 'R-2',
      motivo: '',
      confirmado_por: 'caja',
      confirmado: '2026-12-22T18:00:00Z',
      motivo_anulacion: '',
      anulado_por: null,
      anulado: null,
      deposito: {
        fecha: '2026-12-23',
        descripcion: 'SPEI R-2 ANA',
        archivo: 'dic.csv',
        subido: '2026-12-22T17:00:00Z',
        subido_por: 'caja',
        conciliado_por: 'jefe',
      },
      recibo: null,
    },
    {
      id: 8,
      fecha: '2026-12-21',
      monto: '80.00',
      clave: 'R-1',
      motivo: '',
      confirmado_por: 'caja',
      confirmado: '2026-12-21T18:00:00Z',
      motivo_anulacion: 'Era de otra persona',
      anulado_por: 'jefe',
      anulado: '2026-12-21T19:00:00Z',
      deposito: null,
      recibo: RECIBO,
    },
  ],
}

type Respuesta = [cuerpo: unknown, estado?: number]
type Responder = (metodo: string, ruta: string) => Respuesta | undefined

function abrir(ruta: string, ficha = FICHA, responder: Responder = () => undefined) {
  const enviadas: { ruta: string; cuerpo: unknown }[] = []
  vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
    const url = String(entrada).replace('/api', '')
    const metodo = init?.method ?? 'GET'
    const cuerpoEnviado = init?.body
    if (cuerpoEnviado instanceof FormData)
      enviadas.push({
        ruta: url,
        cuerpo: ((cuerpoEnviado.get('archivo') ?? cuerpoEnviado.get('pdf')) as File | null)?.name,
      })
    else if (cuerpoEnviado) enviadas.push({ ruta: url, cuerpo: JSON.parse(String(cuerpoEnviado)) })
    const [cuerpo, estado = 200] =
      responder(metodo, url) ??
      (url.startsWith('/pagos/conceptos/')
        ? [
            [
              CONCEPTO,
              { ...CONCEPTO, id: 4, nombre: 'Viejo', activo: false },
              { ...CONCEPTO, id: 6, nombre: 'Cuota interna', en_cuenta: true },
            ],
          ]
        : url === '/pagos/alumnos/25059812/'
          ? [FICHA.alumno]
          : /fichas\/(\d|$)/.test(url)
            ? [url.endsWith('/documento/') ? [] : ficha]
            : url.startsWith('/pagos/fichas/?')
              ? [{ count: 1, results: [ficha] }]
              : [{}, 404])
    return Promise.resolve(new Response(JSON.stringify(cuerpo), { status: estado }))
  })
  render(
    <Avisos>
      <MemoryRouter initialEntries={[ruta]}>
        <Routes>
          <Route path="pagos/:id?" element={<Pagos />} />
          <Route path="pagos/alumno/:matricula" element={<HistorialPagos />} />
          <Route path="pagos/cliente/:tercero" element={<HistorialPagos />} />
          <Route path="conciliacion" element={<Conciliacion />} />
          <Route path="corte" element={<Corte />} />
          <Route path="conceptos" element={<Conceptos />} />
        </Routes>
      </MemoryRouter>
    </Avisos>,
  )
  return enviadas
}

const escribir = (etiqueta: string | RegExp, value: string) =>
  fireEvent.change(screen.getByLabelText(etiqueta), { target: { value } })

afterEach(() => vi.restoreAllMocks())

describe('Fichas de pago', () => {
  it('dice de quién es la matrícula, solo ofrece lo que se cobra y abre la ficha hecha', async () => {
    perfil = CAJA
    const enviadas = abrir('/pagos/nueva')
    await screen.findByRole('option', { name: 'Constancia, $80.00' })
    expect(screen.queryByRole('option', { name: /Viejo|Cuota/ })).not.toBeInTheDocument()
    const panel = within(screen.getByRole('dialog'))
    expect(panel.getByRole('link', { name: 'Adeudos' })).toHaveAttribute('href', '/adeudos')
    for (const [matricula, dice] of [
      ['1', 'No hay ningún alumno con esa matrícula.'],
      ['25059812', 'Ana Peña'],
    ]) {
      escribir('Matrícula', matricula)
      expect(panel.queryByText(dice)).not.toBeInTheDocument()
      fireEvent.blur(screen.getByLabelText('Matrícula'))
      expect(await panel.findByText(dice)).toBeInTheDocument()
    }
    escribir('Qué va a pagar', '3')
    fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
    expect(await screen.findByRole('dialog', { name: 'Ana Peña' })).toBeInTheDocument()
    expect(enviadas).toEqual([
      { ruta: '/pagos/fichas/', cuerpo: { tipo: 'alumno', matricula: '25059812', renglones: UNA } },
    ])
  })

  it('desde un documento de Trámites ya sale todo puesto y se entrega con esa ficha', async () => {
    perfil = CAJA
    const doc = { codigo: 'ABCDEFGHJKMN', folio: 'CE-1', tipo: 'CONSTANCIA', alumno: FICHA.alumno }
    const enviadas = abrir('/pagos/nueva?documento=CE-1', FICHA, (_, ruta) =>
      ruta === '/documentos/CE-1/' ? [doc] : undefined,
    )
    expect(await screen.findByText(/se libera CONSTANCIA, CE-1/)).toBeInTheDocument()
    expect(screen.getByLabelText('Matrícula')).toHaveValue('25059812')
    expect(screen.getByLabelText('Matrícula')).toHaveAttribute('readonly')
    await waitFor(() => expect(screen.getByLabelText('Qué va a pagar')).toHaveValue('3'))
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
    await screen.findByRole('dialog', { name: 'Ana Peña' })
    expect(enviadas).toEqual([
      {
        ruta: '/pagos/fichas/',
        cuerpo: {
          tipo: 'alumno',
          matricula: '25059812',
          renglones: UNA,
          documento: 'ABCDEFGHJKMN',
        },
      },
    ])
  })

  it('si acepta parcialidades, dice que se descuenta lo que depositó', async () => {
    perfil = CAJA
    abrir('/pagos/1', { ...FICHA, renglones: [{ ...UNA_VEZ, en_parcialidades: true }] })
    await screen.findByLabelText('Monto depositado')
    escribir('Monto depositado', '80')
    expect(screen.queryByText(/lo que falte lo sigue debiendo/)).toBeNull()
    escribir('Monto depositado', '70')
    expect(screen.getByText(/lo que falte lo sigue debiendo/)).toBeInTheDocument()
  })

  it('confirma con lo del estado de cuenta; si no cuadra, pide por qué se acepta', async () => {
    perfil = CAJA
    const enviadas = abrir('/pagos/1')
    await screen.findByLabelText('Monto depositado')
    escribir('Folio del ticket o clave de rastreo', 'R-7')
    escribir('Fecha del depósito', '2026-12-22')
    escribir('Monto depositado', '80')
    expect(screen.queryByLabelText(/No cuadra/)).not.toBeInTheDocument()
    escribir('Monto depositado', '70')
    expect(screen.getByLabelText(/No cuadra/)).toBeRequired()
    expect(screen.getByText('La ficha es de $80.00.')).toBeInTheDocument()
    escribir('Fecha del depósito', '2026-12-24')
    expect(screen.getByText(/después del vencimiento/)).toBeInTheDocument()
    escribir(/No cuadra/, 'Lo autorizó la dirección')
    fireEvent.click(screen.getByRole('button', { name: 'Validar pago' }))
    await screen.findByText('Quedó validado el pago de Ana Peña.')
    expect(enviadas).toEqual([
      {
        ruta: '/pagos/fichas/1/confirmar/',
        cuerpo: {
          clave: 'R-7',
          fecha: '2026-12-24',
          monto: '70',
          motivo: 'Lo autorizó la dirección',
        },
      },
    ])
  })

  it('le manda su enlace por WhatsApp o correo, y ve lo que dice que está mal', async () => {
    const ventana = vi.spyOn(window, 'open').mockReturnValue(null)
    const objecion = 'Yo no pedí esto'
    perfil = { ...CAJA, direccion_alumnos: 'https://alumnos.fime.test' }
    abrir('/pagos/1', { ...FICHA, revisada: '2026-12-21T16:00:00Z', objecion })
    const panel = within(await screen.findByRole('dialog', { name: 'Ana Peña' }))
    expect(panel.getByText('Quien paga dice que algo está mal')).toBeInTheDocument()
    expect(panel.getByText(objecion)).toBeInTheDocument()
    escribir('Su celular', '123')
    fireEvent.click(panel.getByRole('button', { name: 'WhatsApp' }))
    expect(panel.getByRole('alert')).toHaveTextContent('10 dígitos')
    expect(ventana).not.toHaveBeenCalled()
    escribir('Su celular', '866 123 4567')
    fireEvent.click(panel.getByRole('button', { name: 'WhatsApp' }))
    const enlace = encodeURIComponent('https://alumnos.fime.test/avisar/ABCDEFGHJKMN')
    expect(ventana.mock.calls[0][0]).toMatch(/^https:\/\/wa\.me\/528661234567\?text=/)
    expect(ventana.mock.calls[0][0]).toContain(enlace)
    expect(panel.getByRole('link', { name: 'Correo' }).getAttribute('href')).toContain(enlace)
  })

  it.each([
    ['', { avisada: true }],
    ['MBAN01', { avisada: true, folio: 'MBAN01' }],
  ])(
    'en ventanilla se anota la transferencia, con su clave si la trae: %s',
    async (clave, cuerpo) => {
      perfil = { modulos: ['pagos'], permisos: NADA } // cualquiera lo anota
      const enviadas = abrir('/pagos/1')
      fireEvent.click(await screen.findByRole('button', { name: 'Avisó que ya transfirió' }))
      escribir('Clave de rastreo, si la trae', clave)
      fireEvent.click(screen.getByRole('button', { name: 'Anotar el aviso' }))
      await screen.findByText('Anotado: ya está en «Por validar».')
      cleanup()
      abrir('/pagos/1', { ...FICHA, situacion: 'por_rastrear', avisada: '2026-12-21T16:00:00Z' })
      const panel = within(await screen.findByRole('dialog', { name: 'Ana Peña' }))
      const pasos = panel.getAllByRole('listitem').filter((li) => li.closest('.circuito'))
      expect(pasos.map((li) => li.className)).toEqual(['cerrado', 'cerrado', 'abierto', 'apagado'])
      expect(pasos[2]).toHaveTextContent('Falta validar el pago')
      expect(panel.queryByRole('button', { name: 'Imprimir la ficha' })).not.toBeInTheDocument()
      expect(panel.getByRole('button', { name: 'Quitar el aviso' })).toBeInTheDocument()
      expect(enviadas).toEqual([{ ruta: '/pagos/fichas/1/avisar/', cuerpo }])
    },
  )

  it('sube la foto del ticket con sus indicaciones y sigue en la ficha', async () => {
    perfil = { modulos: ['pagos'], permisos: NADA }
    const enviadas = abrir('/pagos/1')
    const campo = await screen.findByLabelText('Subir foto del ticket')
    expect(campo).toHaveAccessibleDescription(/por atrás.*matrícula.*por enfrente, con la firma/)
    const elegir = (tipo: string) =>
      fireEvent.change(campo, { target: { files: [new File(['x'], 'ticket', { type: tipo })] } })
    elegir('application/pdf')
    expect(await screen.findByText('No es una imagen.')).toBeInTheDocument()
    elegir('image/jpeg')
    await waitFor(() =>
      expect(enviadas).toEqual([
        { ruta: '/pagos/fichas/1/fotos/', cuerpo: { foto: 'data:image/jpeg;base64,1600' } },
      ]),
    )
    expect(screen.getByRole('dialog', { name: 'Ana Peña' })).toBeInTheDocument()
  })

  it.each([
    ['por_rastrear', FICHA, 1],
    ['pagada', PAGADA, 0],
  ] as const)(
    '%s: se ve su foto; solo se quita si falta confirmar',
    async (situacion, f, quitar) => {
      perfil = CAJA
      URL.createObjectURL = vi.fn(() => 'blob:ticket')
      URL.revokeObjectURL = vi.fn()
      abrir('/pagos/1', { ...f, situacion, fotos: [7] })
      const imagen = await screen.findByRole('img', { name: /Foto 1 del ticket/ })
      expect(imagen).toHaveAttribute('src', 'blob:ticket')
      fireEvent.click(imagen.closest('button')!)
      expect(screen.getByRole('link', { name: 'Abrir aparte' })).toHaveAttribute(
        'href',
        'blob:ticket',
      )
      expect(screen.getByRole('button', { name: 'Acercar (+)' })).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Rotar ↻' })).toBeInTheDocument()
      fireEvent.click(screen.getByRole('button', { name: 'Cerrar' }))
      expect(screen.queryAllByRole('button', { name: 'Quitar la foto 1' })).toHaveLength(quitar)
    },
  )

  it('desde la ficha se ve todo lo que ha pagado el alumno, y aparte lo marcado a mano', async () => {
    perfil = CAJA
    const historial = {
      alumno: FICHA.alumno,
      total: '1280.00',
      conciliado: '1200.00',
      pagos: [
        {
          ficha: 1,
          referencia: 'R1',
          concepto: 'Inscripción',
          fecha: '2026-12-22',
          monto: '1200.00',
          clave: 'MBAN01',
          conciliado: true,
          recibo: 'UA-7',
        },
        {
          ficha: 2,
          referencia: 'R2',
          concepto: 'Constancia',
          fecha: '2026-12-01',
          monto: '80.00',
          clave: '77',
          conciliado: false,
          recibo: '',
        },
      ],
      a_mano: [
        {
          codigo: 'ABCDEFGHJKMN',
          folio: null,
          nombre: 'Kárdex',
          fecha: '2026-11-20T16:00:00Z',
          cancelado: false,
          recibo: 'CAJA-7',
        },
      ],
    }
    abrir('/pagos/1', FICHA, (_, ruta) =>
      ruta === '/pagos/alumnos/25059812/pagos/' ? [historial] : undefined,
    )
    fireEvent.click(await screen.findByRole('link', { name: 'Ver todo lo que ha pagado' }))
    expect(await screen.findByText('Ha pagado $1,280.00 en 2 pagos.')).toBeInTheDocument()
    const fila = screen.getByRole('row', { name: /Inscripción/ })
    expect(fila).toHaveTextContent('22 dic 2026Inscripción$1,200.00MBAN01ConciliadoUA-7R1')
    expect(within(fila).getByRole('link')).toHaveAttribute('href', '/pagos/1')
    expect(screen.getByRole('row', { name: /Constancia/ })).toHaveTextContent('Falta')
    expect(screen.getByText(/Ya conciliado con el banco: \$1,200.00/)).toBeInTheDocument()
    expect(screen.getByRole('row', { name: /Kárdex/ })).toHaveTextContent('CAJA-7')
    cleanup()
    abrir('/pagos/alumno/25059812', FICHA, () => [{ ...historial, pagos: [], a_mano: [] }])
    expect(await screen.findByText(/Todavía no tiene pagos/)).toBeInTheDocument()
    expect(screen.queryByRole('table')).toBeNull()
  })

  it('lo pagado que falta entregar se ve en la lista y se hace desde su ficha', async () => {
    perfil = { ...CAJA, modulos: ['pagos', 'tramites'] }
    const debe = { ...PAGADA, por_entregar: ['Constancia', 'Constancia'] }
    abrir('/pagos?estado=por_entregar', debe)
    expect(await screen.findByText('Falta entregar')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Por entregar' })).toBeInTheDocument()
    cleanup()
    abrir('/pagos/1', debe)
    expect(await screen.findByText('Constancia (2)')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Hacer el documento' })).toHaveAttribute(
      'href',
      '/emitir?ficha=1',
    )
  })

  it('lo que no sale de Trámites se anota a mano, y se puede corregir', async () => {
    perfil = CAJA
    const debe = { ...PAGADA, por_entregar: ['Credencial'] }
    let enviadas = abrir('/pagos/1', debe)
    fireEvent.click(await screen.findByRole('button', { name: 'Ya se le entregó' }))
    // sin el módulo de Trámites no se le ofrece hacerlo
    expect(screen.queryByRole('link', { name: 'Hacer el documento' })).toBeNull()
    escribir(/Qué se le dio/, 'A su mamá')
    fireEvent.click(screen.getByRole('button', { name: 'Anotar la entrega' }))
    const ruta = '/pagos/fichas/1/entregar/'
    await waitFor(() =>
      expect(enviadas).toEqual([{ ruta, cuerpo: { entregada: true, nota: 'A su mamá' } }]),
    )
    cleanup()
    enviadas = abrir('/pagos/1', {
      ...PAGADA,
      entregada: '2026-12-22T16:00:00Z',
      entregada_por: 'caja',
      nota_de_entrega: 'A su mamá',
    })
    expect(await screen.findByText('Ya se le entregó. A su mamá')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Todavía no se le entrega' }))
    await waitFor(() =>
      expect(enviadas).toEqual([{ ruta, cuerpo: { entregada: false, nota: '' } }]),
    )
  })

  it('elige el documento que se libera con el pago', async () => {
    perfil = CAJA
    const documento = {
      codigo: 'ABCDEFGHJKMN',
      folio: 'CE-1',
      nombre: 'Constancia de estudios',
      fecha: '2026-12-20T16:00:00Z',
      cancelado: false,
      recibo: '',
    }
    const enviadas = abrir('/pagos/1', FICHA, (metodo, ruta) =>
      ruta.endsWith('/documento/') ? (metodo === 'GET' ? [[documento]] : [FICHA]) : undefined,
    )
    fireEvent.click(await screen.findByRole('button', { name: /^Entregar Constancia de estudios/ }))
    await waitFor(() =>
      expect(enviadas).toEqual([
        { ruta: '/pagos/fichas/1/documento/', cuerpo: { documento: 'ABCDEFGHJKMN' } },
      ]),
    )
    cleanup()
    abrir('/pagos/1', { ...FICHA, documento })
    expect(await screen.findByText(/Se libera solo al validar/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Quitar el documento' })).toBeInTheDocument()
    cleanup()
    abrir('/pagos/1', { ...PAGADA, documento })
    expect(await screen.findByText(/Ya se liberó/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Quitar el documento' })).toBeNull()
  })

  it.each([
    ['El monto no es el de la ficha.', '', 'El monto no es el de la ficha.'],
    ['otro', 'Pasa a caja con tu ticket.', 'Pasa a caja con tu ticket.'],
  ])(
    'rechaza el aviso con un motivo de la lista o escrito: %s',
    async (opcion, escrito, motivo) => {
      perfil = CAJA
      const enviadas = abrir('/pagos/1', { ...FICHA, situacion: 'por_rastrear' })
      fireEvent.click(await screen.findByRole('button', { name: 'Rechazar el aviso' }))
      escribir('¿Por qué se rechaza?', opcion)
      if (escrito) escribir('Escribe el motivo', escrito)
      else expect(screen.queryByLabelText('Escribe el motivo')).toBeNull()
      fireEvent.click(screen.getByRole('button', { name: 'Rechazar y avisarle' }))
      expect(await screen.findByText(/ya puede ver el motivo/)).toBeInTheDocument()
      expect(enviadas).toEqual([{ ruta: '/pagos/fichas/1/rechazar/', cuerpo: { motivo } }])
    },
  )

  it('solo se rechaza lo avisado, y el recorrido dice por qué', async () => {
    perfil = CAJA
    abrir('/pagos/1', { ...FICHA, rechazo: 'La foto no se lee.' })
    expect(await screen.findByText('La foto no se lee.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Rechazar el aviso' })).toBeNull()
    cleanup()
    perfil = { modulos: ['pagos'], permisos: NADA }
    abrir('/pagos/1', { ...FICHA, situacion: 'por_rastrear' })
    await screen.findByText('Falta validar el pago')
    expect(screen.queryByRole('button', { name: 'Rechazar el aviso' })).toBeNull()
  })

  it('trae puesto el folio que escribió el alumno, para compararlo', async () => {
    perfil = CAJA
    abrir('/pagos/1', { ...FICHA, situacion: 'por_rastrear', folio_ticket: 'T45' })
    const folio = await screen.findByLabelText('Folio del ticket o clave de rastreo')
    expect(folio).toHaveValue('T45')
    expect(screen.getByText(/Es el que dio al avisar/)).toBeInTheDocument()
  })

  it('desde Inicio se llega directo a lo que falta rastrear', async () => {
    perfil = CAJA
    abrir('/pagos?estado=por_rastrear')
    const filtro = await screen.findByRole('button', { name: 'Por validar' })
    expect(filtro).toHaveAttribute('aria-pressed', 'true')
  })

  it('muestra junto al folio que ese depósito ya se usó', async () => {
    perfil = CAJA
    abrir('/pagos/1', FICHA, (metodo) =>
      metodo === 'POST' ? [{ clave: ['Ese depósito ya se usó.'] }, 400] : undefined,
    )
    await screen.findByLabelText('Monto depositado')
    fireEvent.submit(screen.getByRole('form', { name: 'Validar el pago' }))
    expect(await screen.findByText('Ese depósito ya se usó.')).toBeInTheDocument()
  })

  it('una pagada cuenta lo que pasó, ya no se imprime y se anula con su motivo', async () => {
    perfil = CONTA
    const enviadas = abrir('/pagos/1', PAGADA)
    const panel = within(await screen.findByRole('dialog', { name: 'Ana Peña' }))
    const pasos = panel.getAllByRole('listitem').filter((li) => li.closest('.circuito'))
    const clases = ['cerrado', 'fundido', 'cerrado', 'cerrado', 'cerrado']
    expect(pasos.map((li) => li.className)).toEqual(clases)
    expect(pasos[1]).toHaveTextContent('Era de otra persona')
    expect(pasos[2]).toHaveTextContent('Avisó que ya transfirió') // por orden de hora
    expect(pasos[3]).toHaveTextContent('$80.00 del 22 dic 2026')
    expect(panel.queryByRole('button', { name: 'Imprimir la ficha' })).not.toBeInTheDocument()
    expect(panel.queryByRole('button', { name: 'Validar pago' })).not.toBeInTheDocument()

    fireEvent.click(panel.getByRole('button', { name: 'Anular esta validación' }))
    escribir('¿Por qué se anula?', 'Me equivoqué')
    fireEvent.click(panel.getByRole('button', { name: 'Anular' }))
    await screen.findByText(/Se anuló la validación/)
    expect(enviadas).toEqual([
      { ruta: '/pagos/fichas/1/anular/', cuerpo: { pago: 9, motivo: 'Me equivoqué' } },
    ])
  })

  it('caja no anula lo que ya está conciliado con el banco', async () => {
    perfil = CAJA
    abrir('/pagos/1', PAGADA)
    expect(await screen.findByText(/quien concilia tiene que deshacerlo/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Anular esta validación' })).not.toBeInTheDocument()
    cleanup()
    abrir('/pagos/1', { ...PAGADA, pagos: [{ ...PAGADA.pagos[0], deposito: null }] })
    expect(
      await screen.findByRole('button', { name: 'Anular esta validación' }),
    ).toBeInTheDocument()
  })

  it('a un externo le cobra varios servicios con su cantidad, y nunca una constancia', async () => {
    perfil = { modulos: ['pagos'], permisos: NADA }
    const curso = { ...CONCEPTO, id: 5, nombre: 'Curso', precio: '500.00', para: ['externo'] }
    const aula = { ...curso, id: 6, nombre: 'Renta de aula', precio: '900.50' }
    const deFuera: FichaDePago = {
      ...FICHA,
      tipo: 'externo',
      alumno: { matricula: '', nombre: 'Aceros del Norte' },
      tercero: 4,
      concepto: 'Curso (3), Renta de aula',
      monto: '2400.50',
      renglones: [
        { ...UNA_VEZ, concepto: 'Curso', cantidad: 3, precio: '500.00', importe: '1500.00' },
        { ...UNA_VEZ, concepto: 'Renta de aula', precio: '900.50', importe: '900.50' },
      ],
    }
    const enviadas = abrir('/pagos/nueva', deFuera, (_, ruta) =>
      ruta.startsWith('/pagos/terceros/?q=')
        ? [[{ id: 4, nombre: 'Aceros del Norte' }]]
        : ruta === '/pagos/conceptos/'
          ? [[CONCEPTO, curso, aula]]
          : undefined,
    )
    await screen.findByRole('option', { name: /Constancia/ })
    expect(screen.queryByRole('option', { name: /Curso/ })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Externo' }))
    expect(screen.queryByRole('option', { name: /Constancia/ })).toBeNull()
    expect(screen.queryByLabelText('Matrícula')).toBeNull()
    escribir('Nombre de la persona o empresa', 'aceros')
    await waitFor(() =>
      expect(document.querySelector('#clientes option')).toHaveValue('Aceros del Norte'),
    )
    escribir('Qué va a pagar', '5')
    escribir('Cantidad', '3')
    fireEvent.click(screen.getByRole('button', { name: 'Agregar otro servicio' }))
    const segundo = within(screen.getByRole('group', { name: 'Servicio 2' }))
    fireEvent.change(segundo.getByLabelText('Qué va a pagar'), { target: { value: '6' } })
    expect(screen.getByText('Total: $2,400.50')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))

    expect(await screen.findByText('3 × Curso: $1,500.00')).toBeInTheDocument()
    expect(enviadas).toEqual([
      {
        ruta: '/pagos/fichas/',
        cuerpo: {
          tipo: 'externo',
          cliente: 'aceros',
          renglones: [
            { concepto: 5, cantidad: 3 },
            { concepto: 6, cantidad: 1 },
          ],
        },
      },
    ])
    expect(screen.queryByText('Lo que se entrega')).toBeNull() // las constancias son de alumnos
    expect(screen.getByRole('link', { name: 'Ver todo lo que ha pagado' })).toHaveAttribute(
      'href',
      '/pagos/cliente/4',
    )
  })

  it('valida juntos los que cuadran y dice por qué se queda el que no', async () => {
    perfil = { modulos: ['pagos'], permisos: { ...NADA, confirma_pagos: true } }
    const aviso = { situacion: 'por_rastrear' as const, avisada: '2026-12-21T16:00:00Z' }
    const fichas = [
      { ...FICHA, ...aviso, folio_ticket: 'T1', fecha_ticket: '2026-12-21' },
      { ...FICHA, ...aviso, id: 2, alumno: { matricula: '2', nombre: 'LUIS MORA' } },
    ]
    const enviadas = abrir('/pagos?estado=por_rastrear', FICHA, (_, ruta) =>
      ruta.startsWith('/pagos/fichas/?')
        ? [{ count: 2, results: fichas }]
        : ruta === '/pagos/fichas/varios/'
          ? [{ validadas: [1], errores: { 2: { clave: 'Ese depósito ya se usó.' } } }]
          : undefined,
    )
    fireEvent.click(await screen.findByRole('button', { name: 'Validar varios' }))
    const luis = within(screen.getByRole('listitem', { name: 'LUIS MORA' }))
    // Sin su folio y su fecha no hay con qué compararlo.
    expect(luis.getByRole('checkbox')).toBeDisabled()
    fireEvent.change(luis.getByLabelText('Folio o clave de rastreo'), { target: { value: 'T1' } })
    fireEvent.change(luis.getByLabelText('Fecha del depósito'), { target: { value: '2026-12-21' } })
    for (const casilla of screen.getAllByRole('checkbox')) fireEvent.click(casilla)
    fireEvent.click(screen.getByRole('button', { name: 'Validar 2 pagos, $160.00' }))
    expect(await luis.findByText('Ese depósito ya se usó.')).toBeInTheDocument()
    expect(screen.getByText('Quedó validado 1 pago.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Marca los que cuadran' })).toBeDisabled()
    expect(enviadas).toEqual([
      {
        ruta: '/pagos/fichas/varios/',
        cuerpo: {
          pagos: [
            { ficha: 1, clave: 'T1', fecha: '2026-12-21' },
            { ficha: 2, clave: 'T1', fecha: '2026-12-21' },
          ],
        },
      },
    ])
  })

  it('quien no valida pagos no ve cómo validar varios', async () => {
    perfil = { modulos: ['pagos'], permisos: NADA }
    abrir('/pagos?estado=por_rastrear')
    await screen.findByRole('link', { name: FICHA.alumno.nombre })
    expect(screen.queryByRole('button', { name: 'Validar varios' })).toBeNull()
    expect(screen.queryByText('Los que ya pagaron sin avisar aquí')).toBeNull()
  })

  it('caja sube a los que ya pagaron por el camino de siempre', async () => {
    perfil = { modulos: ['pagos'], permisos: { ...NADA, confirma_pagos: true } }
    const enviadas = abrir('/pagos', FICHA, (metodo, ruta) =>
      metodo === 'POST' && ruta.endsWith('/importar/') ? [{ nuevos: 3, ya_estaban: 1 }] : undefined,
    )
    fireEvent.click(await screen.findByText('Cargar desde Excel'))
    fireEvent.change(screen.getByLabelText('Archivo de Excel'), {
      target: { files: [new File(['x'], 'pagos.xlsx')] },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Cargar pagos' }))
    expect(await screen.findByText('Pagos validados: 3. Ya estaban: 1.')).toBeInTheDocument()
    expect(enviadas.map((e) => e.ruta)).toEqual(['/pagos/fichas/importar/'])
  })

  it('un egresado sale como exalumno, por su matrícula o por su nombre', async () => {
    perfil = { modulos: ['pagos'], permisos: NADA }
    const paraEx = { ...CONCEPTO, para: ['alumno', 'exalumno'] }
    const enviadas = abrir('/pagos/nueva', FICHA, (_, ruta) =>
      ruta === '/pagos/alumnos/25059812/'
        ? [{ ...FICHA.alumno, tipo: 'exalumno' }]
        : ruta === '/pagos/conceptos/'
          ? [[paraEx]]
          : ruta.startsWith('/pagos/terceros/')
            ? [[]]
            : ruta === '/pagos/fichas/'
              ? [{ renglones: 'No se pudo.' }, 400]
              : undefined,
    )
    await screen.findByRole('option', { name: /Constancia/ })
    escribir('Matrícula', '25059812')
    fireEvent.blur(screen.getByLabelText('Matrícula'))
    expect(await screen.findByRole('button', { name: 'Exalumno' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    escribir('Qué va a pagar', '3')
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
    expect(await screen.findByText('No se pudo.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Exalumno' }))
    escribir('Matrícula o nombre completo', 'Rosa Díaz')
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
    await waitFor(() => expect(enviadas).toHaveLength(2))
    expect(enviadas.map((e) => e.cuerpo)).toEqual([
      { tipo: 'exalumno', matricula: '25059812', renglones: UNA },
      { tipo: 'exalumno', cliente: 'Rosa Díaz', renglones: UNA },
    ])
  })

  it('guarda el recibo oficial del pago, con su PDF si lo trae', async () => {
    perfil = CAJA
    const enviadas = abrir('/pagos/1', PAGADA)
    const panel = within(await screen.findByRole('dialog', { name: 'Ana Peña' }))
    expect(panel.getByText('Tenía el recibo oficial UA-7.')).toBeInTheDocument() // el anulado
    fireEvent.click(await panel.findByRole('button', { name: 'Guardar el recibo oficial' }))
    escribir('Número del recibo', 'UA-8')
    fireEvent.change(screen.getByLabelText('PDF del recibo'), {
      target: { files: [new File(['%PDF-'], 'recibo.pdf')] },
    })
    fireEvent.submit(screen.getByRole('form', { name: 'Guardar el recibo oficial' }))
    await waitFor(() =>
      expect(enviadas).toEqual([{ ruta: '/pagos/fichas/1/recibo/', cuerpo: 'recibo.pdf' }]),
    )
    await waitFor(() => expect(screen.queryByRole('form', { name: /recibo oficial/ })).toBeNull())
  })

  it('si el recibo ya es de otra ficha lo dice; quien no valida solo lo ve', async () => {
    perfil = CONTA
    const conRecibo = { ...PAGADA, pagos: [{ ...PAGADA.pagos[0], recibo: RECIBO }] }
    abrir('/pagos/1', conRecibo, (metodo) =>
      metodo === 'POST' ? [{ folio: ['Ese recibo ya está en la ficha 26.'] }, 400] : undefined,
    )
    fireEvent.click(await screen.findByRole('button', { name: 'Cambiar el recibo' }))
    expect(screen.getByLabelText('Número del recibo')).toHaveValue('UA-7')
    fireEvent.submit(screen.getByRole('form', { name: 'Guardar el recibo oficial' }))
    expect(await screen.findByText('Ese recibo ya está en la ficha 26.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Anular esta validación' }))
    expect(screen.getByText(/Cancela también su recibo oficial/)).toBeInTheDocument()
    cleanup()
    perfil = { modulos: ['pagos'], permisos: NADA }
    abrir('/pagos/1', conRecibo)
    expect(await screen.findByRole('button', { name: 'Ver el recibo' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /(Cambiar|Quitar) el recibo/ })).toBeNull()
  })

  it('quien no valida ve e imprime la ficha, pero no la mueve', async () => {
    perfil = { modulos: ['pagos'], permisos: NADA }
    abrir('/pagos/1', FICHA, (_, ruta) =>
      ruta.endsWith('/pdf/') ? [{ detail: 'Faltan los datos de la cuenta.' }, 409] : undefined,
    )
    vi.spyOn(window, 'open').mockReturnValue(null)
    fireEvent.click(await screen.findByRole('button', { name: 'Imprimir la ficha' }))
    expect(await screen.findByText('Faltan los datos de la cuenta.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Validar pago' })).not.toBeInTheDocument()
  })

  it('caja valida, contabilidad concilia y los precios llevan su permiso', () => {
    const enlaces = (cambios: Partial<Perfil>) =>
      areasDe({ ...CAJA, es_admin: false, ...cambios } as Perfil)
        .find((a) => a.clave === 'pagos')
        ?.enlaces.map((e) => e.texto)
    expect(enlaces({ permisos: NADA })).toEqual(['Fichas de pago', 'Adeudos'])
    expect(enlaces({})).toEqual(['Fichas de pago', 'Adeudos', 'Corte de caja'])
    const concilia = { permisos: { ...NADA, concilia_pagos: true } } as unknown as Partial<Perfil>
    expect(enlaces(concilia)).toEqual([
      'Fichas de pago',
      'Adeudos',
      'Conciliación',
      'Corte de caja',
    ])
    const precios = { permisos: { ...NADA, pone_precios: true } } as unknown as Partial<Perfil>
    expect(enlaces(precios)).toEqual(['Fichas de pago', 'Adeudos', 'Conceptos y precios'])
    const cuentas = { permisos: { ...NADA, ve_cuentas: true } } as unknown as Partial<Perfil>
    expect(enlaces(cuentas)).toEqual(['Fichas de pago', 'Adeudos', 'Entradas y salidas'])
    expect(enlaces({ es_admin: true })).toEqual([
      'Fichas de pago',
      'Adeudos',
      'Conciliación',
      'Corte de caja',
      'Entradas y salidas',
      'Conceptos y precios',
      'Cuenta de banco',
    ])
  })

  it('el corte: lo cobrado por concepto, por mes y por día', async () => {
    perfil = CAJA
    const montos = (conciliado: [number, string], validado: [number, string]) => ({
      conciliado: { pagos: conciliado[0], total: conciliado[1] },
      validado: { pagos: validado[0], total: validado[1] },
    })
    const nov = {
      mes: '2026-11-01',
      ...montos([2, '1280.50'], [1, '70.00']),
      dias: [{ fecha: '2026-11-30', ...montos([2, '1280.50'], [0, '0.00']) }],
    }
    const oct = { ...nov, mes: '2026-10-01', dias: [] }
    const corte = {
      ...montos([3, '1360.50'], [1, '70.00']),
      por_concepto: [{ id: 3, nombre: 'Constancia', ...montos([2, '160.00'], [1, '70.00']) }],
      por_tipo: [{ id: 'externo', nombre: 'Externos', ...montos([1, '500.00'], [0, '0.00']) }],
      por_mes: [nov, oct],
    }
    const pedidas: string[] = []
    let meses = corte.por_mes
    abrir('/corte', FICHA, (_, ruta) => {
      pedidas.push(ruta)
      return [{ ...corte, por_mes: meses }]
    })
    expect(await screen.findByText('$1,360.50')).toBeInTheDocument()
    expect(screen.getByText('Conciliado: 3 pagos')).toBeInTheDocument()
    expect(screen.getByText('Solo validado: 1 pago')).toBeInTheDocument()
    expect(screen.getByRole('row', { name: /^Constancia/ })).toHaveTextContent(
      'Constancia$160.002 pagos$70.001 pago',
    )
    expect(screen.getByRole('row', { name: /^Externos/ })).toHaveTextContent('Externos$500.00')
    expect(screen.getByText('30 nov 2026').closest('tr')).toHaveTextContent('$1,280.50')
    const mes = () => screen.getByText('Noviembre de 2026').closest('details')
    expect(mes()).not.toHaveAttribute('open') // con varios meses, cada quien abre el suyo

    meses = [nov]
    fireEvent.click(screen.getByRole('button', { name: 'Todo' }))
    await waitFor(() => expect(mes()).toHaveAttribute('open'))
    expect(pedidas[0]).toMatch(/^\/pagos\/corte\/\?desde=\d{4}-\d\d-01&hasta=/)
    expect(pedidas.at(-1)).toBe('/pagos/corte/')

    escribir('Desde', '2026-12-02')
    escribir('Hasta', '2026-12-01')
    expect(screen.getByText('La fecha final es anterior a la inicial.')).toBeInTheDocument()
    expect(screen.queryByText('$1,360.50')).toBeNull()
  })
})

describe('Conciliación', () => {
  const ANA = {
    id: 1,
    alumno: 'Ana Peña',
    matricula: '25059812',
    concepto: 'Constancia',
    monto: '80.00',
    validado: null,
    clave: '',
  }
  const LUIS = { ...ANA, id: 2, alumno: 'Luis Mora', matricula: '25059813' }
  const EVA = { ...ANA, id: 3, alumno: 'Eva Ríos', validado: '2026-12-22', clave: 'TICKET-9' }
  const DEPOSITO = {
    id: 7,
    fecha: '2026-12-22',
    monto: '80.00',
    descripcion: 'SPEI MBAN01',
    propuesta: 1,
    porque: 'folio',
    alumno: null,
    apartado: '',
    nota: '',
  }
  const SIN_DUENO = { ...DEPOSITO, id: 8, monto: '75.00', propuesta: null, porque: '' }
  const ESTADO = {
    ultimo: '2026-12-24',
    banco: { pagos: 3, total: '235.00' },
    conciliado: { pagos: 1, total: '80.00' },
    falta: { pagos: 2, total: '155.00' },
    apartado: { pagos: 0, total: '0.00' },
    validado: { pagos: 1, total: '80.00' },
    por_conciliar: [DEPOSITO, SIN_DUENO],
    sin_identificar: [] as object[],
    por_devolver: [] as object[],
    fichas: [ANA, LUIS, EVA],
    sin_conciliar: [EVA],
  }
  const fila = (monto: string) =>
    within(screen.getAllByText(monto, { selector: '[data-label="Monto"]' })[0].closest('tr')!)

  it('sube los movimientos, propone de quién es cada depósito y la persona concilia', async () => {
    perfil = CAJA
    let estado = { ...ESTADO, ultimo: null as string | null }
    const pedidas: string[] = []
    const enviadas = abrir('/conciliacion', FICHA, (metodo, ruta) => {
      if (metodo === 'GET') pedidas.push(ruta)
      if (ruta.startsWith('/pagos/depositos/')) return [{}]
      if (metodo === 'GET') return [estado]
      estado = ESTADO
      const dias = { desde: '2026-12-20', hasta: '2026-12-24' }
      return [{ nuevos: 3, salidas: 2, repetidos: 1, ...dias, sin_fecha: [9] }]
    })
    await screen.findByText('Todavía no se registra ningún movimiento del banco.')
    fireEvent.change(screen.getByLabelText('Movimientos del banco'), {
      target: { files: [new File(['x'], 'dic.csv')] },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Subir movimientos' }))
    expect(
      await screen.findByText('Depósitos agregados: 3. Pagos que salieron: 2. Ya estaban: 1.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('no se guardaron: 9.')
    expect(await screen.findByText('$155.00')).toBeInTheDocument()
    expect(pedidas.at(-1)).toBe('/pagos/conciliacion/?desde=2026-12-20&hasta=2026-12-24')

    const [conDueno, sinDueno] = [fila('$80.00'), fila('$75.00')]
    expect(conDueno.getByText('Ana Peña, 25059812: Constancia, $80.00')).toBeInTheDocument()
    expect(
      conDueno.getByText(/trae el folio o la clave que dio. Falta validarlo/),
    ).toBeInTheDocument()
    expect(sinDueno.getByText('No se sabe de quién es.')).toBeInTheDocument()
    expect(sinDueno.queryByRole('button', { name: 'Sí, es suyo' })).toBeNull()
    fireEvent.click(conDueno.getByRole('button', { name: 'Sí, es suyo' }))
    await screen.findByText('Quedó conciliado.')
    expect(enviadas).toEqual([
      { ruta: '/pagos/conciliacion/', cuerpo: 'dic.csv' },
      { ruta: '/pagos/depositos/7/conciliar/', cuerpo: { ficha: 1, motivo: '' } },
    ])
  })

  it('lo solo validado sale aparte, y se ofrece para un depósito del mismo monto', async () => {
    perfil = CAJA
    abrir('/conciliacion', FICHA, () => [ESTADO])
    expect(await screen.findByRole('heading', { name: 'Solo validados' })).toBeInTheDocument()
    expect(screen.getByText('Sin conciliar: 1')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Eva Ríos' })).toHaveAttribute('href', '/pagos/3')
    fireEvent.click(fila('$80.00').getByRole('button', { name: 'Es de otro' }))
    expect(screen.getByRole('option', { name: /Eva Ríos.*validado el 22 dic/ })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }))
    fireEvent.click(screen.getByRole('button', { name: 'Buscar de quién es' }))
    expect(screen.queryByRole('option', { name: /Eva Ríos/ })).toBeNull()
  })

  it('si no cuadra pide por qué se acepta; si no es de un alumno, qué fue', async () => {
    perfil = CAJA
    const enviadas = abrir('/conciliacion', FICHA, (metodo) =>
      metodo === 'GET' ? [ESTADO] : [{ motivo: 'No cuadra: la ficha es de $80.00.' }, 400],
    )
    const conciliar = () => fireEvent.click(screen.getByRole('button', { name: 'Conciliar' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Buscar de quién es' }))
    escribir('Ficha de pago', '2')
    expect(screen.queryByLabelText(/Por qué se acepta/)).toBeNull()
    conciliar()
    expect(await screen.findByText('No cuadra: la ficha es de $80.00.')).toBeInTheDocument()
    escribir(/Por qué se acepta/, 'Trae los 5 en la mano')
    conciliar()
    await waitFor(() => expect(enviadas).toHaveLength(2))
    expect(enviadas[1].cuerpo).toEqual({ ficha: 2, motivo: 'Trae los 5 en la mano' })

    await waitFor(() => expect(screen.getByRole('button', { name: 'Conciliar' })).toBeEnabled())
    escribir('Ficha de pago', 'ajeno')
    escribir('¿Qué fue?', 'Apoyo de rectoría')
    conciliar()
    await waitFor(() => expect(enviadas).toHaveLength(3))
    expect(enviadas[2].cuerpo).toEqual({ concepto: 'Apoyo de rectoría' })
  })

  it('aparta lo que no se sabe de quién es, y para devolver pide a quién y por qué', async () => {
    perfil = CAJA
    const enviadas = abrir('/conciliacion', FICHA, () => [ESTADO])
    fireEvent.click(await screen.findByRole('button', { name: 'Buscar de quién es' }))
    escribir('Ficha de pago', 'sin_identificar')
    expect(screen.queryByRole('button', { name: 'Conciliar' })).toBeNull()
    escribir('Ficha de pago', 'por_devolver')
    const nota = screen.getByLabelText('¿A quién y por qué?')
    expect(nota).toBeRequired()
    fireEvent.change(nota, { target: { value: 'A Ana, pagó dos veces' } })
    fireEvent.click(screen.getByRole('button', { name: 'Apartar' }))
    await screen.findByText('Quedó por devolver.')
    expect(enviadas).toEqual([
      {
        ruta: '/pagos/depositos/8/apartar/',
        cuerpo: { como: 'por_devolver', nota: 'A Ana, pagó dos veces' },
      },
    ])
  })

  it('lo apartado sale aparte: se propone a su dueño, o se liga con la salida del banco', async () => {
    perfil = CAJA
    const apartado = { ...SIN_DUENO, id: 20, monto: '61.00', apartado: 'sin_identificar' }
    const devolver = { ...apartado, monto: '63.00', apartado: 'por_devolver', nota: 'A Luis' }
    const enviadas = abrir('/conciliacion', FICHA, () => [
      {
        ...ESTADO,
        apartado: { pagos: 4, total: '249.00' },
        sin_identificar: [
          {
            ...apartado,
            nota: 'Nadie sabe',
            alumno: { matricula: '25059814', nombre: 'Eva Ríos' },
          },
          { ...apartado, id: 21, monto: '62.00', propuesta: 2, porque: 'matricula' },
        ],
        por_devolver: [
          { ...devolver, id: 22, salidas: [] },
          {
            ...devolver,
            id: 23,
            monto: '64.00',
            salidas: [{ id: 5, fecha: '2026-12-24', descripcion: 'SPEI LUIS' }],
          },
        ],
      },
    ])
    expect(await screen.findByText('Apartado: 4')).toBeInTheDocument()
    expect(fila('$61.00').getByText('Nadie sabe')).toBeInTheDocument()
    expect(fila('$61.00').getByText(/matrícula de Eva Ríos, 25059814/)).toBeInTheDocument()
    expect(fila('$62.00').getByRole('button', { name: 'Sí, es suyo' })).toBeInTheDocument()
    expect(fila('$63.00').getByText(/Todavía no hay una salida/)).toBeInTheDocument()
    fireEvent.click(fila('$63.00').getByRole('button', { name: 'Ya no se devuelve' }))
    await screen.findByText('Ya no se devuelve: quedó sin identificar.')
    expect(fila('$64.00').getByText('Salió el 24 dic 2026: SPEI LUIS')).toBeInTheDocument()
    fireEvent.click(fila('$64.00').getByRole('button', { name: 'Sí, con esa se devolvió' }))
    await screen.findByText('Quedó como devuelto.')
    expect(enviadas).toEqual([
      {
        ruta: '/pagos/depositos/22/apartar/',
        cuerpo: { como: 'sin_identificar', nota: 'A Luis' },
      },
      { ruta: '/pagos/depositos/23/devolver/', cuerpo: { salida: 5 } },
    ])
  })

  it('lo ya conciliado se ve al abrirlo, y se puede deshacer', async () => {
    perfil = CAJA
    const hecho = { ...DEPOSITO, ficha: 1, alumno: 'Ana Peña', concepto: '', conciliado_por: null }
    const pedidas: string[] = []
    abrir('/conciliacion', FICHA, (metodo, ruta) => {
      pedidas.push(`${metodo} ${ruta}`)
      return [ruta.startsWith('/pagos/depositos/?') ? { count: 1, results: [hecho] } : ESTADO]
    })
    const abrirlo = (await screen.findByText('Ver lo ya conciliado')).closest('details')!
    expect(pedidas.some((p) => p.includes('/depositos/'))).toBe(false)
    abrirlo.open = true
    fireEvent(abrirlo, new Event('toggle'))
    expect(await screen.findByText('Se concilió por su folio')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Deshacer la conciliación de Ana Peña' }))
    await screen.findByText(/La ficha sigue validada/)
    expect(pedidas).toContain('POST /pagos/depositos/7/deshacer/')
  })

  it('lo que salió solo se concilia con un pago registrado; si no lo hay, falta su factura', async () => {
    perfil = {
      modulos: ['pagos', 'compras'],
      permisos: { ...CONTA.permisos, maneja_compras: true },
    }
    const PAGO = {
      id: 4,
      orden: 7,
      proveedor: 'Aceros del Norte',
      facturas: 'F-88',
      fecha: '2026-12-20',
      monto: '730.80',
      clave: 'R-1',
    }
    const salida = (id: number, monto: string, propuesta: number | null, porque: string) => {
      return { id, monto, propuesta, porque, fecha: '2026-12-22', descripcion: `SPEI ${id}` }
    }
    const salidas = {
      ultimo: '2026-12-22',
      banco: { pagos: 4, total: '1880.80' },
      conciliado: { pagos: 1, total: '50.00' },
      falta: { pagos: 3, total: '1830.80' },
      por_conciliar: [
        salida(1, '730.80', 4, 'proveedor'),
        salida(2, '600.00', null, 'varias'),
        salida(3, '500.00', null, ''),
      ],
      pagos: [
        PAGO,
        { ...PAGO, id: 5, facturas: 'F-90', monto: '600.00' },
        { ...PAGO, id: 6, facturas: 'F-91', monto: '600.00' },
      ],
      sin_banco: [{ ...PAGO, id: 9, orden: 8, proveedor: 'Papelería', monto: '90.00' }],
    }
    const hecha = { ...salida(9, '50.00', null, ''), pago: PAGO, conciliado_por: 'conta' }
    const enviadas = abrir('/conciliacion', FICHA, (metodo, ruta) =>
      ruta.startsWith('/compras/salidas/?')
        ? [{ count: 1, results: [hecha] }]
        : ruta.startsWith('/compras/') && metodo === 'GET'
          ? [salidas]
          : [ESTADO],
    )
    fireEvent.click(await screen.findByRole('button', { name: 'Lo que salió' }))
    await screen.findByText('$1,830.80')
    expect(screen.queryByText('$155.00')).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Papelería' })).toHaveAttribute('href', '/compras/8')

    const [propuesta, varias, sinFactura] = ['$730.80', '$600.00', '$500.00'].map(fila)
    expect(sinFactura.getByText('Falta su factura.')).toBeInTheDocument()
    expect(sinFactura.queryByRole('button')).not.toBeInTheDocument()
    expect(sinFactura.getByRole('link')).toHaveAttribute('href', '/compras')
    fireEvent.click(varias.getByRole('button', { name: 'Elegir cuál es' }))
    // Solo se ofrecen los de ese monto.
    expect(varias.getAllByRole('option').map((o) => o.textContent)).toEqual([
      'Elige el pago',
      'Aceros del Norte, factura F-90: $600.00, pagado el 20 dic 2026',
      'Aceros del Norte, factura F-91: $600.00, pagado el 20 dic 2026',
    ])
    escribir('Pago registrado', '6')
    fireEvent.click(varias.getByRole('button', { name: 'Conciliar' }))
    await screen.findByText('Quedó conciliado.')
    fireEvent.click(propuesta.getByRole('button', { name: 'Sí, es ese' }))
    await waitFor(() => expect(enviadas).toHaveLength(2))
    expect(enviadas).toEqual([
      { ruta: '/compras/salidas/2/conciliar/', cuerpo: { pago: 6 } },
      { ruta: '/compras/salidas/1/conciliar/', cuerpo: { pago: 4 } },
    ])

    const hechas = screen.getByText('Ver lo ya conciliado').closest('details')!
    hechas.open = true
    fireEvent(hechas, new Event('toggle'))
    fireEvent.click(
      await screen.findByRole('button', {
        name: 'Deshacer la conciliación de Aceros del Norte, factura F-88',
      }),
    )
    await screen.findByText(/El pago sigue registrado en su orden/)
  })

  it('sin el módulo de compras no se ofrece lo que salió', async () => {
    perfil = CONTA
    abrir('/conciliacion', FICHA, () => [ESTADO])
    await screen.findByText('$155.00')
    expect(screen.queryByRole('button', { name: 'Lo que salió' })).not.toBeInTheDocument()
  })

  it('permite conciliar manual desde Solo validados, registrar y eliminar depósito manual', async () => {
    perfil = CAJA
    const delSpy = vi.spyOn(api, 'delete').mockResolvedValue(undefined)
    const sinArchivo = {
      ...ESTADO,
      ultimo: null,
      por_conciliar: [],
    }
    const conManual = {
      ...ESTADO,
      ultimo: '2026-12-28',
      por_conciliar: [
        { ...SIN_DUENO, id: 44, monto: '125.00', descripcion: 'SPEI manual 1', manual: true },
      ],
    }
    let paso = 0
    const enviadas = abrir('/conciliacion', FICHA, (metodo) =>
      metodo === 'GET' ? [paso === 0 ? sinArchivo : conManual] : [{ id: 44 }],
    )

    // Sin archivo previo: conciliar manual directo desde «Solo validados»
    fireEvent.click(await screen.findByRole('button', { name: 'Conciliar manual' }))
    escribir('Fecha en el banco', '2026-12-23')
    escribir('Referencia del banco (opcional)', 'Visto en banca')
    fireEvent.click(screen.getByRole('button', { name: 'Confirmar' }))
    await screen.findByText('Pago conciliado manualmente.')

    // Registrar depósito manual
    paso = 1
    fireEvent.click(screen.getByRole('button', { name: 'Registrar depósito manual' }))
    escribir('Fecha en el banco', '2026-12-23')
    escribir('Monto', '125.00')
    escribir('Descripción o referencia del banco', 'SPEI manual 1')
    fireEvent.click(screen.getByRole('button', { name: 'Guardar depósito' }))
    await screen.findByText('Depósito manual registrado.')
    await screen.findByText('SPEI manual 1')

    // Eliminar depósito manual libre
    const filaManual = fila('$125.00')
    expect(filaManual.getByText('Manual')).toBeInTheDocument()
    fireEvent.click(filaManual.getByRole('button', { name: 'Eliminar' }))
    await waitFor(() => expect(delSpy).toHaveBeenCalledWith('/pagos/depositos/44/'))
    expect(enviadas).toEqual([
      {
        ruta: '/pagos/depositos/conciliar-manual/',
        cuerpo: { ficha: 3, fecha: '2026-12-23', descripcion: 'Visto en banca' },
      },
      {
        ruta: '/pagos/depositos/',
        cuerpo: { fecha: '2026-12-23', monto: '125.00', descripcion: 'SPEI manual 1' },
      },
    ])
  })

  it('en Lo que salió permite registrar salida manual y conciliar manual desde Pagos que no han salido', async () => {
    perfil = {
      modulos: ['pagos', 'compras'],
      permisos: { ...CONTA.permisos, maneja_compras: true },
    }
    const PAGO = {
      id: 9,
      orden: 8,
      proveedor: 'Papelería',
      facturas: 'F-99',
      fecha: '2026-12-20',
      monto: '90.00',
      clave: 'R-99',
    }
    const salidas = {
      ultimo: null,
      banco: { pagos: 0, total: '0.00' },
      conciliado: { pagos: 0, total: '0.00' },
      falta: { pagos: 0, total: '0.00' },
      por_conciliar: [],
      pagos: [PAGO],
      sin_banco: [PAGO],
    }
    const enviadas = abrir('/conciliacion', FICHA, (metodo, ruta) =>
      ruta.startsWith('/compras/') && metodo === 'GET'
        ? [salidas]
        : ruta.startsWith('/compras/')
          ? [{ id: 55 }]
          : [ESTADO],
    )
    fireEvent.click(await screen.findByRole('button', { name: 'Lo que salió' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Registrar salida manual' }))
    escribir('Fecha en el banco', '2026-12-22')
    escribir('Monto', '90.00')
    escribir('Descripción o referencia del banco', 'Cheque 99')
    fireEvent.click(screen.getByRole('button', { name: 'Guardar salida' }))
    await screen.findByText('Salida manual registrada.')

    fireEvent.click(screen.getByRole('button', { name: 'Conciliar manual' }))
    escribir('Fecha en el banco', '2026-12-22')
    escribir('Referencia del banco (opcional)', 'SPEI R-99')
    fireEvent.click(screen.getByRole('button', { name: 'Confirmar' }))
    await screen.findByText('Pago conciliado manualmente.')

    expect(enviadas).toEqual([
      {
        ruta: '/compras/salidas/',
        cuerpo: { fecha: '2026-12-22', monto: '90.00', descripcion: 'Cheque 99' },
      },
      {
        ruta: '/compras/salidas/conciliar-manual/',
        cuerpo: { pago: 9, fecha: '2026-12-22', descripcion: 'SPEI R-99' },
      },
    ])
  })

  it('la ficha distingue lo validado de lo conciliado, con el renglón del banco', async () => {
    perfil = CAJA
    abrir('/pagos/1', PAGADA)
    const panel = within(await screen.findByRole('dialog'))
    expect(await panel.findByText('Conciliada')).toBeInTheDocument()
    expect(panel.getByText('Depósito del 23 dic 2026: SPEI R-2 ANA')).toBeInTheDocument()
    expect(panel.getByText(/Concilió jefe. Archivo dic.csv/)).toBeInTheDocument()
    cleanup()
    vi.restoreAllMocks()
    abrir('/pagos/1', { ...PAGADA, pagos: [{ ...PAGADA.pagos[0], deposito: null }] })
    const otro = within(await screen.findByRole('dialog'))
    expect(await otro.findByText('Validada')).toBeInTheDocument()
    expect(otro.getByText(/Falta: su depósito no está/)).toBeInTheDocument()
  })
})

describe('Conceptos y precios', () => {
  it('propone lo que falta para los adeudos: solo se escribe el precio', async () => {
    const enviadas = abrir('/conceptos')
    fireEvent.click(await screen.findByRole('button', { name: 'Examen especial' }))
    expect(screen.getByRole('button', { name: 'Examen extraordinario' })).toBeInTheDocument()
    // la cuota ya está: no se propone otra vez
    expect(screen.queryByRole('button', { name: 'Cuota interna' })).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Nuevo concepto' })).toBeInTheDocument()
    escribir('Precio', '900')
    // la cuota interna no acepta parcialidades; lo demás, si se marca
    fireEvent.click(screen.getByLabelText(/^Todos la pagan cada ciclo/))
    expect(screen.queryByLabelText('Se puede pagar en parcialidades')).not.toBeInTheDocument()
    fireEvent.click(screen.getByLabelText(/^Todos la pagan cada ciclo/))
    fireEvent.click(screen.getByLabelText('Se puede pagar en parcialidades'))
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
    await screen.findByText('Se guardó «Examen especial».')
    expect(enviadas).toHaveLength(1)
    expect(enviadas[0]).toMatchObject({
      ruta: '/pagos/conceptos/',
      cuerpo: { nombre: 'Examen especial', precio: '900', clave: '1' },
    })
    expect(enviadas[0].cuerpo).toMatchObject({
      en_cuenta: true,
      cada_ciclo: false,
      en_parcialidades: true,
    })
  })

  it('la quinta y el examen especial son lo mismo: con uno ya no se propone el otro', async () => {
    abrir('/conceptos', FICHA, () => [[{ ...CONCEPTO, nombre: 'Quinta oportunidad' }]])
    expect(await screen.findByRole('button', { name: 'Examen extraordinario' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Examen especial' })).not.toBeInTheDocument()
  })

  it('una constancia ya sale marcada como algo que se entrega; se puede quitar', async () => {
    const enviadas = abrir('/conceptos')
    fireEvent.click(await screen.findByRole('button', { name: 'Nuevo concepto' }))
    const entrega = () => screen.getByLabelText(/^Se entrega algo al pagarlo/)
    escribir('Nombre', 'Credencial')
    expect(entrega()).not.toBeChecked()
    escribir('Nombre', 'Constancia de estudios')
    expect(entrega()).toBeChecked()
    escribir('Precio', '80')
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
    await waitFor(() => expect(enviadas).toHaveLength(1))
    expect(enviadas[0].cuerpo).toMatchObject({ se_entrega: true })
  })

  it('cambia el precio sin mover la clave, y apaga lo que ya no se cobra', async () => {
    const enviadas = abrir('/conceptos')
    fireEvent.click(await screen.findByRole('button', { name: 'Editar Constancia' }))
    expect(screen.getByLabelText('Clave (del 1 al 99)')).toBeDisabled()
    escribir('Precio', '95')
    fireEvent.click(screen.getByLabelText('Exalumnos'))
    fireEvent.click(screen.getByLabelText(/Se ve en la página de alumnos y externos/))
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
    await screen.findByText('Se guardó «Constancia».')
    fireEvent.click(screen.getByRole('switch', { name: 'Cobrar Constancia' }))
    await waitFor(() => expect(enviadas).toHaveLength(2))
    expect(enviadas[0]).toMatchObject({
      ruta: '/pagos/conceptos/3/',
      cuerpo: { precio: '95', para: ['alumno', 'exalumno'], en_linea: true },
    })
    expect(enviadas[1]).toEqual({ ruta: '/pagos/conceptos/3/', cuerpo: { activo: false } })
  })
})

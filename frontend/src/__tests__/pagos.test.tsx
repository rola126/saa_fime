import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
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
const CONCEPTO = {
  id: 3,
  clave: 5,
  nombre: 'Constancia',
  precio: '80.00',
  es_inscripcion: false,
  activo: true,
}
const FICHA: FichaDePago = {
  id: 1,
  referencia: '260525059812013',
  alumno: { matricula: '25059812', nombre: 'Ana Peña' },
  concepto: 'Constancia',
  monto: '80.00',
  creada: '2026-12-20T16:00:00Z',
  vence: '2026-12-23T16:00:00Z',
  avisada: null,
  folio_ticket: '',
  rechazo: '',
  documento: null,
  situacion: 'por_pagar',
  creada_por: 'sec1',
  pagos: [],
  fotos: [],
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
        descripcion: 'SPEI R-2 ANA',
        archivo: 'dic.csv',
        subido: '2026-12-22T17:00:00Z',
        subido_por: 'caja',
      },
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
      enviadas.push({ ruta: url, cuerpo: (cuerpoEnviado.get('archivo') as File).name })
    else if (cuerpoEnviado) enviadas.push({ ruta: url, cuerpo: JSON.parse(String(cuerpoEnviado)) })
    const [cuerpo, estado = 200] =
      responder(metodo, url) ??
      (url.startsWith('/pagos/conceptos/')
        ? [[CONCEPTO, { ...CONCEPTO, id: 4, nombre: 'Viejo', activo: false }]]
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
    expect(screen.queryByRole('option', { name: /Viejo/ })).not.toBeInTheDocument()
    const panel = within(screen.getByRole('dialog'))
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
      { ruta: '/pagos/fichas/', cuerpo: { matricula: '25059812', concepto: 3 } },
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
        cuerpo: { matricula: '25059812', concepto: 3, documento: 'ABCDEFGHJKMN' },
      },
    ])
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
    fireEvent.click(screen.getByRole('button', { name: 'Confirmar pago' }))
    await screen.findByText('Quedó pagada la ficha de Ana Peña.')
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
      await screen.findByText('Anotado: ya está en «Por rastrear».')
      cleanup()
      abrir('/pagos/1', { ...FICHA, situacion: 'por_rastrear', avisada: '2026-12-21T16:00:00Z' })
      const panel = within(await screen.findByRole('dialog', { name: 'Ana Peña' }))
      const pasos = panel.getAllByRole('listitem').filter((li) => li.closest('.circuito'))
      expect(pasos.map((li) => li.className)).toEqual(['cerrado', 'cerrado', 'abierto', 'apagado'])
      expect(pasos[2]).toHaveTextContent('Falta encontrar el depósito')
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
      expect(imagen.closest('a')).toHaveAttribute('href', 'blob:ticket')
      expect(screen.queryAllByRole('button', { name: 'Quitar la foto 1' })).toHaveLength(quitar)
    },
  )

  it('desde la ficha se ve todo lo que ha pagado el alumno, y aparte lo marcado a mano', async () => {
    perfil = CAJA
    const historial = {
      alumno: FICHA.alumno,
      total: '1280.00',
      pagos: [
        {
          ficha: 1,
          referencia: 'R1',
          concepto: 'Inscripción',
          fecha: '2026-12-22',
          monto: '1200.00',
          clave: 'MBAN01',
        },
        {
          ficha: 2,
          referencia: 'R2',
          concepto: 'Constancia',
          fecha: '2026-12-01',
          monto: '80.00',
          clave: '77',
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
    expect(fila).toHaveTextContent('22 dic 2026Inscripción$1,200.00MBAN01R1')
    expect(within(fila).getByRole('link')).toHaveAttribute('href', '/pagos/1')
    expect(screen.getByRole('row', { name: /Kárdex/ })).toHaveTextContent('CAJA-7')
    cleanup()
    abrir('/pagos/alumno/25059812', FICHA, () => [{ ...historial, pagos: [], a_mano: [] }])
    expect(await screen.findByText(/Todavía no tiene pagos/)).toBeInTheDocument()
    expect(screen.queryByRole('table')).toBeNull()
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
    expect(await screen.findByText(/Se libera solo al confirmar/)).toBeInTheDocument()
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
    await screen.findByText('Falta encontrar el depósito')
    expect(screen.queryByRole('button', { name: 'Rechazar el aviso' })).toBeNull()
  })

  it('trae puesto el folio que escribió el alumno, para compararlo', async () => {
    perfil = CAJA
    abrir('/pagos/1', { ...FICHA, situacion: 'por_rastrear', folio_ticket: 'T45' })
    const folio = await screen.findByLabelText('Folio del ticket o clave de rastreo')
    expect(folio).toHaveValue('T45')
    expect(screen.getByText(/Lo dio el alumno/)).toBeInTheDocument()
  })

  it('desde Inicio se llega directo a lo que falta rastrear', async () => {
    perfil = CAJA
    abrir('/pagos?estado=por_rastrear')
    const filtro = await screen.findByRole('button', { name: 'Por rastrear' })
    expect(filtro).toHaveAttribute('aria-pressed', 'true')
  })

  it('muestra junto al folio que ese depósito ya se usó', async () => {
    perfil = CAJA
    abrir('/pagos/1', FICHA, (metodo) =>
      metodo === 'POST' ? [{ clave: ['Ese depósito ya se usó.'] }, 400] : undefined,
    )
    await screen.findByLabelText('Monto depositado')
    fireEvent.submit(screen.getByRole('form', { name: 'Confirmar el pago' }))
    expect(await screen.findByText('Ese depósito ya se usó.')).toBeInTheDocument()
  })

  it('una pagada cuenta lo que pasó, ya no se imprime y se anula con su motivo', async () => {
    perfil = CAJA
    const enviadas = abrir('/pagos/1', PAGADA)
    const panel = within(await screen.findByRole('dialog', { name: 'Ana Peña' }))
    const pasos = panel.getAllByRole('listitem').filter((li) => li.closest('.circuito'))
    const clases = ['cerrado', 'fundido', 'cerrado', 'cerrado', 'cerrado']
    expect(pasos.map((li) => li.className)).toEqual(clases)
    expect(pasos[1]).toHaveTextContent('Era de otra persona')
    expect(pasos[2]).toHaveTextContent('Avisó que ya transfirió') // por orden de hora
    expect(pasos[3]).toHaveTextContent('$80.00 del 22 dic 2026')
    expect(panel.queryByRole('button', { name: 'Imprimir la ficha' })).not.toBeInTheDocument()
    expect(panel.queryByRole('button', { name: 'Confirmar pago' })).not.toBeInTheDocument()

    fireEvent.click(panel.getByRole('button', { name: 'Anular esta confirmación' }))
    escribir('¿Por qué se anula?', 'Me equivoqué')
    fireEvent.click(panel.getByRole('button', { name: 'Anular' }))
    await screen.findByText(/Se anuló la confirmación/)
    expect(enviadas).toEqual([
      { ruta: '/pagos/fichas/1/anular/', cuerpo: { pago: 9, motivo: 'Me equivoqué' } },
    ])
  })

  it('quien no confirma ve e imprime la ficha, pero no la mueve', async () => {
    perfil = { modulos: ['pagos'], permisos: NADA }
    abrir('/pagos/1', FICHA, (_, ruta) =>
      ruta.endsWith('/pdf/') ? [{ detail: 'Faltan los datos de la cuenta.' }, 409] : undefined,
    )
    vi.spyOn(window, 'open').mockReturnValue(null)
    fireEvent.click(await screen.findByRole('button', { name: 'Imprimir la ficha' }))
    expect(await screen.findByText('Faltan los datos de la cuenta.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Confirmar pago' })).not.toBeInTheDocument()
  })

  it('la conciliación y el corte son de caja y los precios, del administrador', () => {
    const enlaces = (cambios: Partial<Perfil>) =>
      areasDe({ ...CAJA, es_admin: false, ...cambios } as Perfil)
        .find((a) => a.clave === 'pagos')
        ?.enlaces.map((e) => e.texto)
    expect(enlaces({ permisos: NADA })).toEqual(['Fichas de pago'])
    expect(enlaces({})).toEqual(['Fichas de pago', 'Conciliación', 'Corte de caja'])
    expect(enlaces({ es_admin: true })).toEqual([
      'Fichas de pago',
      'Conciliación',
      'Corte de caja',
      'Conceptos y precios',
    ])
  })

  it('el corte: lo cobrado por concepto, por mes y por día', async () => {
    perfil = CAJA
    const dia = (fecha: string, pagos: number, total: string) => ({ fecha, pagos, total })
    const nov = {
      mes: '2026-11-01',
      pagos: 3,
      total: '1360.50',
      dias: [dia('2026-11-30', 2, '1280.50'), dia('2026-11-01', 1, '80.00')],
    }
    const oct = { ...nov, mes: '2026-10-01', dias: [dia('2026-10-31', 1, '80.00')] }
    const corte = {
      pagos: 4,
      total: '1440.50',
      por_concepto: [{ id: 3, nombre: 'Constancia', pagos: 3, total: '240.00' }],
      por_mes: [nov, oct],
    }
    const pedidas: string[] = []
    let meses = corte.por_mes
    abrir('/corte', FICHA, (_, ruta) => {
      pedidas.push(ruta)
      return [{ ...corte, por_mes: meses }]
    })
    expect(await screen.findByText('$1,440.50')).toBeInTheDocument()
    expect(screen.getByText('Cobrado en 4 pagos')).toBeInTheDocument()
    expect(screen.getByRole('row', { name: 'Constancia 3 $240.00' })).toBeInTheDocument()
    expect(screen.getByText('30 nov 2026').closest('tr')).toHaveTextContent('2$1,280.50')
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
    expect(screen.queryByText('$1,440.50')).toBeNull()
  })
})

describe('Conciliación', () => {
  const ANA = {
    id: 1,
    alumno: 'Ana Peña',
    matricula: '25059812',
    concepto: 'Constancia',
    monto: '80.00',
  }
  const LUIS = { ...ANA, id: 2, alumno: 'Luis Mora', matricula: '25059813' }
  const DEPOSITO = {
    id: 7,
    fecha: '2026-12-22',
    monto: '80.00',
    descripcion: 'SPEI MBAN01',
    propuesta: 1,
    porque: 'folio',
  }
  const SIN_DUENO = { ...DEPOSITO, id: 8, monto: '75.00', propuesta: null, porque: '' }
  const ESTADO = {
    ultimo: '2026-12-24',
    banco: { pagos: 3, total: '235.00' },
    conciliado: { pagos: 1, total: '80.00' },
    sin_dueno: { pagos: 2, total: '155.00' },
    libres: [DEPOSITO, SIN_DUENO],
    por_pagar: [ANA, LUIS],
    sin_deposito: [
      { ...ANA, id: 3, alumno: 'Eva Ríos', fecha: '2026-12-22', clave: 'TICKET-9' },
      { ...ANA, id: 4, alumno: 'Raúl Paz', fecha: '2026-12-21', clave: 'TICKET-8' },
    ],
  }

  it('sube los movimientos, propone de quién es cada depósito y la persona confirma', async () => {
    perfil = CAJA
    let estado = { ...ESTADO, ultimo: null as string | null }
    const pedidas: string[] = []
    const enviadas = abrir('/conciliacion', FICHA, (metodo, ruta) => {
      if (metodo === 'GET') pedidas.push(ruta)
      if (ruta.startsWith('/pagos/depositos/')) return [{}]
      if (metodo === 'GET') return [estado]
      estado = ESTADO
      const dias = { desde: '2026-12-20', hasta: '2026-12-24' }
      return [{ nuevos: 3, repetidos: 1, ...dias, sin_fecha: [9] }]
    })
    await screen.findByText('Todavía no se sube ningún movimiento del banco.')
    fireEvent.change(screen.getByLabelText('Movimientos del banco'), {
      target: { files: [new File(['x'], 'dic.csv')] },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Subir movimientos' }))
    expect(await screen.findByText('Depósitos agregados: 3. Ya estaban: 1.')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('no se guardaron: 9.')
    expect(await screen.findByText('$155.00')).toBeInTheDocument()
    expect(pedidas.at(-1)).toBe('/pagos/conciliacion/?desde=2026-12-20&hasta=2026-12-24')

    const [conDueno, sinDueno] = ['$80.00', '$75.00'].map((monto) =>
      within(screen.getAllByText(monto, { selector: '[data-label="Monto"]' })[0].closest('tr')!),
    )
    expect(conDueno.getByText('Ana Peña, 25059812: Constancia, $80.00')).toBeInTheDocument()
    expect(conDueno.getByText('El depósito trae el folio o la clave que dio.')).toBeInTheDocument()
    expect(sinDueno.getByText('No se sabe de quién es.')).toBeInTheDocument()
    expect(sinDueno.queryByRole('button', { name: 'Sí, es suyo' })).toBeNull()
    fireEvent.click(conDueno.getByRole('button', { name: 'Sí, es suyo' }))
    await screen.findByText(/^Depósito conciliado/)
    expect(enviadas).toEqual([
      { ruta: '/pagos/conciliacion/', cuerpo: 'dic.csv' },
      { ruta: '/pagos/depositos/7/', cuerpo: { ficha: 1, motivo: '' } },
    ])
  })

  it('si es de otro lo busca, y si no cuadra pide por qué se acepta', async () => {
    perfil = CAJA
    const enviadas = abrir('/conciliacion', FICHA, (metodo) =>
      metodo === 'GET' ? [ESTADO] : [{ motivo: 'No cuadra: la ficha es de $80.00.' }, 400],
    )
    fireEvent.click(await screen.findByRole('button', { name: 'Es de otro' }))
    // Lo confirmado a mano se ofrece solo si es del mismo día y monto.
    expect(screen.getByRole('option', { name: /Eva Ríos/ })).toBeInTheDocument()
    expect(screen.queryByRole('option', { name: /Raúl Paz/ })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }))

    fireEvent.click(screen.getByRole('button', { name: 'Buscar de quién es' }))
    escribir('Ficha de pago', '2')
    expect(screen.queryByLabelText(/Por qué se acepta/)).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Es de este alumno' }))
    expect(await screen.findByText('No cuadra: la ficha es de $80.00.')).toBeInTheDocument()
    escribir(/Por qué se acepta/, 'Trae los 5 en la mano')
    fireEvent.click(screen.getByRole('button', { name: 'Es de este alumno' }))
    await waitFor(() => expect(enviadas).toHaveLength(2))
    expect(enviadas[1].cuerpo).toEqual({ ficha: 2, motivo: 'Trae los 5 en la mano' })
  })

  it('la ficha pagada dice con qué renglón del banco se comprobó', async () => {
    perfil = CAJA
    abrir('/pagos/1', PAGADA)
    expect(await screen.findByText(/Comprobado en el banco: «SPEI R-2 ANA»/)).toHaveTextContent(
      'dic.csv que subió caja',
    )
  })
})

describe('Conceptos y precios', () => {
  it('cambia el precio sin mover la clave, y apaga lo que ya no se cobra', async () => {
    const enviadas = abrir('/conceptos')
    fireEvent.click(await screen.findByRole('button', { name: 'Editar Constancia' }))
    expect(screen.getByLabelText('Clave (del 1 al 99)')).toBeDisabled()
    escribir('Precio', '95')
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
    await screen.findByText('Se guardó «Constancia».')
    fireEvent.click(screen.getByRole('switch', { name: 'Cobrar Constancia' }))
    await waitFor(() => expect(enviadas).toHaveLength(2))
    expect(enviadas[0]).toMatchObject({ ruta: '/pagos/conceptos/3/', cuerpo: { precio: '95' } })
    expect(enviadas[1]).toEqual({ ruta: '/pagos/conceptos/3/', cuerpo: { activo: false } })
  })
})

import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Adeudo, Cuenta, CuentaDetalle, Perfil, ResumenAdeudos } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import Adeudos from '../pages/Adeudos'

let perfil: Partial<Perfil>
vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))
const permisos = (carga_adeudos: boolean) =>
  ({ es_admin: false, permisos: { carga_adeudos } }) as Partial<Perfil>

const CUOTA = {
  id: 1,
  nombre: 'Cuota interna',
  precio: '400.00',
  activo: true,
  en_cuenta: true,
  cada_ciclo: true,
}
const QUINTA = {
  ...CUOTA,
  id: 2,
  nombre: 'Quinta oportunidad',
  precio: '900.00',
  cada_ciclo: false,
}
const CONCEPTOS = [CUOTA, QUINTA, { ...CUOTA, id: 3, nombre: 'Credencial', en_cuenta: false }]
const RESUMEN: ResumenAdeudos = {
  por_cobrar: '1300.00',
  deben: 1,
  al_corriente: 0,
  sin_revisar: 2,
  ya_no_son_alumnos: 0,
  sin_su_cobro: { baja: [], reingreso: [] },
  cuota: { nombre: 'Cuota interna', dias_para_pagar: null },
  cobros: [
    {
      cobro: '2027-1,1',
      nombre: 'Cuota interna, enero – junio 2027',
      cargados: 2,
      pagados: 1,
      pagado: '400.00',
      falta: '400.00',
    },
  ],
  cargas: [],
  semestres: [
    { clave: '2027-1', texto: 'Enero – junio 2027' },
    { clave: '2026-2', texto: 'Agosto – diciembre 2026' },
  ],
  por_cargar: '2027-1',
}
const ANA: Cuenta = {
  matricula: '25059812',
  nombre: 'ANA PEÑA RUIZ',
  carrera: 'MECATRÓNICA',
  semestre: 3,
  debe: '1300.00',
  revisado: false,
  adeudos: ['Cuota interna, enero – junio 2027'],
}
const DEBIDO: Adeudo = {
  id: 7,
  concepto: 'Cuota interna',
  semestre: 'enero – junio 2027',
  detalle: '',
  monto: '400.00',
  saldo: '400.00',
  parcialidades: false,
  abonos: [],
  situacion: 'por_cobrar',
  ficha: null,
  pagado: null,
  limite: null,
  cargado: '2026-12-26T16:00:00Z',
  cargado_por: 'escolar',
  cancelado: null,
  cancelado_por: null,
  motivo: '',
}
const CUENTA: CuentaDetalle = {
  ...ANA,
  adeudos: [
    DEBIDO,
    {
      ...DEBIDO,
      id: 8,
      concepto: 'Quinta oportunidad',
      detalle: 'Física',
      monto: '900.00',
      saldo: '900.00',
    },
    {
      ...DEBIDO,
      id: 9,
      semestre: 'agosto – diciembre 2026',
      situacion: 'pagado',
      ficha: 4,
      pagado: '2026-08-20',
    },
  ],
  revisada: null,
}

let pedidas: { ruta: string; metodo: string; cuerpo?: unknown }[]
let conceptos: object[]
let resumen: ResumenAdeudos
let cuenta: CuentaDetalle

function abrir(ruta = '/adeudos', error?: { en: string; datos: object }) {
  pedidas = []
  vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
    const url = String(entrada).replace('/api/pagos', '')
    const metodo = init?.method ?? 'GET'
    const texto = typeof init?.body === 'string' ? init.body : null
    pedidas.push({ ruta: url, metodo, cuerpo: texto ? JSON.parse(texto) : init?.body })
    if (error && metodo === 'POST' && url.includes(error.en))
      return Promise.resolve(new Response(JSON.stringify(error.datos), { status: 400 }))
    const datos = url.includes('carreras')
      ? [
          { id: 1, nombre: 'IMTC' },
          { id: 2, nombre: 'ISC' },
        ]
      : url.includes('conceptos')
        ? conceptos
        : url.includes('resumen')
          ? resumen
          : url.includes('/fichas/')
            ? [
                { carrera: 'IMTC', faltan: 290, con_ficha: 290 },
                { carrera: 'ISC', faltan: 12, con_ficha: 0 },
              ]
            : url.includes('vista-previa')
              ? { alumnos: [{ matricula: '25059813', nombre: 'LUIS GIL' }], ya_estaban: 1 }
              : url.includes('a-varios')
                ? { nombre: 'Quinta oportunidad, enero – junio 2027, Física', nuevos: 1 }
                : url.includes('a-todos')
                  ? url.includes('revisar')
                    ? { revisados: 2 }
                    : { nombre: 'Cuota interna, enero – junio 2027', nuevos: 1150 }
                  : url.includes('ya-no-son')
                    ? { quitados: 3 }
                    : url.endsWith('/ficha/')
                      ? { id: 31, referencia: '270125059812015' }
                      : url.includes('/cuentas/?')
                        ? { count: 1, results: [ANA] }
                        : cuenta
    return Promise.resolve(new Response(JSON.stringify(datos)))
  })
  render(
    <Avisos>
      <MemoryRouter initialEntries={[ruta]}>
        <Routes>
          <Route path="adeudos/:matricula?" element={<Adeudos />} />
          <Route path="pagos/:id" element={<p>Ficha hecha</p>} />
        </Routes>
      </MemoryRouter>
    </Avisos>,
  )
}
const enviado = () => pedidas.find((p) => p.metodo !== 'GET')
const lista = () => pedidas.filter((p) => p.ruta.startsWith('/cuentas/?')).at(-1)!.ruta

beforeEach(() => {
  perfil = permisos(true)
  conceptos = CONCEPTOS
  resumen = RESUMEN
  cuenta = CUENTA
})
afterEach(() => vi.restoreAllMocks())

it('abre con los que deben; al buscar busca entre todos, y un cobro dice quién falta', async () => {
  abrir()
  expect(await screen.findByText('ANA PEÑA RUIZ')).toBeInTheDocument()
  expect(screen.getByText(/^Debe \$/)).toHaveTextContent('Debe $1,300.00')
  expect(screen.getByText('1 de 2')).toBeInTheDocument()
  expect(lista()).toContain('estado=deben')
  fireEvent.change(screen.getByLabelText('Buscar alumno'), { target: { value: 'luis' } })
  await waitFor(() => expect(lista()).toContain('estado=&cobro=&carrera=&q=luis'))
  fireEvent.click(screen.getByRole('button', { name: 'Cuota interna, enero – junio 2027' }))
  await waitFor(() => expect(lista()).toContain('estado=&cobro=2027-1%2C1&carrera=&q='))
})

it('imprime las fichas de una carrera; las que ya tienen, solo si se piden', async () => {
  vi.spyOn(window, 'open').mockReturnValue(null)
  const crear = vi.fn(() => '#hoja')
  Object.assign(URL, { createObjectURL: crear, revokeObjectURL: vi.fn() })
  const boton = 'Imprimir las fichas de una carrera'
  abrir()
  await screen.findByText('ANA PEÑA RUIZ')
  // sin plazo vencerían a los tres días
  expect(screen.queryByRole('button', { name: boton })).toBeNull()
  cleanup()
  resumen = { ...RESUMEN, cuota: { nombre: 'Cuota interna', dias_para_pagar: 15 } }
  abrir()
  fireEvent.click(await screen.findByRole('button', { name: boton }))
  const carrera = await screen.findByLabelText('Carrera')
  const hacer = screen.getByRole('button', { name: 'Hacer las fichas' })
  expect(hacer).toBeDisabled()
  fireEvent.change(carrera, { target: { value: 'ISC' } })
  expect(screen.getByText('Van a salir 12 fichas, ocho por hoja.')).toBeInTheDocument()
  expect(screen.queryByRole('checkbox')).toBeNull()
  fireEvent.change(carrera, { target: { value: 'IMTC' } })
  expect(screen.getByText('Todos los que faltan de pagar ya tienen su ficha.')).toBeInTheDocument()
  expect(hacer).toBeDisabled()
  fireEvent.click(screen.getByRole('checkbox'))
  expect(screen.getByText('Van a salir 290 fichas, ocho por hoja.')).toBeInTheDocument()
  fireEvent.click(hacer)
  await waitFor(() => expect(crear).toHaveBeenCalled())
  expect(enviado()).toMatchObject({
    ruta: '/adeudos/fichas/',
    cuerpo: { carrera: 'IMTC', todas: true },
  })
})

it('la cuota se carga a todos, después de ver a cuántos y cuánto suma', async () => {
  abrir()
  fireEvent.click(await screen.findByRole('button', { name: 'Cobrar a varios' }))
  const panel = within(screen.getByRole('dialog'))
  // solo lo que se carga en la cuenta, en el semestre que toca
  expect(panel.queryByRole('option', { name: /Credencial/ })).not.toBeInTheDocument()
  expect(panel.getByLabelText('De qué ciclo')).toHaveValue('2027-1')
  fireEvent.change(panel.getByLabelText('Qué se cobra'), { target: { value: '1' } })
  expect(await panel.findByRole('status')).toHaveTextContent(
    'Se carga a 1150 alumnos activos, también a quien repite: $460,000.00 en total.',
  )
  expect(panel.queryByLabelText('Matrículas')).not.toBeInTheDocument()
  fireEvent.click(panel.getByRole('button', { name: 'Cargar a 1150 alumnos' }))
  expect(await screen.findByText(/se cargó a 1150 alumnos/)).toBeInTheDocument()
  expect(enviado()).toMatchObject({
    ruta: '/adeudos/a-todos/',
    cuerpo: { concepto: '1', semestre: '2027-1' },
  })
})

it('un examen se carga a los de una lista, después de ver quiénes son', async () => {
  abrir()
  fireEvent.click(await screen.findByRole('button', { name: 'Cobrar a varios' }))
  const panel = within(screen.getByRole('dialog'))
  const escribir = (campo: string, value: string) =>
    fireEvent.change(panel.getByLabelText(campo), { target: { value } })
  escribir('Qué se cobra', '2')
  escribir('Detalle (opcional)', 'Física')
  escribir('Matrículas', '25059812 25059813')
  fireEvent.click(panel.getByRole('button', { name: 'Ver a quiénes' }))
  expect(await panel.findByRole('status')).toHaveTextContent(
    'Se carga a 1 alumno: $900.00 en total. A 1 alumno no: ya se había cargado',
  )
  expect(panel.getByText('LUIS GIL, 25059813')).toBeInTheDocument()
  // si cambia la lista, se vuelve a ver antes de cargar
  escribir('Matrículas', '25059813')
  expect(panel.queryByRole('status')).not.toBeInTheDocument()
  fireEvent.click(panel.getByRole('button', { name: 'Ver a quiénes' }))
  fireEvent.click(await panel.findByRole('button', { name: 'Cargar a 1 alumno' }))
  expect(await screen.findByText(/Física: se cargó a 1 alumno\./)).toBeInTheDocument()
  expect(pedidas.findLast((p) => p.metodo !== 'GET')).toMatchObject({
    ruta: '/adeudos/a-varios/',
    cuerpo: { concepto: '2', semestre: '2027-1', detalle: 'Física', matriculas: '25059813' },
  })
})

it('lo que se cargó mal se deshace de una vez, después de ver qué es', async () => {
  const mal = {
    cargado: '2027-01-12T16:00:00.123456Z',
    por: 'escolar',
    nombre: 'Quinta oportunidad, enero – junio 2027, Física',
    alumnos: 40,
    total: '36000.00',
  }
  resumen = { ...RESUMEN, cargas: [mal] }
  abrir()
  fireEvent.click(await screen.findByRole('button', { name: `Deshacer ${mal.nombre}` }))
  const dialogo = screen.getByRole('dialog', { name: 'Deshacer lo que se cargó' })
  expect(dialogo).toHaveTextContent('Se le quita a 40 alumnos: Quinta oportunidad')
  expect(dialogo).toHaveTextContent('$36,000.00 en total')
  fireEvent.click(within(dialogo).getByRole('button', { name: 'Deshacer' }))
  await waitFor(() =>
    expect(pedidas).toContainEqual({
      ruta: '/adeudos/deshacer/',
      metodo: 'POST',
      cuerpo: { cargado: mal.cargado },
    }),
  )
})

it('de un cobro, se puede ver solo a los de una carrera', async () => {
  abrir()
  fireEvent.click(await screen.findByRole('button', { name: /^Cuota interna, enero/ }))
  await screen.findByRole('option', { name: 'ISC' })
  fireEvent.change(screen.getByRole('combobox', { name: 'Filtrar por carrera' }), {
    target: { value: 'ISC' },
  })
  await waitFor(() =>
    expect(pedidas.at(-1)?.ruta).toMatch(/cobro=2027-1%2C1&carrera=ISC&q=&page=1$/),
  )
  // Al buscar, se busca entre todos.
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'ana' } })
  await waitFor(() => expect(pedidas.at(-1)?.ruta).toMatch(/cobro=&carrera=&q=ana/))
})

describe('quien causó baja o reingresó y no se le ha cobrado', () => {
  const LUIS = { matricula: '25059813', nombre: 'LUIS GIL' }
  const EVA = { matricula: '01234567', nombre: 'EVA RÍOS' }
  const BAJA = { ...QUINTA, id: 4, nombre: 'Baja', precio: '300.00' }

  it('se cobra con la lista ya puesta, y se puede quitar a alguien', async () => {
    conceptos = [...CONCEPTOS, BAJA]
    resumen = { ...RESUMEN, sin_su_cobro: { baja: [EVA, LUIS], reingreso: [] } }
    abrir()
    expect(await screen.findByText(/2 alumnos causaron baja y no se les ha cobrado/)).toBeVisible()
    expect(screen.queryByText(/reingres(ó|aron) y no/)).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Cobrar la baja' }))
    const panel = within(screen.getByRole('dialog'))
    expect(panel.getByLabelText('Qué se cobra')).toHaveDisplayValue('Baja, $300.00')
    expect(panel.getByLabelText('Matrículas')).toHaveValue('01234567 EVA RÍOS\n25059813 LUIS GIL')
    fireEvent.click(panel.getByRole('button', { name: 'Ver a quiénes' }))
    fireEvent.click(await panel.findByRole('button', { name: 'Cargar a 1 alumno' }))
    await waitFor(() =>
      expect(pedidas.findLast((p) => p.metodo !== 'GET')).toMatchObject({
        ruta: '/adeudos/a-varios/',
        cuerpo: { concepto: '4', matriculas: '01234567 EVA RÍOS\n25059813 LUIS GIL' },
      }),
    )
    // abierto a mano, empieza vacío
    fireEvent.click(await screen.findByRole('button', { name: 'Cobrar a varios' }))
    expect(within(screen.getByRole('dialog')).getByLabelText('Qué se cobra')).toHaveValue('')
  })

  it('sin su precio dice qué falta; y si no le toca, ya no se avisa', async () => {
    resumen = { ...RESUMEN, sin_su_cobro: { baja: [], reingreso: [LUIS] } }
    abrir()
    expect(await screen.findByText(/^LUIS GIL reingresó y no se le ha cobrado/)).toHaveTextContent(
      'Falta su precio en Conceptos y precios.',
    )
    fireEvent.click(screen.getByRole('button', { name: 'No le toca' }))
    const panel = within(screen.getByRole('dialog', { name: 'No cobrar el reingreso' }))
    fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
    await waitFor(() =>
      expect(pedidas.findLast((p) => p.metodo !== 'GET')).toMatchObject({
        ruta: '/adeudos/no-les-toca/reingreso/',
        cuerpo: { matriculas: ['25059813'] },
      }),
    )
  })

  it('a quien no carga adeudos no se le pide nada', async () => {
    perfil = permisos(false)
    resumen = { ...RESUMEN, sin_su_cobro: { baja: [EVA], reingreso: [] } }
    abrir()
    await screen.findByText('nos deben')
    expect(screen.queryByText(/causó baja/)).not.toBeInTheDocument()
  })
})

it('abre su estado de cuenta, aunque solo pueda verlo', async () => {
  URL.createObjectURL = vi.fn(() => 'blob:x')
  const ventana = { location: { href: '' } }
  vi.spyOn(window, 'open').mockReturnValue(ventana as unknown as Window)
  perfil = permisos(false)
  abrir('/adeudos/25059812')
  fireEvent.click(await screen.findByRole('button', { name: 'Abrir su estado de cuenta' }))
  await waitFor(() => expect(ventana.location.href).toBe('blob:x'))
  expect(pedidas.at(-1)?.ruta).toBe('/cuentas/25059812/pdf/')
})

it('hace la ficha solo con lo que va a pagar hoy', async () => {
  abrir('/adeudos/25059812')
  const panel = within(await screen.findByRole('dialog', { name: 'ANA PEÑA RUIZ' }))
  expect(panel.getByRole('button', { name: 'Hacer su ficha por $1,300.00' })).toBeEnabled()
  fireEvent.click(panel.getByLabelText(/^Quinta oportunidad/))
  fireEvent.click(panel.getByRole('button', { name: 'Hacer su ficha por $400.00' }))
  expect(await screen.findByText('Ficha hecha')).toBeInTheDocument()
  expect(enviado()).toMatchObject({ ruta: '/cuentas/25059812/ficha/', cuerpo: { adeudos: [7] } })
})

it('lo que acepta parcialidades se paga en partes, y se ve lo que ya pagó', async () => {
  const abonos = [
    { ficha: 21, fecha: '2027-01-15', monto: '300.00' },
    { ficha: 25, fecha: '2027-02-15', monto: '100.00' },
  ]
  cuenta = {
    ...CUENTA,
    adeudos: [DEBIDO, { ...CUENTA.adeudos[1], saldo: '500.00', parcialidades: true, abonos }],
  }
  abrir('/adeudos/25059812')
  const panel = within(await screen.findByRole('dialog', { name: 'ANA PEÑA RUIZ' }))
  expect(panel.getByText('Es lo que falta de $900.00.')).toBeInTheDocument()
  expect(panel.getByText(/Lo debe, le faltan \$500.00/)).toBeInTheDocument()
  expect(panel.getByRole('link', { name: '$300.00 el 15 ene 2027' })).toBeInTheDocument()
  // la cuota no pregunta cuánto
  fireEvent.change(panel.getByLabelText(/^Cuánto se paga hoy/), { target: { value: '200' } })
  fireEvent.click(panel.getByRole('button', { name: 'Hacer su ficha por $600.00' }))
  expect(await screen.findByText('Ficha hecha')).toBeInTheDocument()
  expect(enviado()?.cuerpo).toEqual({ adeudos: [7, 8], montos: { 8: '200' } })
})

it('se le carga la quinta con su materia, y dice si ya la tenía', async () => {
  abrir('/adeudos/25059812', {
    en: '/adeudos/',
    datos: { detalle: 'Ya se le había cargado.' },
  })
  const forma = within(await screen.findByRole('form', { name: 'Cargarle algo', hidden: true }))
  fireEvent.change(forma.getByLabelText('Qué se cobra'), { target: { value: '2' } })
  fireEvent.change(forma.getByLabelText('Detalle (opcional)'), { target: { value: 'Física' } })
  expect(forma.getByLabelText('Monto (opcional)')).toHaveAttribute('placeholder', '900.00')
  fireEvent.click(forma.getByText('Cargárselo'))
  expect(await forma.findByText('Ya se le había cargado.')).toBeInTheDocument()
  expect(enviado()?.cuerpo).toEqual({
    matricula: '25059812',
    concepto: '2',
    semestre: '2027-1',
    detalle: 'Física',
  })
})

it('se quita con su motivo; lo pagado no, y dice cuándo se pagó', async () => {
  abrir('/adeudos/25059812')
  const panel = within(await screen.findByRole('dialog', { name: 'ANA PEÑA RUIZ' }))
  const pagado = panel.getByRole('link', { name: 'Pagado' })
  expect(pagado).toHaveAttribute('href', '/pagos/4')
  expect(pagado.parentElement).toHaveTextContent('Pagado el 20 ago 2026. Lo cargó escolar')
  expect(panel.getAllByRole('button', { name: /^Quitar / })).toHaveLength(2)
  // perdonarlo es solo del administrador
  expect(panel.queryByRole('button', { name: /^Condonar / })).not.toBeInTheDocument()
  fireEvent.click(panel.getByRole('button', { name: 'Quitar Cuota interna, enero – junio 2027' }))
  fireEvent.change(panel.getByLabelText('Por qué se le quita'), {
    target: { value: 'Pidió su baja' },
  })
  fireEvent.click(panel.getByRole('button', { name: 'Quitar' }))
  await waitFor(() =>
    expect(enviado()).toMatchObject({
      ruta: '/adeudos/7/cancelar/',
      cuerpo: { motivo: 'Pidió su baja' },
    }),
  )
})

it('el administrador lo condona y escribe por qué', async () => {
  perfil = { es_admin: true }
  abrir('/adeudos/25059812')
  const panel = within(await screen.findByRole('dialog', { name: 'ANA PEÑA RUIZ' }))
  fireEvent.click(panel.getByRole('button', { name: 'Condonar Cuota interna, enero – junio 2027' }))
  fireEvent.change(panel.getByLabelText('Por qué se le condona'), {
    target: { value: 'Perdió su trabajo' },
  })
  fireEvent.click(panel.getByRole('button', { name: 'Condonar' }))
  await waitFor(() =>
    expect(enviado()).toMatchObject({
      ruta: '/adeudos/7/condonar/',
      cuerpo: { motivo: 'Perdió su trabajo' },
    }),
  )
})

it('el secretario administrativo pone los días para pagar la cuota; los demás los ven', async () => {
  abrir()
  expect(await screen.findByText(/Falta decir cuántos días/)).toHaveTextContent(
    'Lo pone el secretario administrativo.',
  )
  expect(screen.queryByRole('button', { name: 'Poner los días' })).not.toBeInTheDocument()
  cleanup()
  perfil = { es_admin: false, permisos: { pone_plazo: true } } as Partial<Perfil>
  resumen = { ...RESUMEN, cuota: { nombre: 'Cuota interna', dias_para_pagar: 10 } }
  abrir()
  expect(await screen.findByText(/Tienen 10 días para pagar «Cuota interna»/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Cambiar los días' }))
  const panel = within(screen.getByRole('dialog'))
  fireEvent.change(panel.getByLabelText('Días para pagarla'), { target: { value: '15' } })
  fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
  expect(await screen.findByText('Listo: tienen 15 días para pagar la cuota.')).toBeInTheDocument()
  expect(enviado()).toMatchObject({ ruta: '/adeudos/plazo/', cuerpo: { dias: '15' } })
})

it('a los que ya no están activos se les quita la cuota de una vez', async () => {
  resumen = { ...RESUMEN, ya_no_son_alumnos: 3 }
  abrir()
  fireEvent.click(await screen.findByRole('button', { name: 'Quitársela' }))
  const panel = within(screen.getByRole('dialog'))
  expect(panel.getByText(/ya no va a cursar ese ciclo: 3 en total/)).toBeInTheDocument()
  fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
  expect(await screen.findByText('Listo: se quitaron 3.')).toBeInTheDocument()
  expect(enviado()?.ruta).toBe('/adeudos/ya-no-son-alumnos/')
})

it('al terminar de cargar a los que deben, los demás quedan al corriente', async () => {
  abrir()
  fireEvent.click(await screen.findByRole('button', { name: 'Ya cargué a todos los que deben' }))
  const panel = within(screen.getByRole('dialog'))
  expect(panel.getByText(/Los 2 alumnos activos que faltan/)).toBeInTheDocument()
  fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
  expect(await screen.findByText(/2 alumnos revisados/)).toBeInTheDocument()
  expect(enviado()?.ruta).toBe('/cuentas/revisar-a-todos/')
})

it('sin el permiso solo se ve y se hace la ficha', async () => {
  perfil = permisos(false)
  abrir('/adeudos/25059812')
  const panel = within(await screen.findByRole('dialog', { name: 'ANA PEÑA RUIZ' }))
  expect(panel.getByRole('button', { name: /Hacer su ficha/ })).toBeInTheDocument()
  expect(panel.queryByRole('button', { name: /^Quitar / })).not.toBeInTheDocument()
  expect(panel.queryByText('Cargarle algo')).not.toBeInTheDocument()
  expect(panel.queryByRole('button', { name: /No debe nada|Ya está/ })).not.toBeInTheDocument()
  expect(screen.queryByText('Cobrar a varios')).not.toBeInTheDocument()
  expect(screen.queryByText('Cargar desde Excel')).not.toBeInTheDocument()
})

it('sin conceptos dice qué falta y a quién le toca', async () => {
  conceptos = [CONCEPTOS[2]]
  abrir()
  expect(await screen.findByText(/Los precios los pone el administrador o/)).toBeInTheDocument()
  expect(screen.queryByText('Cobrar a varios')).not.toBeInTheDocument()
  cleanup()
  perfil = { es_admin: false, permisos: { pone_precios: true } } as Partial<Perfil>
  abrir()
  expect(await screen.findByRole('link', { name: 'Conceptos y precios' })).toBeInTheDocument()
})

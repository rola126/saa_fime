import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { Adeudo, Cuenta, CuentaDetalle, Perfil, ResumenAdeudos } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import Adeudos from '../pages/Adeudos'

let perfil: Partial<Perfil>
vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))
const permisos = (carga_adeudos: boolean) =>
  ({ es_admin: false, permisos: { carga_adeudos } }) as Partial<Perfil>

const CUOTA = { id: 1, nombre: 'Cuota interna', precio: '400.00', activo: true, en_cuenta: true }
const QUINTA = { ...CUOTA, id: 2, nombre: 'Quinta oportunidad', precio: '900.00' }
const CONCEPTOS = [CUOTA, QUINTA, { ...CUOTA, id: 3, nombre: 'Credencial', en_cuenta: false }]
const RESUMEN: ResumenAdeudos = {
  por_cobrar: '1300.00',
  deben: 1,
  al_corriente: 0,
  sin_revisar: 2,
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
  situacion: 'por_cobrar',
  ficha: null,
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
    { ...DEBIDO, id: 8, concepto: 'Quinta oportunidad', detalle: 'Física', monto: '900.00' },
    { ...DEBIDO, id: 9, semestre: 'agosto – diciembre 2026', situacion: 'pagado', ficha: 4 },
  ],
  revisada: null,
}

let pedidas: { ruta: string; metodo: string; cuerpo?: unknown }[]
let conceptos: object[]

function abrir(ruta = '/adeudos', error?: { en: string; datos: object }) {
  pedidas = []
  vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
    const url = String(entrada).replace('/api/pagos', '')
    const metodo = init?.method ?? 'GET'
    const texto = typeof init?.body === 'string' ? init.body : null
    pedidas.push({ ruta: url, metodo, cuerpo: texto ? JSON.parse(texto) : init?.body })
    if (error && metodo === 'POST' && url.includes(error.en))
      return Promise.resolve(new Response(JSON.stringify(error.datos), { status: 400 }))
    const datos = url.includes('conceptos')
      ? conceptos
      : url.includes('resumen')
        ? RESUMEN
        : url.includes('a-todos')
          ? url.includes('revisar')
            ? { revisados: 2 }
            : { nombre: 'Cuota interna, enero – junio 2027', nuevos: 1150 }
          : url.endsWith('/ficha/')
            ? { id: 31, referencia: '270125059812015' }
            : url.includes('/cuentas/?')
              ? { count: 1, results: [ANA] }
              : CUENTA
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
})
afterEach(() => vi.restoreAllMocks())

it('abre con los que deben; al buscar busca entre todos, y un cobro dice quién falta', async () => {
  abrir()
  expect(await screen.findByText('ANA PEÑA RUIZ')).toBeInTheDocument()
  expect(screen.getByText(/^Debe \$/)).toHaveTextContent('Debe $1,300.00')
  expect(screen.getByText('1 de 2')).toBeInTheDocument()
  expect(lista()).toContain('estado=deben')
  fireEvent.change(screen.getByLabelText('Buscar alumno'), { target: { value: 'luis' } })
  await waitFor(() => expect(lista()).toContain('estado=&cobro=&q=luis'))
  fireEvent.click(screen.getByRole('button', { name: 'Cuota interna, enero – junio 2027' }))
  await waitFor(() => expect(lista()).toContain('estado=&cobro=2027-1%2C1&q='))
})

it('la cuota se carga a todos, después de ver a cuántos y cuánto suma', async () => {
  abrir()
  fireEvent.click(await screen.findByRole('button', { name: 'Cobrar a todos' }))
  const panel = within(screen.getByRole('dialog'))
  // solo lo que se carga en la cuenta, en el semestre que toca
  expect(panel.queryByRole('option', { name: /Credencial/ })).not.toBeInTheDocument()
  expect(panel.getByLabelText('De qué semestre')).toHaveValue('2027-1')
  fireEvent.change(panel.getByLabelText('Qué se cobra'), { target: { value: '1' } })
  expect(await panel.findByRole('status')).toHaveTextContent(
    'Se carga a 1150 alumnos activos: $460,000.00 en total.',
  )
  fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
  expect(await screen.findByText(/se cargó a 1150 alumnos/)).toBeInTheDocument()
  expect(enviado()).toMatchObject({
    ruta: '/adeudos/a-todos/',
    cuerpo: { concepto: '1', semestre: '2027-1' },
  })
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

it('se cancela con su motivo; lo pagado no', async () => {
  abrir('/adeudos/25059812')
  const panel = within(await screen.findByRole('dialog', { name: 'ANA PEÑA RUIZ' }))
  expect(panel.getByRole('link', { name: 'Pagado' })).toHaveAttribute('href', '/pagos/4')
  expect(panel.getAllByRole('button', { name: /^Cancelar / })).toHaveLength(2)
  fireEvent.click(panel.getByRole('button', { name: 'Cancelar Cuota interna, enero – junio 2027' }))
  fireEvent.change(panel.getByLabelText('Por qué ya no lo debe'), { target: { value: 'Beca' } })
  fireEvent.click(panel.getByRole('button', { name: 'Cancelar el adeudo' }))
  await waitFor(() =>
    expect(enviado()).toMatchObject({ ruta: '/adeudos/7/cancelar/', cuerpo: { motivo: 'Beca' } }),
  )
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
  expect(panel.queryByRole('button', { name: /^Cancelar / })).not.toBeInTheDocument()
  expect(panel.queryByText('Cargarle algo')).not.toBeInTheDocument()
  expect(panel.queryByRole('button', { name: /No debe nada|Ya está/ })).not.toBeInTheDocument()
  expect(screen.queryByText('Cobrar a todos')).not.toBeInTheDocument()
  expect(screen.queryByText('Cargar desde Excel')).not.toBeInTheDocument()
})

it('sin conceptos dice qué falta y a quién le toca', async () => {
  conceptos = [CONCEPTOS[2]]
  abrir()
  expect(await screen.findByText(/El administrador lo agrega/)).toBeInTheDocument()
  expect(screen.queryByText('Cobrar a todos')).not.toBeInTheDocument()
})

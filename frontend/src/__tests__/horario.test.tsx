import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { HoraDeClase, HoraOcupada, Perfil, Salon } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import Horario from '../pages/Horario'
import Salones from '../pages/Salones'

let perfil: Partial<Perfil>
vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))
const permisos = (arma_horarios: boolean) =>
  ({
    es_admin: false,
    modulos: ['horarios', 'docentes'],
    permisos: { arma_horarios },
  }) as Partial<Perfil>

const TRAMOS = Array.from({ length: 17 }, (_, i) => {
  const hora = (m: number) => `${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}`
  return `${hora(420 + i * 50)} a ${hora(470 + i * 50)}`
})
const AULA: Salon = { id: 1, nombre: 'Aula 1', tipo: 'aula', lugares: 30, activo: true }
const TALLER: Salon = { id: 2, nombre: 'Taller', tipo: 'laboratorio', lugares: null, activo: true }
const VIEJO: Salon = { id: 3, nombre: 'Aula vieja', tipo: 'aula', lugares: null, activo: false }
const materia = (id: number, nombre: string, horas: number) => ({ id, nombre, horas })
const clase = (id: number, nombre: string, horas: number, docente_nombre = '') => ({
  materia: materia(id, nombre, horas),
  docente: null,
  docente_nombre,
  tambien: [],
})
const GRUPO = {
  id: 5,
  periodo: '2027-1',
  texto: 'IMTC 1.º A',
  horas: 5,
  puestas: 1,
  clases: [clase(3, 'Cálculo', 3, 'ANA PRUEBA'), clase(4, 'Física', 2)],
}
const hora = (dia: number, numero: number, mas: Partial<HoraDeClase> = {}): HoraDeClase => ({
  dia,
  numero,
  grupo: 5,
  grupo_texto: 'IMTC 1.º A',
  materia: 3,
  materia_nombre: 'Cálculo',
  docente: 1,
  docente_nombre: 'ANA PRUEBA',
  salon: 1,
  salon_nombre: 'Aula 1',
  junto: [],
  ...mas,
})
let horas: HoraDeClase[]
let ocupadas: HoraOcupada[]
let falla: string
let tipo: string
let pedidas: { ruta: string; metodo: string; cuerpo?: unknown }[]

function abrir(ruta: string) {
  pedidas = []
  vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
    const url = String(entrada)
    const cuerpo: unknown = typeof init?.body === 'string' ? JSON.parse(init.body) : undefined
    pedidas.push({ ruta: url, metodo: init?.method ?? 'GET', cuerpo })
    if (falla && init?.method === 'POST')
      return Promise.resolve(
        new Response(JSON.stringify({ non_field_errors: [falla] }), { status: 400 }),
      )
    const datos = url.includes('periodos')
      ? [
          { clave: '2027-1V', texto: 'Verano 2027', grupos: 1 },
          { clave: '2027-1', texto: 'Enero – junio 2027', grupos: 1 },
        ]
      : url.includes('salones')
        ? [AULA, VIEJO, TALLER]
        : url.includes('docentes')
          ? [
              { id: 1, nombre: 'ANA PRUEBA', horas: 3, clases: [{}] },
              { id: 2, nombre: 'BETO PRUEBA', horas: 0, clases: [] },
            ]
          : url.includes('ocupadas')
            ? ocupadas
            : url.includes('horarios/horario')
              ? { tramos: TRAMOS, horas }
              : url.includes('grupos/?')
                ? [{ ...GRUPO, tipo }]
                : { ...GRUPO, tipo }
    return Promise.resolve(new Response(JSON.stringify(datos)))
  })
  render(
    <Avisos>
      <MemoryRouter initialEntries={[ruta]}>
        <Routes>
          <Route path="horario" element={<Horario />} />
          <Route path="salones" element={<Salones />} />
        </Routes>
      </MemoryRouter>
    </Avisos>,
  )
}
const enviado = () => pedidas.find((p) => p.cuerpo)

beforeEach(() => {
  perfil = permisos(true)
  horas = [hora(1, 1)]
  ocupadas = []
  falla = ''
  tipo = ''
})
afterEach(() => vi.restoreAllMocks())

it('sin elegir de quién, dice cuántas horas le faltan a cada grupo', async () => {
  abrir('/horario')
  expect(await screen.findByText('1 de 5 h puestas')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'IMTC 1.º A' })).toHaveAttribute(
    'href',
    '/horario?periodo=2027-1&grupo=5',
  )
  // solo los docentes que dan algo
  await screen.findByRole('option', { name: 'ANA PRUEBA' })
  expect(screen.queryByRole('option', { name: 'BETO PRUEBA' })).toBeNull()
})

it('se toca una hora libre y queda puesta con su materia y su salón', async () => {
  abrir('/horario?periodo=2027-1&grupo=5')
  expect(await screen.findByText(/Faltan 4 horas por poner/)).toBeInTheDocument()
  // de entrada, la primera materia a la que le faltan horas y el salón que ya usa el grupo
  expect(screen.getByRole('radio', { name: /Cálculo/ })).toBeChecked()
  expect(screen.getByLabelText('En qué salón')).toHaveValue('1')
  expect(screen.queryByRole('option', { name: /Aula vieja \(/ })).toBeNull()
  horas = [...horas, hora(2, 2)]
  fireEvent.click(screen.getByRole('button', { name: 'Poner el martes de 7:50 a 8:40' }))
  expect(
    await screen.findByRole('button', { name: 'Quitar el martes de 7:50 a 8:40' }),
  ).toBeInTheDocument()
  expect(enviado()).toMatchObject({
    ruta: '/api/horarios/grupos/5/hora/',
    cuerpo: { materia: 3, salon: 1, dia: 2, numero: 2, va: true },
  })
})

it('donde no cabe dice por qué, y dónde la tomarían juntos', async () => {
  ocupadas = [
    { dia: 1, numero: 2, cabe: false, que: 'ANA PRUEBA está con ISC 1.º A' },
    { dia: 1, numero: 3, cabe: true, que: 'Junto con ISC 1.º A' },
  ]
  abrir('/horario?periodo=2027-1&grupo=5')
  expect(await screen.findByText('ANA PRUEBA está con ISC 1.º A')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Poner el lunes de 7:50 a 8:40' })).toBeNull()
  expect(
    screen.getByRole('button', { name: 'Junto con ISC 1.º A el lunes de 8:40 a 9:30' }),
  ).toBeInTheDocument()
})

it('la que ya está completa solo se quita o se pasa a otro salón', async () => {
  horas = [hora(1, 1), hora(2, 1), hora(3, 1)]
  abrir('/horario?periodo=2027-1&grupo=5')
  fireEvent.click(await screen.findByRole('radio', { name: /Cálculo/ }))
  expect(screen.queryByRole('button', { name: /^Poner/ })).toBeNull()
  fireEvent.change(screen.getByLabelText('En qué salón'), { target: { value: '2' } })
  fireEvent.click(
    screen.getByRole('button', { name: 'Pasar a este salón el lunes de 7:00 a 7:50' }),
  )
  await waitFor(() =>
    expect(enviado()?.cuerpo).toEqual({ materia: 3, salon: 2, dia: 1, numero: 1, va: true }),
  )
})

it('quitar una hora', async () => {
  abrir('/horario?periodo=2027-1&grupo=5')
  fireEvent.click(await screen.findByRole('button', { name: 'Quitar el lunes de 7:00 a 7:50' }))
  await waitFor(() =>
    expect(enviado()?.cuerpo).toEqual({ materia: 3, salon: null, dia: 1, numero: 1, va: false }),
  )
})

it('si alguien más la ocupó antes, dice el motivo', async () => {
  falla = 'Aula 1 lo tiene ISC 1.º A el martes de 7:00 a 7:50.'
  abrir('/horario?periodo=2027-1&grupo=5')
  fireEvent.click(await screen.findByRole('button', { name: 'Poner el martes de 7:00 a 7:50' }))
  expect(await screen.findByText(falla)).toBeInTheDocument()
})

it('se ven las de la mañana, y las de la tarde si se piden', async () => {
  abrir('/horario?periodo=2027-1&grupo=5')
  await screen.findByRole('rowheader', { name: '12:00 a 12:50' })
  expect(screen.queryByRole('rowheader', { name: '12:50 a 13:40' })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Ver las de la tarde' }))
  expect(screen.getByRole('rowheader', { name: '20:20 a 21:10' })).toBeInTheDocument()
})

it('el de un docente dice qué grupo y dónde, sin botones', async () => {
  horas = [hora(1, 1), hora(1, 1, { grupo: 9, grupo_texto: 'ISC 1.º A' })]
  abrir('/horario?periodo=2027-1&docente=1')
  const tabla = within(await screen.findByRole('table'))
  expect(tabla.getByText('IMTC 1.º A')).toBeInTheDocument()
  expect(tabla.getByText('ISC 1.º A')).toBeInTheDocument()
  expect(tabla.queryByText('Sábado')).toBeNull()
  expect(tabla.queryByRole('button')).toBeNull()
})

it('quien solo mira ve el del grupo sin poder cambiarlo', async () => {
  perfil = permisos(false)
  horas = [hora(1, 1, { salon: null, salon_nombre: '', junto: ['ISC 1.º A'] })]
  abrir('/horario?periodo=2027-1&grupo=5')
  expect(await screen.findByText('Junto con ISC 1.º A')).toBeInTheDocument()
  expect(screen.getByText('Sin salón')).toBeInTheDocument()
  expect(screen.queryByRole('radio')).toBeNull()
  expect(within(screen.getByRole('table')).queryByRole('button')).toBeNull()
})

it('agrega un salón y corrige otro', async () => {
  abrir('/salones')
  expect(await screen.findByText('Ya no se usa')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Agregar salón' }))
  fireEvent.change(screen.getByLabelText('Nombre'), { target: { value: 'Cómputo 1' } })
  fireEvent.change(screen.getByLabelText('Qué es'), { target: { value: 'computo' } })
  fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
  await screen.findByText('Se guardó «Cómputo 1».')
  expect(enviado()?.cuerpo).toEqual({
    nombre: 'Cómputo 1',
    tipo: 'computo',
    lugares: null,
    activo: true,
  })
  pedidas = []
  fireEvent.click(screen.getByRole('button', { name: 'Aula 1' }))
  fireEvent.click(screen.getByLabelText('Se usa'))
  fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
  await waitFor(() =>
    expect(enviado()).toMatchObject({
      ruta: '/api/horarios/salones/1/',
      metodo: 'PATCH',
      cuerpo: { lugares: 30, activo: false },
    }),
  )
})

it('en vacaciones se ponen más horas que en el semestre', async () => {
  tipo = 'intersemestral'
  horas = [hora(1, 1), hora(1, 2), hora(1, 3)] // las 3 que lleva Cálculo en el semestre
  abrir('/horario?periodo=2027-1V&grupo=5')
  expect(await screen.findByText(/Pon todas las que se den a la semana/)).toBeInTheDocument()
  expect(screen.getByLabelText('Semestre')).toHaveValue('2027-1V')
  const calculo = screen.getByRole('radio', { name: /3 h a la semana, ANA PRUEBA/ })
  fireEvent.click(calculo)
  expect(
    await screen.findByRole('button', { name: 'Poner el martes de 7:50 a 8:40' }),
  ).toBeInTheDocument()
})

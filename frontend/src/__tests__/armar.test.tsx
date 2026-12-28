import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { Armado, Perfil } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import { areasDe } from '../modulos'
import ArmarHorario from '../pages/ArmarHorario'
import Docente from '../pages/Docente'
import MiHorario from '../pages/MiHorario'

let perfil: Partial<Perfil>
vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))
const permisos = (arma_horarios: boolean) =>
  ({
    es_admin: false,
    modulos: ['horarios', 'docentes'],
    permisos: { arma_horarios, coordina_docentes: arma_horarios },
  }) as Partial<Perfil>

const TRAMOS = ['7:00 a 7:50', '7:50 a 8:40', '8:40 a 9:30']
const GRUPO = { id: 5, texto: 'IMTC 1.º A', alumnos: 30, turno: null, horas: 8, puestas: 0 }
const MANANA = { id: 1, nombre: 'Matutino', desde: 1, hasta: 2, horas: '7:00 a 8:40' }
const RESULTADO: NonNullable<Armado['resultado']> = {
  horas: 8,
  puestas: 6,
  faltan: [
    { grupo: 5, grupo_texto: 'IMTC 1.º A', materia: 'Física', horas: 2, por: 'No quedó lugar.' },
  ],
  sin_docente: [],
  juntas: [{ materia: 'Cálculo', grupos: ['IMTC 1.º A', 'ISC 1.º A'], practica_aparte: false }],
  fuera_de_turno: [
    { grupo: 5, grupo_texto: 'IMTC 1.º A', turno: 'Matutino', horas: '7:00 a 9:30' },
  ],
  opciones: { con: 1, de: 2 },
  preferidas: 4,
  no_preferidas: [{ docente: 'ANA PRUEBA', horas: 3 }],
  uso: [{ turno: 'Matutino', grupos: 1, aulas: 77 }],
  no_caben: [],
}
const DOCENCIA = {
  id: 1,
  nombre: 'ANA PRUEBA',
  horas_maximas: null,
  no_puede: [101],
  prefiere: [],
  materias: [
    { materia: 3, nombre: 'Cálculo', de: 'IMTC, plan A34', de_a: null, grupos: ['IMTC 1.º A'] },
  ],
  tramos: TRAMOS,
}
const OPCIONES = [
  { materia: 3, nombre: 'Cálculo', de: 'IMTC, plan A34', ids: [3, 30] },
  { materia: 4, nombre: 'Física', de: 'IMTC, plan A34', ids: [4] },
]
let armado: Armado
let mio: object
let pedidas: { ruta: string; metodo: string; cuerpo?: unknown }[]

function abrir(ruta: string) {
  pedidas = []
  vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
    const url = String(entrada)
    const cuerpo: unknown = typeof init?.body === 'string' ? JSON.parse(init.body) : undefined
    pedidas.push({ ruta: url, metodo: init?.method ?? 'GET', cuerpo })
    if (init?.method === 'POST' && url.endsWith('/armado/')) armado = { ...armado, armandose: true }
    const datos = url.includes('periodos')
      ? [{ clave: '2027-1', texto: 'Enero – junio 2027', grupos: 1 }]
      : url.includes('armado')
        ? armado
        : url.includes('turnos')
          ? [MANANA]
          : url.includes('mio')
            ? mio
            : url.includes('docentes')
              ? { ...DOCENCIA, opciones: OPCIONES }
              : [GRUPO]
    return Promise.resolve(new Response(JSON.stringify(datos)))
  })
  render(
    <Avisos>
      <MemoryRouter initialEntries={[ruta]}>
        <Routes>
          <Route path="armar" element={<ArmarHorario />} />
          <Route path="docentes/:id" element={<Docente />} />
          <Route path="mi-horario" element={<MiHorario />} />
        </Routes>
      </MemoryRouter>
    </Avisos>,
  )
}
const enviado = () => pedidas.find((p) => p.cuerpo)

beforeEach(() => {
  perfil = permisos(true)
  armado = {
    sabado: false,
    armandose: false,
    termino: null,
    publicado: null,
    tramos: TRAMOS,
    resultado: null,
    por_revisar: [{ que: 'materias', texto: 'Nadie da estas materias', quienes: ['Física'] }],
    sin_completar: ['Física de IMTC 1.º A'],
  }
  mio = { ...DOCENCIA, periodos: [], periodo: '', horas: [] }
})
afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

it('no enlaza a un módulo donde la persona no entra', async () => {
  perfil = { ...permisos(true), modulos: ['horarios'] }
  const revisar = { que: 'horas', texto: 'No han dicho sus horas', quienes: ['ANA'] }
  armado = { ...armado, por_revisar: [revisar] }
  abrir('/armar')
  expect(await screen.findByText('Ir a Docentes')).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: 'Ir a Docentes' })).toBeNull()
})

it('dice qué revisar, lo manda armar y al terminar dice cómo quedó', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  abrir('/armar')
  expect(await screen.findByText('Nadie da estas materias')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Ir a Grupos' })).toHaveAttribute('href', '/grupos')
  fireEvent.click(screen.getByLabelText('También hay clases en sábado'))
  fireEvent.click(screen.getByRole('button', { name: 'Armar el horario' }))
  expect(await screen.findByText(/Se está armando/)).toBeInTheDocument()
  expect(enviado()?.cuerpo).toEqual({ periodo: '2027-1', sabado: true })
  expect(screen.queryByRole('button', { name: 'Armar el horario' })).toBeNull()

  armado = { ...armado, armandose: false, termino: '2027-01-05T10:00:00Z', resultado: RESULTADO }
  await act(() => vi.advanceTimersByTimeAsync(4100)) // lo pregunta solo
  expect(await screen.findByText('Están puestas 6 de 8 horas.')).toBeInTheDocument()
  expect(screen.getByText('Física. No quedó lugar.')).toBeInTheDocument()
  expect(screen.getByText('77 %')).toBeInTheDocument()
  expect(screen.getByText(/1 de 2 materias .* con otro docente/)).toBeInTheDocument()
  expect(screen.getByText('IMTC 1.º A, ISC 1.º A')).toBeInTheDocument() // van juntos
  expect(screen.getByText('7:00 a 9:30')).toBeInTheDocument()
  expect(screen.getByText('Docentes con horas que no prefieren: 1')).toBeInTheDocument()
  expect(screen.queryByText(/Materias sin docente/)).toBeNull()
})

it('se publica, y publicado ya no se puede armar', async () => {
  armado = { ...armado, resultado: RESULTADO, termino: '2027-01-05T10:00:00Z' }
  abrir('/armar')
  await screen.findByRole('button', { name: 'Volver a armarlo' })
  expect(screen.getByText(/les falta docente u horas a: Física de IMTC 1\.º A/)).toBeInTheDocument()
  armado = { ...armado, publicado: '2027-01-06T10:00:00Z' }
  fireEvent.click(screen.getByRole('button', { name: 'Publicarlo a los docentes' }))
  expect(await screen.findByRole('button', { name: 'Dejar de publicarlo' })).toBeInTheDocument()
  expect(enviado()).toMatchObject({
    ruta: '/api/horarios/armado/publicar/',
    cuerpo: { publicado: true },
  })
  expect(screen.queryByRole('button', { name: 'Volver a armarlo' })).toBeNull()
})

it('los alumnos y el turno de cada grupo se guardan solos', async () => {
  abrir('/armar')
  const alumnos = await screen.findByLabelText('Alumnos de IMTC 1.º A')
  fireEvent.blur(alumnos) // sin cambios no se manda nada
  expect(enviado()).toBeUndefined()
  fireEvent.change(alumnos, { target: { value: '35' } })
  fireEvent.blur(alumnos)
  await waitFor(() =>
    expect(enviado()).toMatchObject({ ruta: '/api/horarios/grupos/5/', cuerpo: { alumnos: 35 } }),
  )
  pedidas = []
  fireEvent.change(screen.getByLabelText('Turno de IMTC 1.º A'), { target: { value: '1' } })
  await waitFor(() => expect(enviado()?.cuerpo).toEqual({ turno: 1 }))
})

it('se cambia de qué hora a qué hora va un turno', async () => {
  abrir('/armar')
  fireEvent.click(await screen.findByRole('button', { name: 'Matutino' }))
  fireEvent.change(screen.getByLabelText('Termina a las'), { target: { value: '3' } })
  fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
  await waitFor(() =>
    expect(enviado()).toMatchObject({
      ruta: '/api/horarios/turnos/1/',
      metodo: 'PATCH',
      cuerpo: { nombre: 'Matutino', desde: 1, hasta: 3 },
    }),
  )
})

it('quien solo mira no puede armarlo ni publicarlo', async () => {
  perfil = permisos(false)
  armado = { ...armado, resultado: RESULTADO, termino: '2027-01-05T10:00:00Z' }
  abrir('/armar')
  expect(await screen.findByRole('button', { name: 'Hojas de los docentes' })).toBeInTheDocument()
  for (const texto of [/armarlo/, /Publicarlo/, /Quitar/])
    expect(screen.queryByRole('button', { name: texto })).toBeNull()
})

it('se anota qué da un docente, cómo lo quiere y a qué horas puede', async () => {
  abrir('/docentes/1')
  const agregar = await screen.findByLabelText('Agregar una materia')
  // la que ya se le dio en un grupo se quita en ese grupo
  expect(screen.getByText('IMTC, plan A34. En IMTC 1.º A')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Quitar Cálculo' })).toBeNull()
  // la que ya da no se vuelve a ofrecer
  expect(within(agregar).queryByRole('option', { name: /Cálculo/ })).toBeNull()
  fireEvent.change(agregar, { target: { value: '4' } })
  const fisica = within(screen.getByRole('group', { name: 'Física' }))
  fireEvent.change(fisica.getByLabelText('Cómo la quiere'), { target: { value: '3' } })
  fireEvent.change(screen.getByLabelText(/Lo más que da/), { target: { value: '20' } })
  // estaba en «no puede»: se quita; y el martes completo, como preferido
  fireEvent.click(screen.getByRole('button', { name: 'Lunes de 7:00 a 7:50: No puede' }))
  expect(screen.getByRole('button', { name: 'Lunes de 7:00 a 7:50: libre' })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('radio', { name: /Prefiere/ }))
  fireEvent.click(screen.getByRole('button', { name: 'Martes' }))
  fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
  expect(await screen.findByText('Se guardó lo de ANA PRUEBA.')).toBeInTheDocument()
  expect(enviado()).toMatchObject({
    ruta: '/api/docentes/1/',
    metodo: 'PATCH',
    cuerpo: {
      horas_maximas: 20,
      no_puede: [],
      prefiere: [201, 202, 203],
      materias: [
        { materia: 3, de_a: null },
        { materia: 4, de_a: 3 },
      ],
    },
  })
})

it('una hora no puede estar marcada de las dos formas', async () => {
  abrir('/docentes/1')
  fireEvent.click(await screen.findByRole('radio', { name: /Prefiere/ }))
  fireEvent.click(screen.getByRole('button', { name: '7:00 a 7:50' })) // toda la semana
  fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
  await waitFor(() =>
    expect(enviado()?.cuerpo).toMatchObject({
      no_puede: [],
      prefiere: [101, 201, 301, 401, 501, 601],
    }),
  )
})

it('el docente dice sus horas, pero no qué materias da', async () => {
  abrir('/mi-horario')
  expect(await screen.findByText(/Tu horario sale aquí cuando se publique/)).toBeInTheDocument()
  expect(screen.queryByLabelText('Agregar una materia')).toBeNull()
  expect(screen.queryByRole('button', { name: 'Quitar Cálculo' })).toBeNull()
  fireEvent.change(screen.getByLabelText('Cómo la quieres'), { target: { value: '2' } })
  fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
  await waitFor(() =>
    expect(enviado()).toMatchObject({
      ruta: '/api/docentes/mio/',
      cuerpo: { no_puede: [101], materias: [{ materia: 3, de_a: 2 }] },
    }),
  )
  expect(enviado()?.cuerpo).not.toHaveProperty('horas_maximas')
})

it('publicado, el docente ve su horario', async () => {
  const clase = { dia: 1, numero: 2, grupo: 5, grupo_texto: 'IMTC 1.º A', materia: 3, junto: [] }
  mio = {
    ...DOCENCIA,
    periodos: [{ clave: '2027-1', texto: 'Enero – junio 2027' }],
    periodo: '2027-1',
    horas: [{ ...clase, materia_nombre: 'Cálculo', docente: 1, salon: 1, salon_nombre: 'Aula 1' }],
  }
  abrir('/mi-horario')
  const semana = within(await screen.findByRole('region', { name: 'Horario de la semana' }))
  expect(semana.getByText('Aula 1')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Mi horario en PDF' })).toBeInTheDocument()
})

it('una cuenta que no es de un docente lo dice', async () => {
  mio = { id: null }
  abrir('/mi-horario')
  expect(await screen.findByText(/Tu cuenta no es de un docente/)).toBeInTheDocument()
})

it('a un docente solo le sale lo suyo en el menú', () => {
  const docente = { es_admin: false, modulos: ['docentes'], permisos: {} } as unknown as Perfil
  const suyas = areasDe(docente).find((a) => a.clave === 'docentes')
  expect(suyas?.enlaces.map((e) => e.a)).toEqual([
    '/mi-horario',
    '/mi-asistencia',
    '/mis-planeaciones',
    '/academias',
  ])
})

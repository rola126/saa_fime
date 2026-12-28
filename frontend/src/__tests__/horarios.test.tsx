import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { Carrera, Equivalentes as Datos, GrupoDetalle, Materia, Perfil } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import Docentes from '../pages/Docentes'
import Equivalentes from '../pages/Equivalentes'
import GruposEscolares from '../pages/GruposEscolares'
import Materias from '../pages/Materias'

let perfil: Partial<Perfil>
vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))

const permisos = (arma_horarios: boolean) =>
  ({
    es_admin: false,
    modulos: ['horarios', 'docentes'],
    permisos: { arma_horarios },
  }) as Partial<Perfil>
const CARRERAS: Carrera[] = [
  {
    id: 1,
    nombre: 'Mecatrónica',
    siglas: 'IMTC',
    activa: true,
    planes: [
      { id: 7, clave: 'A34', duracion_semestres: 9, activo: true },
      { id: 8, clave: '957', duracion_semestres: 10, activo: false },
    ],
  },
]
const SEMESTRES = [
  { clave: '2027-1', texto: 'Enero – junio 2027', grupos: 0 },
  { clave: '2026-2', texto: 'Agosto – diciembre 2026', grupos: 1 },
]
const MATERIA: Materia = {
  id: 3,
  plan: 7,
  clave: 'A34101',
  nombre: 'Matemáticas',
  semestre: 1,
  horas_teoria: 3,
  horas_practica: 2,
  horas: 5,
  optativa: false,
  seguidas: null,
  laboratorios: [],
}
const OPTATIVA: Materia = {
  ...MATERIA,
  id: 4,
  clave: 'A34102',
  nombre: 'Robótica',
  horas: 3,
  optativa: true,
}
const GRUPO: GrupoDetalle = {
  id: 5,
  periodo: '2026-2',
  plan: 7,
  semestre: 1,
  nombre: 'A',
  texto: 'IMTC 1.º A',
  materias: 1,
  con_docente: 0,
  horas: 5,
  puestas: 0,
  alumnos: null,
  turno: null,
  tipo: '',
  clases: [
    {
      materia: MATERIA,
      docente: null,
      docente_nombre: '',
      tambien: [{ grupo: 9, texto: 'ISC 1.º A', docente: 'ANA PRUEBA', se_empalma: false }],
    },
  ],
}
const CLASE = { grupo: 5, grupo_texto: 'IMTC 1.º A', materia: 'Matemáticas', horas: 5 }
const DOCENTES = [
  { id: 1, nombre: 'ANA PRUEBA', horas: 5, clases: [CLASE], anotadas: 1 },
  { id: 2, nombre: 'BETO PRUEBA', horas: 0, clases: [], anotadas: 0 },
]

const SALONES = [
  { id: 1, nombre: 'Aula 1', tipo: 'aula', lugares: 30, activo: true },
  { id: 2, nombre: 'Taller', tipo: 'laboratorio', lugares: 20, activo: true },
]

const AQUI = { ...MATERIA, plan_texto: 'IMTC, plan A34' }
const ALLA = {
  ...MATERIA,
  id: 30,
  plan: 9,
  clave: '966101',
  horas: 4,
  plan_texto: 'ISC, plan 966',
}
const FISICA = { ...ALLA, id: 31, nombre: 'Física I' }
let equivalentes: Datos
let grupos: GrupoDetalle[]

let pedidas: { ruta: string; metodo: string; cuerpo?: unknown }[]

function abrir(ruta: string) {
  pedidas = []
  vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
    const url = String(entrada)
    const texto = typeof init?.body === 'string' ? init.body : null
    const cuerpo: unknown = texto ? JSON.parse(texto) : init?.body
    pedidas.push({ ruta: url, metodo: init?.method ?? 'GET', cuerpo })
    if (url.includes('importar'))
      return Promise.resolve(
        new Response(JSON.stringify({ archivo: ['Fila 3: falta el nombre.'] }), { status: 400 }),
      )
    if (init?.method === 'POST' && url.endsWith('/grupos/'))
      return Promise.resolve(new Response(JSON.stringify([GRUPO, { ...GRUPO, id: 6 }])))
    if (url.includes('equivalentes') || url.includes('separar'))
      return Promise.resolve(new Response(JSON.stringify(equivalentes)))
    if (url.includes('proyeccion'))
      return Promise.resolve(
        new Response(JSON.stringify({ semestres: { 1: 65 }, sin_carrera: 12 })),
      )
    if (url.includes('salones')) return Promise.resolve(new Response(JSON.stringify(SALONES)))
    const datos = url.includes('periodos')
      ? SEMESTRES
      : url.includes('docentes')
        ? DOCENTES
        : url.includes('asignar') || url.includes('llevar')
          ? { ...GRUPO, con_docente: 1, clases: [{ ...GRUPO.clases[0], docente: 2 }] }
          : url.includes('carreras')
            ? CARRERAS
            : url.includes('materias')
              ? [MATERIA, OPTATIVA]
              : url.includes('periodo=')
                ? grupos
                : GRUPO
    return Promise.resolve(new Response(JSON.stringify(datos)))
  })
  render(
    <Avisos>
      <MemoryRouter initialEntries={[ruta]}>
        <Routes>
          <Route path="grupos/:id?" element={<GruposEscolares />} />
          <Route path="docentes" element={<Docentes />} />
          <Route path="materias" element={<Materias />} />
          <Route path="equivalentes" element={<Equivalentes />} />
        </Routes>
      </MemoryRouter>
    </Avisos>,
  )
}
const enviado = () => pedidas.find((p) => p.cuerpo)

beforeEach(() => {
  perfil = permisos(true)
  equivalentes = { por_revisar: [], juntas: [] }
  grupos = [GRUPO]
})
afterEach(() => vi.restoreAllMocks())

it('abre en el semestre que tiene grupos y dice cuántas materias faltan', async () => {
  abrir('/grupos')
  expect(await screen.findByText('Falta 1 materia por asignar.')).toBeInTheDocument()
  expect(screen.getByLabelText('Semestre')).toHaveValue('2026-2')
  expect(screen.getByText('0 de 1 con docente')).toBeInTheDocument()
})

it('al elegir quién da la materia se guarda solo', async () => {
  abrir('/grupos/5')
  const elegir = await screen.findByLabelText('Matemáticas')
  await within(elegir).findByRole('option', { name: 'BETO PRUEBA (0 h)' })
  fireEvent.change(elegir, { target: { value: '2' } })
  await waitFor(() => expect(elegir).toHaveValue('2'))
  expect(enviado()).toMatchObject({
    ruta: '/api/horarios/grupos/5/asignar/',
    cuerpo: { materia: 3, docente: 2 },
  })
  await waitFor(() =>
    expect(screen.queryByRole('button', { name: 'Quitar el grupo' })).not.toBeInTheDocument(),
  )
})

it('abre los grupos de una carrera y pregunta por las optativas', async () => {
  abrir('/grupos/nuevo')
  await screen.findByRole('option', { name: 'IMTC, plan A34' })
  expect(screen.queryByRole('option', { name: 'IMTC, plan 957' })).not.toBeInTheDocument()
  const panel = within(screen.getByRole('dialog'))
  fireEvent.change(panel.getByLabelText('Carrera y plan'), { target: { value: '7' } })
  const grupos = await panel.findByLabelText('1.º semestre')
  expect(panel.getByText('1 materia. Ya abiertos: A')).toBeInTheDocument()
  expect(panel.queryByLabelText('Robótica (3 h)')).not.toBeInTheDocument()
  fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
  expect(panel.getByText('Escribe qué grupos hay en algún semestre.')).toBeInTheDocument()
  fireEvent.change(grupos, { target: { value: 'B, C,' } })
  fireEvent.click(panel.getByLabelText('Robótica (3 h)'))
  // ya hay un grupo A: los del padrón no son todos de los nuevos
  const esperados = panel.getByLabelText('Alumnos esperados en 1.º (opcional)')
  expect(esperados).toHaveValue(null)
  fireEvent.change(esperados, { target: { value: '40' } })
  fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
  await screen.findByText('Se abrieron 2 grupos.')
  expect(enviado()?.cuerpo).toEqual({
    plan: '7',
    periodo: '2026-2',
    semestres: [{ semestre: 1, nombres: ['B', 'C'], alumnos: 40, optativas: [4] }],
  })
})

it('al abrir los primeros grupos propone cuántos alumnos se esperan según el padrón', async () => {
  grupos = []
  abrir('/grupos/nuevo')
  await screen.findByRole('option', { name: 'IMTC, plan A34' })
  fireEvent.change(screen.getByLabelText('Carrera y plan'), { target: { value: '7' } })
  fireEvent.change(await screen.findByLabelText('1.º semestre'), { target: { value: 'A, B' } })
  expect(await screen.findByLabelText('Alumnos esperados en 1.º (opcional)')).toHaveValue(65)
  expect(screen.getByText(/12 alumnos sin carrera anotada/)).toBeInTheDocument()
})

it('después se le puede agregar una optativa al grupo', async () => {
  abrir('/grupos/5')
  fireEvent.click(await screen.findByText('Cambiar las materias que lleva'))
  const optativa = await screen.findByLabelText('Robótica')
  expect(screen.getByRole('checkbox', { name: 'Matemáticas' })).toBeChecked()
  expect(optativa).not.toBeChecked()
  fireEvent.click(optativa)
  await waitFor(() =>
    expect(enviado()).toMatchObject({
      ruta: '/api/horarios/grupos/5/llevar/',
      cuerpo: { materia: 4, lleva: true },
    }),
  )
})

it('quien solo entra lo ve sin poder cambiarlo', async () => {
  perfil = permisos(false)
  abrir('/grupos/5')
  expect(await screen.findByText(/Sin docente/)).toBeInTheDocument()
  expect(screen.queryByLabelText('Matemáticas')).not.toBeInTheDocument()
  for (const texto of ['Abrir grupos', 'Quitar el grupo', 'Cambiar las materias que lleva'])
    expect(screen.queryByText(texto)).not.toBeInTheDocument()
})

it('cada docente sale con lo que da y sus horas; quien no da nada, no sale', async () => {
  abrir('/docentes')
  const fila = (await screen.findByText('ANA PRUEBA')).closest('li') as HTMLElement
  expect(fila).toHaveTextContent('ANA PRUEBASu horario 5 hMatemáticas, IMTC 1.º A (5 h)')
  expect(screen.queryByText('BETO PRUEBA')).not.toBeInTheDocument()
  // al buscarlo sí sale, para poder anotar qué puede dar
  fireEvent.change(screen.getByLabelText('Buscar docentes'), { target: { value: 'beto' } })
  expect(screen.getByRole('link', { name: 'BETO PRUEBA' })).toHaveAttribute('href', '/docentes/2')
  expect(screen.getByText('Falta anotar qué materias da')).toBeInTheDocument()
})

it('las materias salen por semestre y el Excel mal dice en qué fila', async () => {
  abrir('/materias')
  await screen.findByRole('option', { name: 'IMTC, plan A34' })
  fireEvent.change(screen.getByLabelText('Carrera y plan'), { target: { value: '7' } })
  const semestre = await screen.findByRole('region', { name: 'Semestre 1' })
  expect(within(semestre).getByText('Matemáticas')).toBeInTheDocument()
  const archivo = new File(['x'], 'plan.xlsx')
  fireEvent.change(screen.getByLabelText('Archivo de Excel'), { target: { files: [archivo] } })
  fireEvent.click(screen.getByRole('button', { name: 'Cargar materias' }))
  expect(await screen.findByText('Fila 3: falta el nombre.')).toBeInTheDocument()
  const formulario = enviado()?.cuerpo as FormData
  expect(formulario.get('plan')).toBe('7')
})

it('en cada materia se dice en qué laboratorio es su práctica y cuánto puede ir seguida', async () => {
  abrir('/materias')
  await screen.findByRole('option', { name: 'IMTC, plan A34' })
  fireEvent.change(screen.getByLabelText('Carrera y plan'), { target: { value: '7' } })
  fireEvent.click(await screen.findByRole('button', { name: 'Matemáticas' }))
  const panel = within(screen.getByRole('dialog'))
  fireEvent.click(await panel.findByLabelText('Taller'))
  expect(panel.queryByLabelText('Aula 1')).toBeNull()
  fireEvent.change(panel.getByLabelText(/Lo más que puede ir seguida/), { target: { value: '3' } })
  fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
  await waitFor(() =>
    expect(enviado()?.cuerpo).toMatchObject({ seguidas: 3, laboratorios: [2], optativa: false }),
  )
})

it('dice qué grupos de otra carrera llevan la misma materia', async () => {
  abrir('/grupos/5')
  expect(
    await screen.findByText(/También la lleva ISC 1\.º A con ANA PRUEBA \(no se empalma\)/),
  ).toBeInTheDocument()
})

it('propone las que se llaman igual: se confirma, o se desmarca la que no es', async () => {
  const TERCERA = { ...ALLA, id: 32, plan: 10, plan_texto: 'IME, plan B12', horas: 5 }
  equivalentes = {
    por_revisar: [
      {
        nombre: 'Matemáticas',
        materias: [AQUI, ALLA, TERCERA],
        propuestas: [3, 30, 32],
        confirmadas: [3, 32],
      },
    ],
    juntas: [],
  }
  abrir('/equivalentes')
  const propuesta = within(await screen.findByRole('region', { name: 'Matemáticas' }))
  expect(propuesta.getByText('No tienen las mismas horas')).toBeInTheDocument()
  fireEvent.click(propuesta.getByLabelText('ISC, plan 966'))
  expect(propuesta.getAllByText(/Ya confirmada/)).toHaveLength(2)
  expect(propuesta.queryByText('No tienen las mismas horas')).toBeNull()
  equivalentes = { por_revisar: [], juntas: [[AQUI, TERCERA]] }
  fireEvent.click(propuesta.getByRole('button', { name: 'Son la misma' }))
  expect(await screen.findByRole('heading', { name: 'Ya confirmadas' })).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: /Por revisar/ })).toBeNull()
  expect(enviado()).toMatchObject({
    ruta: '/api/horarios/equivalentes/',
    cuerpo: { materias: [3, 32], otras: [30] },
  })
})

it('con una sola marcada no se confirma; si no son la misma, no se marca ninguna', async () => {
  equivalentes = {
    por_revisar: [
      { nombre: 'Matemáticas', materias: [AQUI, ALLA], propuestas: [3], confirmadas: [] },
    ],
    juntas: [],
  }
  abrir('/equivalentes')
  expect(await screen.findByRole('button', { name: 'Son la misma' })).toBeDisabled()
  fireEvent.click(screen.getByRole('button', { name: 'No son la misma' }))
  await screen.findByText('Ya no se pregunta por «Matemáticas».')
  expect(enviado()?.cuerpo).toEqual({ materias: [], otras: [3, 30] })
})

it('las confirmadas se buscan y se quitan', async () => {
  equivalentes = { por_revisar: [], juntas: [[AQUI, FISICA]] }
  abrir('/equivalentes')
  expect(await screen.findByText('Horas distintas')).toBeInTheDocument()
  expect(screen.getByText(/ISC, plan 966: Física I/)).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('Buscar equivalentes'), { target: { value: 'quimica' } })
  expect(screen.getByText('Ninguna coincide.')).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('Buscar equivalentes'), { target: { value: 'fisica' } })
  fireEvent.click(screen.getByRole('button', { name: 'Quitar la de ISC, plan 966' }))
  await screen.findByText('Se quitó Física I de ISC, plan 966.')
  expect(enviado()?.ruta).toBe('/api/horarios/materias/31/separar/')
})

it('junta a mano dos que no se llaman igual', async () => {
  abrir('/equivalentes')
  fireEvent.click(await screen.findByRole('button', { name: 'Juntar materias' }))
  for (const [titulo, materia] of [
    ['Una', '3'],
    ['La otra', '4'],
  ]) {
    const lado = within(screen.getByRole('group', { name: titulo }))
    await lado.findByRole('option', { name: 'IMTC, plan A34' })
    fireEvent.change(lado.getByLabelText('Carrera y plan'), { target: { value: '7' } })
    await lado.findByRole('option', { name: /^Robótica/ })
    fireEvent.change(lado.getByLabelText('Materia'), { target: { value: materia } })
  }
  fireEvent.click(screen.getByRole('button', { name: 'Son la misma' }))
  await screen.findByText('Quedaron juntas.')
  expect(enviado()?.cuerpo).toEqual({ materias: [3, 4] })
})

it('en Materias avisa cuántas faltan de revisar y dice en qué otro plan está', async () => {
  equivalentes = {
    por_revisar: [{ nombre: 'Física I', materias: [FISICA], propuestas: [], confirmadas: [] }],
    juntas: [[AQUI, ALLA]],
  }
  abrir('/materias')
  expect(await screen.findByRole('link', { name: 'Di si es la misma' })).toHaveAttribute(
    'href',
    '/equivalentes',
  )
  await screen.findByRole('option', { name: 'IMTC, plan A34' })
  fireEvent.change(screen.getByLabelText('Carrera y plan'), { target: { value: '7' } })
  expect(await screen.findByText('También en ISC, plan 966')).toBeInTheDocument()
})

it('quien solo mira ve lo que falta de revisar, sin botones', async () => {
  perfil = permisos(false)
  equivalentes = {
    por_revisar: [
      { nombre: 'Matemáticas', materias: [AQUI, ALLA], propuestas: [3, 30], confirmadas: [] },
    ],
    juntas: [[AQUI, FISICA]],
  }
  abrir('/equivalentes')
  expect(await screen.findByText(/IMTC, plan A34; ISC, plan 966/)).toBeInTheDocument()
  expect(screen.queryByRole('button')).toBeNull()
})

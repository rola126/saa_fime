import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { Carrera, GrupoDetalle, Materia, Perfil } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import Docentes from '../pages/Docentes'
import GruposEscolares from '../pages/GruposEscolares'
import Materias from '../pages/Materias'

let perfil: Partial<Perfil>
vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))

const permisos = (arma_horarios: boolean) =>
  ({ es_admin: false, permisos: { arma_horarios } }) as Partial<Perfil>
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
  clases: [{ materia: MATERIA, docente: null, docente_nombre: '' }],
}
const CLASE = { grupo: 5, grupo_texto: 'IMTC 1.º A', materia: 'Matemáticas', horas: 5 }
const DOCENTES = [
  { id: 1, nombre: 'ANA PRUEBA', horas: 5, clases: [CLASE] },
  { id: 2, nombre: 'BETO PRUEBA', horas: 0, clases: [] },
]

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
                ? [GRUPO]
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
        </Routes>
      </MemoryRouter>
    </Avisos>,
  )
}
const enviado = () => pedidas.find((p) => p.cuerpo)

beforeEach(() => {
  perfil = permisos(true)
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
  fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
  await screen.findByText('Se abrieron 2 grupos.')
  expect(enviado()?.cuerpo).toEqual({
    plan: '7',
    periodo: '2026-2',
    semestres: [{ semestre: 1, nombres: ['B', 'C'], optativas: [4] }],
  })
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
  expect(fila).toHaveTextContent('ANA PRUEBA5 hMatemáticas, IMTC 1.º A (5 h)')
  expect(screen.queryByText('BETO PRUEBA')).not.toBeInTheDocument()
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

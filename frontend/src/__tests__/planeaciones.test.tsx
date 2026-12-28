import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import type { AvanceDePlaneacion, Perfil, Planeacion } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import MiPlaneacion from '../pages/MiPlaneacion'
import MisPlaneaciones from '../pages/MisPlaneaciones'
import Planeaciones from '../pages/Planeaciones'

let perfil: Partial<Perfil>
vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))
vi.mock('../api/useSemestre', () => ({
  useSemestre: () => ({ periodo: '2027-1', semestres: [], elegir: vi.fn(), error: '' }),
}))
vi.mock('../components/ElegirSemestre', () => ({ default: () => null }))

const TODO = {
  tema: 'Límites',
  objetivo: 'Calcula límites',
  metodologia: 'Problemas',
  evaluacion: 'Ejercicios',
  recursos: 'Stewart',
}
const CALCULO: AvanceDePlaneacion = {
  materia: 7,
  nombre: 'Cálculo',
  grupos: ['IMTC 1.º A'],
  planeacion: null,
  carta: false,
  hechas: 0,
  total: 4,
  completa: false,
}
const FISICA = { ...CALCULO, materia: 8, nombre: 'Física', planeacion: 3, hechas: 1 }
const ANA = { id: 1, nombre: 'ANA PRUEBA', faltan: 2, atrasada: true, materias: [CALCULO, FISICA] }
const BETO = {
  id: 2,
  nombre: 'BETO PRUEBA',
  faltan: 0,
  atrasada: false,
  materias: [{ ...CALCULO, planeacion: 4, carta: true, hechas: 4, completa: true }],
}
const PLANEACION: Planeacion = {
  id: 3,
  nombre: 'Física',
  docente: 'ANA PRUEBA',
  periodo: '2027-1',
  periodo_texto: 'Enero – junio 2027',
  programas: ['Mecatrónica'],
  a_la_semana: 2,
  objetivo: '',
  metodologia: '',
  evaluacion: [{ que: 'Exámenes', porciento: 60 }],
  recursos: '',
  horas: [{ numero: 1, ...TODO }],
  carta: false,
  hechas: 1,
  total: 4,
  completa: false,
}

let respuestas: Record<string, unknown>
beforeEach(() => {
  perfil = { es_admin: true }
  respuestas = {
    '/docentes/planeaciones/?periodo=2027-1': {
      plazo: { hasta: '2027-01-15', semanas: 16 },
      docentes: [ANA, BETO],
    },
    '/docentes/mio/planeaciones/': {
      ...ANA,
      periodo: '2027-1',
      periodos: [{ clave: '2027-1', texto: 'Enero – junio 2027' }],
      hasta: '2027-01-15',
    },
    '/docentes/planeaciones/3/': PLANEACION,
  }
  vi.spyOn(api, 'get').mockImplementation((ruta) => Promise.resolve(respuestas[ruta]))
})
afterEach(() => vi.restoreAllMocks())

const abrir = (ruta: string) =>
  act(async () => {
    render(
      <Avisos>
        <MemoryRouter initialEntries={[ruta]}>
          <Routes>
            <Route path="planeaciones" element={<Planeaciones />} />
            <Route path="mis-planeaciones" element={<MisPlaneaciones />} />
            <Route path="mis-planeaciones/:id" element={<MiPlaneacion />} />
          </Routes>
        </MemoryRouter>
      </Avisos>,
    )
  })
const tocar = (nombre: string | RegExp) =>
  act(async () => fireEvent.click(screen.getByRole('button', { name: nombre })))
const escribir = (campo: string, value: string) =>
  fireEvent.change(screen.getByLabelText(campo), { target: { value } })

it('quien arma los horarios las pide y ve quién las debe', async () => {
  await abrir('/planeaciones')
  expect(screen.getByText(/Terminadas: 1 de 3\./)).toBeInTheDocument()
  expect(screen.getByText('Le faltan 2, con atraso')).toBeInTheDocument()
  await tocar('Les falta algo')
  expect(screen.queryByText('BETO PRUEBA')).toBeNull()
  // La que no ha empezado no tiene PDF.
  expect(screen.queryByRole('button', { name: 'Ver la planeación de Cálculo' })).toBeNull()
  expect(screen.getByLabelText('Ver la planeación de Física')).toBeInTheDocument()

  const guardar = vi.spyOn(api, 'post').mockResolvedValue({})
  await tocar('Cambiar el plazo')
  escribir('Semanas de clase', '15')
  await tocar('Guardar')
  expect(guardar).toHaveBeenCalledWith('/docentes/planeaciones/', {
    periodo: '2027-1',
    hasta: '2027-01-15',
    semanas: '15',
  })
})

it('quien solo consulta no cambia el plazo', async () => {
  perfil = { es_admin: false, permisos: { coordina_docentes: false } as Perfil['permisos'] }
  await abrir('/planeaciones')
  expect(screen.queryByRole('button', { name: 'Cambiar el plazo' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Ya no pedirlas' })).toBeNull()
})

it('el docente ve lo que le falta y empieza la de una materia', async () => {
  await abrir('/mis-planeaciones')
  expect(screen.getByText(/Te faltan 2\. Se pedían hasta el/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Física' })).toHaveAttribute(
    'href',
    '/mis-planeaciones/3',
  )
  const empezar = vi.spyOn(api, 'post').mockResolvedValue({ id: 3 })
  await tocar('Empezar la de Cálculo')
  expect(empezar).toHaveBeenCalledWith('/docentes/mio/planeaciones/', {
    periodo: '2027-1',
    materia: 7,
  })
  expect(await screen.findByRole('heading', { name: 'Física' })).toBeInTheDocument()
})

it('la carta se guarda sin los criterios vacíos y dice cuánto suman', async () => {
  await abrir('/mis-planeaciones/3')
  expect(screen.getByText(/Suman 60 %/)).toBeInTheDocument()
  escribir('Criterio 2', 'Tareas')
  escribir('Porcentaje del criterio 2', '40')
  expect(screen.getByText(/Suman 100 %/)).toBeInTheDocument()
  await tocar('Agregar otro')
  escribir('Objetivos de aprendizaje', 'Resolver')
  const guardar = vi.spyOn(api, 'patch').mockResolvedValue(PLANEACION)
  await tocar('Guardar la carta')
  expect(guardar).toHaveBeenCalledWith('/docentes/planeaciones/3/', {
    objetivo: 'Resolver',
    metodologia: '',
    recursos: '',
    evaluacion: [
      { que: 'Exámenes', porciento: '60' },
      { que: 'Tareas', porciento: '40' },
    ],
  })
})

it('planea hora por hora: copia la anterior, la cambia y sigue con la otra', async () => {
  await abrir('/mis-planeaciones/3')
  expect(screen.getByText('1 de 2 horas')).toBeInTheDocument()
  await tocar('Hora 2')
  const panel = () => within(screen.getByRole('dialog'))
  fireEvent.click(panel().getByRole('button', { name: 'Copiar lo de la hora 1' }))
  escribir('Tema y subtemas', 'Continuidad')

  // Lo escrito no se pierde por tocar fuera sin querer.
  const pregunta = vi.spyOn(window, 'confirm').mockReturnValue(false)
  fireEvent.click(panel().getByRole('button', { name: 'Cancelar' }))
  expect(pregunta).toHaveBeenCalled()

  const segunda = { ...TODO, tema: 'Continuidad', numero: 2 }
  const guardar = vi
    .spyOn(api, 'post')
    .mockResolvedValue({ ...PLANEACION, horas: [...PLANEACION.horas, segunda], hechas: 2 })
  await tocar('Guardar y seguir')
  expect(guardar).toHaveBeenCalledWith('/docentes/planeaciones/3/hora/', segunda)
  expect(screen.getByRole('dialog', { name: 'Hora 3 de 4' })).toBeInTheDocument()
  expect(screen.getByText('2 de 2 horas')).toBeInTheDocument()
})

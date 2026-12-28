import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { EncuestaDeAlumno, EncuestaDeMaterias as Datos, Perfil } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import MateriasConCosto from '../components/MateriasConCosto'
import EncuestaDeMaterias from '../pages/EncuestaDeMaterias'
import { comoCampo } from '../utils/fecha'

let perfil: Partial<Perfil>
vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))
beforeEach(() => {
  perfil = { es_admin: false, permisos: { arma_horarios: true } } as Partial<Perfil>
})
afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

const SEMESTRES = [
  { clave: '2027-2', texto: 'Agosto – diciembre 2027', grupos: 0 },
  { clave: '2027-1', texto: 'Enero – junio 2027', grupos: 3 },
]
const SIN_ABRIR: Datos = {
  conceptos: [{ id: 7, nombre: 'Materia intrasemestral', precio: '800.00' }],
  encuesta: null,
  materias: [],
}
const ABIERTA: Datos = {
  ...SIN_ABRIR,
  encuesta: {
    nombre: 'Materias intrasemestrales, enero – junio 2027',
    hasta: comoCampo(),
    concepto: 7,
    contestaron: 2,
  },
  materias: [
    {
      id: 1,
      nombre: 'Física',
      planes: ['IMTC, plan A34, 1.º semestre', 'ISC, plan 966, 2.º semestre'],
      alumnos: 2,
      se_abre: false,
    },
    { id: 2, nombre: 'Química', planes: ['IB, plan 5, 1.º semestre'], alumnos: 0, se_abre: false },
  ],
}
const DE_ALUMNO: EncuestaDeAlumno = {
  id: 4,
  titulo: 'Materias intrasemestrales, enero – junio 2027',
  hasta: '2027-02-12',
  abierta: true,
  precio: '800.00',
  materias: [
    { id: 1, nombre: 'Física', semestre: 1, optativa: false, se_abre: true },
    { id: 2, nombre: 'Robótica', semestre: 8, optativa: true, se_abre: false },
  ],
  marcadas: [1],
}

/** La que se guarda es la que contesta; anota lo que se mandó. */
function servidor(datos: Datos) {
  const mandadas: { ruta: string; cuerpo: unknown }[] = []
  const pedidas: string[] = []
  vi.spyOn(globalThis, 'fetch').mockImplementation((url, init) => {
    const ruta = String(url)
    pedidas.push(ruta)
    if (init?.method === 'POST') {
      mandadas.push({ ruta, cuerpo: JSON.parse(init.body as string) })
      const se_abre = ruta.includes('se-abre')
      datos = { ...ABIERTA, materias: ABIERTA.materias.map((m) => ({ ...m, se_abre })) }
    }
    const cuerpo = ruta.includes('/periodos/')
      ? SEMESTRES
      : ruta.includes('/alumnos/')
        ? [{ matricula: '25059812', nombre: 'ANA PEÑA', carrera: 'Mecatrónica', semestre: 3 }]
        : datos
    return Promise.resolve(new Response(JSON.stringify(cuerpo)))
  })
  return { mandadas, pedidas }
}

const abrir = () =>
  render(
    <MemoryRouter>
      <Avisos>
        <EncuestaDeMaterias />
      </Avisos>
    </MemoryRouter>,
  )

it('se abre con su último día y su precio, y las intersemestrales van aparte', async () => {
  const { mandadas, pedidas } = servidor(SIN_ABRIR)
  abrir()
  fireEvent.click(await screen.findByRole('button', { name: 'Abrir la encuesta' }))
  fireEvent.change(screen.getByLabelText('Último día para contestar'), {
    target: { value: '2027-02-12' },
  })
  fireEvent.change(screen.getByLabelText('Con qué se cobra cada materia'), {
    target: { value: '7' },
  })
  fireEvent.click(screen.getByRole('button', { name: 'Abrirla a los alumnos' }))
  expect(await screen.findByText(/Cada materia cuesta \$800\.00/)).toBeVisible()
  expect(mandadas[0].cuerpo).toEqual({
    periodo: '2027-1',
    tipo: 'intrasemestral',
    hasta: '2027-02-12',
    concepto: 7,
  })
  fireEvent.change(screen.getByLabelText('Cuáles'), { target: { value: 'intersemestral' } })
  await waitFor(() => expect(pedidas.at(-1)).toContain('periodo=2027-1&tipo=intersemestral'))
  fireEvent.change(screen.getByLabelText('Semestre'), { target: { value: '2027-2' } })
  await waitFor(() => expect(pedidas.at(-1)).toContain('periodo=2027-2&tipo=intersemestral'))
})

it('dice cuántos y quiénes, y cuál es seguro que se abre', async () => {
  const { mandadas } = servidor(ABIERTA)
  abrir()
  fireEvent.click(await screen.findByRole('button', { name: 'Ver quiénes llevarían Física' }))
  const panel = screen.getByRole('dialog', { name: 'Llevarían Física' })
  expect(await within(panel).findByText('ANA PEÑA')).toBeVisible()
  fireEvent.click(within(panel).getByRole('button', { name: 'Cerrar panel' }))
  // La que nadie ha pedido sale al buscarla.
  expect(screen.queryByText('Química')).not.toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('Buscar materias'), { target: { value: 'quimica' } })
  fireEvent.click(screen.getByLabelText('Ya es seguro que se abre'))
  expect(await screen.findByText('Los alumnos ya ven que se abre Química.')).toBeVisible()
  expect(mandadas[0].cuerpo).toMatchObject({ materia: 2, se_abre: true })
  expect(screen.getByLabelText('Ya es seguro que se abre')).toBeChecked()
})

it('quien solo ve los horarios no la cambia', async () => {
  perfil = { es_admin: false, permisos: { ve_horarios: true } } as Partial<Perfil>
  servidor(ABIERTA)
  abrir()
  expect(await screen.findByText('Física')).toBeVisible()
  expect(screen.queryByRole('checkbox')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /encuesta/ })).not.toBeInTheDocument()
})

it('el alumno ve el precio, elige y guarda', async () => {
  const { mandadas } = servidor(SIN_ABRIR)
  const onCambio = vi.fn()
  render(<MateriasConCosto de={DE_ALUMNO} onCambio={onCambio} onSalir={vi.fn()} />)
  expect(screen.getByText('Tienen costo: $800.00 cada una.')).toBeVisible()
  expect(screen.getByRole('heading', { name: 'Ya es seguro que se abren' })).toBeVisible()
  expect(screen.getByRole('checkbox', { name: 'Física' })).toBeChecked()
  fireEvent.click(screen.getByLabelText('Robótica (optativa)'))
  fireEvent.click(screen.getByLabelText('Física'))
  fireEvent.click(screen.getByRole('button', { name: 'Guardar lo que elegí' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Listo, ya quedó anotado.')
  expect(mandadas[0].cuerpo).toEqual({ encuesta: 4, materias: [2] })
  expect(onCambio).toHaveBeenCalled()
})

it('ya cerrada solo dice las que se abren', () => {
  const cerrada = { ...DE_ALUMNO, abierta: false, precio: null }
  render(<MateriasConCosto de={cerrada} onCambio={vi.fn()} onSalir={vi.fn()} />)
  expect(screen.getByText('Tienen costo; la Facultad te dirá cuánto.')).toBeVisible()
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
})

it('sin materias de su carrera le dice a dónde ir', () => {
  render(
    <MateriasConCosto
      de={{ ...DE_ALUMNO, materias: [], marcadas: [] }}
      onCambio={vi.fn()}
      onSalir={vi.fn()}
    />,
  )
  expect(screen.getByText(/revisen tu carrera y tu plan/)).toBeVisible()
})

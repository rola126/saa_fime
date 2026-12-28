import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type {
  EncuestaDeAlumno,
  EncuestaDeMaterias as Datos,
  LugarEnMateria,
  Perfil,
} from '../api/types'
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
    apuntarse_hasta: '2027-03-05',
    concepto: 7,
    contestaron: 2,
  },
  materias: [
    {
      id: 1,
      nombre: 'Física',
      planes: ['IMTC, plan A34, 1.º semestre', 'ISC, plan 966, 2.º semestre'],
      alumnos: 2,
      apuntados: 2,
      pagados: 1,
      se_abre: true,
    },
    {
      id: 2,
      nombre: 'Química',
      planes: ['IB, plan 5, 1.º semestre'],
      alumnos: 0,
      apuntados: 0,
      pagados: 0,
      se_abre: false,
    },
  ],
}
const DE_ALUMNO: EncuestaDeAlumno = {
  id: 4,
  titulo: 'Materias intrasemestrales, enero – junio 2027',
  hasta: '2027-02-12',
  abierta: true,
  precio: '800.00',
  puede_apuntarse: true,
  apuntarse_hasta: '2027-03-05',
  materias: [
    {
      id: 1,
      nombre: 'Física',
      semestre: 1,
      optativa: false,
      se_abre: true,
      marcada: true,
      situacion: '',
    },
    {
      id: 2,
      nombre: 'Robótica',
      semestre: 8,
      optativa: true,
      se_abre: false,
      marcada: false,
      situacion: '',
    },
  ],
}
/** La de Física, según cómo va su lugar. */
const CON_LUGAR = (situacion: LugarEnMateria): EncuestaDeAlumno => ({
  ...DE_ALUMNO,
  materias: [{ ...DE_ALUMNO.materias[0], situacion }, DE_ALUMNO.materias[1]],
})

function verAlumno(de: EncuestaDeAlumno, cuotas: string[] = []) {
  const onCambio = vi.fn()
  const onPagar = vi.fn()
  render(
    <MateriasConCosto
      de={de}
      cuotas={cuotas}
      onPagar={onPagar}
      onCambio={onCambio}
      onSalir={vi.fn()}
    />,
  )
  return { onCambio, onPagar }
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
        ? [
            {
              matricula: '25059812',
              nombre: 'ANA PEÑA',
              carrera: 'Mecatrónica',
              semestre: 3,
              situacion: 'por_pagar',
            },
          ]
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
  fireEvent.change(screen.getByLabelText('Último día para apuntarse'), {
    target: { value: '2027-03-05' },
  })
  fireEvent.click(screen.getByRole('button', { name: 'Abrirla a los alumnos' }))
  expect(await screen.findByText(/Cada materia cuesta \$800\.00/)).toBeVisible()
  expect(mandadas[0].cuerpo).toEqual({
    periodo: '2027-1',
    tipo: 'intrasemestral',
    hasta: '2027-02-12',
    apuntarse_hasta: '2027-03-05',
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
  expect(screen.getByText('Apuntados: 2. Con su lugar seguro: 1.')).toBeVisible()
  const panel = screen.getByRole('dialog', { name: 'Llevarían Física' })
  expect(await within(panel).findByText('ANA PEÑA')).toBeVisible()
  expect(within(panel).getByText('Se apuntó, falta que pague')).toBeVisible()
  fireEvent.click(within(panel).getByRole('button', { name: 'Cerrar panel' }))
  // La que nadie ha pedido sale al buscarla.
  expect(screen.queryByText('Química')).not.toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('Buscar materias'), { target: { value: 'quimica' } })
  fireEvent.click(screen.getByLabelText('Ya es seguro que se abre'))
  expect(await screen.findByText('Los alumnos ya ven que se abre Química.')).toBeVisible()
  expect(mandadas[0].cuerpo).toMatchObject({ materia: 2, se_abre: true })
  expect(screen.getByLabelText('Ya es seguro que se abre')).toBeChecked()
})

it('quita a quienes no pagaron, y pregunta antes de decir que ya no se abre', async () => {
  const { mandadas } = servidor(ABIERTA)
  const confirmar = vi.spyOn(window, 'confirm').mockReturnValue(false)
  abrir()
  fireEvent.click(await screen.findByLabelText('Ya es seguro que se abre'))
  expect(confirmar).toHaveBeenCalledWith(expect.stringContaining('se les quita el cobro'))
  expect(mandadas).toEqual([])
  confirmar.mockReturnValue(true)
  fireEvent.click(screen.getByRole('button', { name: 'Ver quiénes llevarían Física' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Quitar a quienes no pagaron' }))
  expect(await screen.findByText('Se quitó a quienes no la pagaron.')).toBeVisible()
  expect(mandadas[0]).toEqual({
    ruta: expect.stringContaining('/horarios/encuesta/sin-pagar/'),
    cuerpo: { periodo: '2027-1', tipo: 'intrasemestral', materia: 1 },
  })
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
  const { onCambio } = verAlumno(DE_ALUMNO)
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
  verAlumno({ ...DE_ALUMNO, abierta: false, precio: null, puede_apuntarse: false })
  expect(screen.getByText('Tienen costo; la Facultad te dirá cuánto.')).toBeVisible()
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
})

it('sin materias de su carrera le dice a dónde ir', () => {
  verAlumno({ ...DE_ALUMNO, materias: [] })
  expect(screen.getByText(/revisen tu carrera y tu plan/)).toBeVisible()
})

it('se apunta a la que se abre, la va a pagar o se quita', async () => {
  const { mandadas } = servidor(SIN_ABRIR)
  const { onCambio } = verAlumno(DE_ALUMNO)
  expect(screen.getByText(/Puedes apuntarte hasta el 5 /)).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Apuntarme a Robótica' })).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Apuntarme a Física' }))
  await waitFor(() => expect(onCambio).toHaveBeenCalled())
  expect(mandadas[0]).toEqual({
    ruta: expect.stringContaining('/portal/encuesta/apuntarse/'),
    cuerpo: { encuesta: 4, materia: 1, va: true },
  })
  cleanup()
  const { onPagar } = verAlumno(CON_LUGAR('por_pagar'))
  expect(screen.getByRole('checkbox', { name: 'Física' })).toBeDisabled()
  fireEvent.click(screen.getByRole('button', { name: 'Ir a pagarla' }))
  expect(onPagar).toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'Ya no llevar Física' }))
  await waitFor(() => expect(mandadas).toHaveLength(2))
  expect(mandadas[1].cuerpo).toEqual({ encuesta: 4, materia: 1, va: false })
})

it('con su ficha ya no se quita, y quien debe la cuota no se apunta', () => {
  verAlumno(CON_LUGAR('en_ficha'))
  expect(screen.getByRole('button', { name: 'Ir a pagarla' })).toBeVisible()
  expect(screen.queryByRole('button', { name: /Ya no llevar/ })).not.toBeInTheDocument()
  cleanup()
  verAlumno(CON_LUGAR('pagada'))
  expect(screen.getByText('Listo: tu lugar es seguro.')).toBeVisible()
  expect(screen.queryByRole('button', { name: /Física|pagarla/ })).not.toBeInTheDocument()
  cleanup()
  verAlumno(DE_ALUMNO, ['Cuota interna, enero – junio 2027'])
  expect(screen.getByText(/primero paga lo que debes: Cuota interna/)).toBeVisible()
  expect(screen.queryByRole('button', { name: /Apuntarme/ })).not.toBeInTheDocument()
})

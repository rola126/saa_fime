import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import type { Academia, AcademiasDeSemestre, Perfil, ReunionDeAcademia } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import Academias from '../pages/Academias'

let perfil: Partial<Perfil>
vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))

const REUNION: ReunionDeAcademia = {
  id: 9,
  academia: 'Ciencias Básicas',
  fecha: '2027-03-02',
  desde: '12:00',
  hasta: '13:00',
  lugar: 'Aula 3',
  asunto: 'Revisar las cartas descriptivas',
  cancelada: false,
  folio: '',
  acuerdos: '',
  voy: null,
  personas: [
    { id: 1, nombre: 'ANA PRUEBA', va: true, fue: false },
    { id: 2, nombre: 'BETO PRUEBA', va: null, fue: false },
  ],
  avisos: ['BETO PRUEBA da clase a esa hora.'],
}
const ACADEMIA: Academia = {
  id: 4,
  nombre: 'Ciencias Básicas',
  coordina: 1,
  coordina_nombre: 'ANA PRUEBA',
  miembros: REUNION.personas.map(({ id, nombre }) => ({ id, nombre })),
  convoca: true,
  reuniones: [REUNION],
}

const DATOS: AcademiasDeSemestre = {
  periodo: '2027-1',
  periodos: [
    { clave: '2027-2', texto: 'Agosto – diciembre 2027' },
    { clave: '2027-1', texto: 'Enero – junio 2027' },
  ],
  termino: false,
  por_traer: { de: '', nombres: [] },
  academias: [ACADEMIA],
}

let respuestas: Record<string, unknown>
let mandar: ReturnType<typeof vi.spyOn>
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: new Date('2027-03-01T12:00') })
  perfil = { es_admin: false }
  respuestas = {
    '/horarios/academias/': DATOS,
    '/horarios/mio/reuniones/': [REUNION],
    '/horarios/docentes/': [...ACADEMIA.miembros, { id: 3, nombre: 'CARO PRUEBA' }],
  }
  vi.spyOn(api, 'get').mockImplementation((ruta) => Promise.resolve(respuestas[ruta] as never))
  mandar = vi.spyOn(api, 'post').mockResolvedValue({} as never)
})
afterEach(() => {
  vi.restoreAllMocks()
  vi.useRealTimers()
})

const abrir = () =>
  act(async () => {
    render(
      <MemoryRouter>
        <Avisos>
          <Academias />
        </Avisos>
      </MemoryRouter>,
    )
  })
const pulsar = (nombre: string | RegExp) =>
  act(async () => {
    fireEvent.click(screen.getByRole('button', { name: nombre }))
  })
const con = (cambio: Partial<ReunionDeAcademia>, de: Partial<Academia> = {}) => {
  const reunion = { ...REUNION, ...cambio }
  const academias = [{ ...ACADEMIA, ...de, reuniones: [reunion] }]
  respuestas['/horarios/academias/'] = { ...DATOS, academias }
  respuestas['/horarios/mio/reuniones/'] = [reunion]
}

it('cada docente dice si va, y sin coordinarla no convoca ni pasa lista', async () => {
  con({ avisos: [] }, { convoca: false })
  await abrir()
  await pulsar('No puedo')
  expect(mandar).toHaveBeenCalledWith('/horarios/reuniones/9/contestar/', { va: false })
  expect(
    screen.queryByRole('button', { name: /Convocar|Cambiar|Pasar lista|Cancelar|Agregar/ }),
  ).toBeNull()
})

it('quien coordina ve quién va y quién da clase, y convoca', async () => {
  await abrir()
  expect(screen.getByText('Van 1 de 2')).toBeTruthy()
  expect(screen.getByText('BETO PRUEBA da clase a esa hora.')).toBeTruthy()
  expect(screen.getByText('BETO PRUEBA: no ha contestado')).toBeTruthy()
  const whatsapp = screen.getByText('Avisar por WhatsApp').getAttribute('href') ?? ''
  expect(decodeURIComponent(whatsapp)).toContain(
    'martes, 2 de marzo de 2027, 12:00 a 13:00, Aula 3',
  )
  expect(screen.queryByRole('button', { name: 'Pasar lista' })).toBeNull() // es mañana

  await pulsar('Convocar a Ciencias Básicas')
  const forma = within(screen.getByRole('dialog'))
  const datos = {
    Día: '2027-03-09',
    Empieza: '10:00',
    Termina: '11:00',
    Dónde: 'Aula 1',
    'Qué se va a tratar': 'Avance',
  }
  for (const [campo, value] of Object.entries(datos)) {
    fireEvent.change(forma.getByLabelText(campo), { target: { value } })
  }
  await act(async () => {
    fireEvent.submit(screen.getByRole('form'))
  })
  expect(mandar).toHaveBeenCalledWith('/horarios/academias/4/reuniones/', {
    fecha: '2027-03-09',
    desde: '10:00',
    hasta: '11:00',
    lugar: 'Aula 1',
    asunto: 'Avance',
  })
})

it('la lista empieza con los que dijeron que iban', async () => {
  con({ fecha: '2027-03-01' })
  await abrir()
  await pulsar('Pasar lista')
  const forma = within(screen.getByRole('dialog'))
  expect((forma.getByLabelText('ANA PRUEBA') as HTMLInputElement).checked).toBe(true)
  fireEvent.click(forma.getByLabelText('BETO PRUEBA'))
  fireEvent.change(forma.getByLabelText('Qué se trató y qué se acordó'), {
    target: { value: 'Mismo formato' },
  })
  await act(async () => {
    fireEvent.submit(screen.getByRole('form'))
  })
  expect(mandar).toHaveBeenCalledWith('/horarios/reuniones/9/lista/', {
    fueron: [1, 2],
    acuerdos: 'Mismo formato',
  })
})

it('con su minuta ya no se contesta ni se cancela', async () => {
  con({
    fecha: '2027-03-01',
    folio: 'MIN-0001/2027',
    acuerdos: 'Mismo formato',
    personas: [{ ...REUNION.personas[0], fue: true }, REUNION.personas[1]],
  })
  await abrir()
  expect(screen.getByText('Fueron 1 de 2')).toBeTruthy()
  expect(screen.getByText('BETO PRUEBA: no fue')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Ver minuta MIN-0001/2027' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: /Sí voy|Cancelar la reunión/ })).toBeNull()
})

it('quien arma los horarios agrega una academia con su gente', async () => {
  perfil = { es_admin: true }
  await abrir()
  await pulsar('Agregar academia')
  const forma = within(screen.getByRole('dialog'))
  fireEvent.change(forma.getByLabelText('Nombre'), { target: { value: 'Control' } })
  fireEvent.change(forma.getByLabelText('Quién la coordina'), { target: { value: '3' } })
  fireEvent.click(forma.getByRole('checkbox', { name: 'BETO PRUEBA' }))
  await act(async () => {
    fireEvent.submit(screen.getByRole('form'))
  })
  expect(mandar).toHaveBeenCalledWith('/horarios/academias/', {
    nombre: 'Control',
    coordina: 3,
    miembros: [2],
    periodo: '2027-1',
  })
})

it('en el semestre nuevo se traen las del anterior con su gente', async () => {
  perfil = { es_admin: true }
  respuestas['/horarios/academias/?periodo=2027-2'] = {
    ...DATOS,
    periodo: '2027-2',
    por_traer: { de: 'Enero – junio 2027', nombres: ['Ciencias Básicas'] },
    academias: [],
  }
  await abrir()
  expect(screen.queryByRole('button', { name: /Traer/ })).toBeNull()
  await act(async () => {
    fireEvent.change(screen.getByLabelText('Semestre'), { target: { value: '2027-2' } })
  })
  await pulsar('Traer las del semestre anterior')
  expect(mandar).toHaveBeenCalledWith('/horarios/academias/traer/', { periodo: '2027-2' })
})

it('en un semestre que ya terminó no se convoca', async () => {
  respuestas['/horarios/academias/'] = { ...DATOS, termino: true }
  await abrir()
  expect(screen.queryByRole('button', { name: /Convocar/ })).toBeNull()
})

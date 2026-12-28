import { act, fireEvent, render, screen, within } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { ApiError, api } from '../api/client'
import type { ClaseConAsistencia, Justificacion, MiAsistencia as Mia } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import Asistencia from '../pages/Asistencia'
import Checador from '../pages/Checador'
import Checadores from '../pages/Checadores'
import Checar from '../pages/Checar'
import MiAsistencia from '../pages/MiAsistencia'

const CLASE: ClaseConAsistencia = {
  docente: 7,
  docente_nombre: 'ANA PRUEBA',
  fecha: '2027-02-08',
  inicio: '07:00',
  fin: '08:40',
  materia: 'Cálculo',
  grupos: 'IMTC 1.º A',
  salon: 'Aula 1',
  estado: 'sin_registro',
  minutos: 0,
  registro: null,
  justificacion: '',
  por_revisar: false,
}
const TARDE: ClaseConAsistencia = {
  ...CLASE,
  docente: 8,
  docente_nombre: 'BETO PRUEBA',
  estado: 'tarde',
  minutos: 12,
  registro: { id: 3, hora: '07:12', origen: 'celular', origen_texto: 'Con su celular' },
}
const PEDIDA: Justificacion = {
  id: 5,
  docente: 7,
  docente_nombre: 'ANA PRUEBA',
  desde: '2027-02-08',
  hasta: '2027-02-09',
  motivo: 'comision',
  motivo_texto: 'Comisión de la Facultad',
  nota: 'Visita',
  estado: 'pendiente',
  respuesta: '',
}
const MIA: Mia = {
  id: 7,
  con_celular: true,
  celular: false,
  es_este: false,
  periodo: '2027-1',
  periodos: [{ clave: '2027-1', texto: 'Enero – junio 2027' }],
  cuenta: { clases: 4, a_tiempo: 2, tarde: 1, sin_registro: 1, justificada: 0 },
  hoy: [],
  por_justificar: [CLASE],
  justificaciones: [],
}

let respuestas: Record<string, unknown>
let mandar: ReturnType<typeof vi.spyOn>
let publico: ReturnType<typeof vi.spyOn>
beforeEach(() => {
  vi.useFakeTimers({ now: new Date('2027-02-08T12:00') })
  respuestas = {
    '/horarios/asistencia/?fecha=2027-02-08': {
      fecha: '2027-02-08',
      hay_curso: true,
      inhabil: false,
      callados: [],
      clases: [CLASE, TARDE],
      por_revisar: [PEDIDA],
    },
    '/horarios/mio/asistencia/': MIA,
    '/horarios/checadores/': [],
  }
  vi.spyOn(api, 'get').mockImplementation((ruta) => Promise.resolve(respuestas[ruta] as never))
  mandar = vi.spyOn(api, 'post').mockResolvedValue(undefined as never)
  publico = vi.spyOn(api, 'publico')
})
afterEach(() => {
  vi.restoreAllMocks()
  vi.useRealTimers()
  window.history.replaceState(null, '', '/')
})

const Donde = () => <output>{useLocation().pathname + useLocation().hash}</output>
const abrir = (pagina: ReactElement, ruta = '/') =>
  act(async () => {
    render(
      <MemoryRouter initialEntries={[ruta]}>
        <Avisos>
          <Routes>
            <Route path="*" element={pagina} />
          </Routes>
          <Donde />
        </Avisos>
      </MemoryRouter>,
    )
  })
const pulsar = (nombre: string | RegExp) =>
  act(async () => {
    fireEvent.click(screen.getByRole('button', { name: nombre }))
  })
const escribir = (etiqueta: string | RegExp, value: string) =>
  fireEvent.change(screen.getByLabelText(etiqueta), { target: { value } })

it('dice qué clases no tienen registro y cuánto tarde, y se filtran', async () => {
  await abrir(<Asistencia />)
  expect(screen.getByText('Tarde, 12 min')).toBeInTheDocument()
  expect(screen.getByText('Llegó a las 07:12. Con su celular.')).toBeInTheDocument()
  await pulsar('Sin registro (1)')
  expect(screen.queryByText('BETO PRUEBA')).not.toBeInTheDocument()
  expect(screen.getByText('07:00 a 08:40 · Cálculo · IMTC 1.º A · Aula 1')).toBeInTheDocument()
})

it('se anota que sí dio la clase', async () => {
  await abrir(<Asistencia />)
  await pulsar('ANA PRUEBA sí dio la de las 07:00')
  expect(mandar).toHaveBeenCalledWith('/horarios/asistencia/', {
    docente: 7,
    fecha: '2027-02-08',
    inicio: '07:00',
  })
})

it('para no aceptar una justificación se dice por qué', async () => {
  await abrir(<Asistencia />)
  await pulsar('No aceptar la de ANA PRUEBA')
  escribir('Por qué no', 'No hubo visita.')
  await pulsar('No aceptar')
  expect(mandar).toHaveBeenCalledWith('/horarios/justificaciones/5/resolver/', {
    acepta: false,
    respuesta: 'No hubo visita.',
  })
})

it('quien la lleva justifica a un docente', async () => {
  await abrir(<Asistencia />)
  await pulsar('Justificar a ANA PRUEBA, 07:00')
  escribir('Motivo', 'permiso')
  const panel = within(screen.getByRole('dialog'))
  await act(async () => {
    fireEvent.click(panel.getByRole('button', { name: 'Justificar' }))
  })
  expect(mandar).toHaveBeenCalledWith('/horarios/justificaciones/', {
    docente: 7,
    desde: '2027-02-08',
    hasta: '2027-02-08',
    motivo: 'permiso',
    nota: '',
  })
})

it('sin días de clase dice qué falta', async () => {
  respuestas['/horarios/asistencia/?fecha=2027-02-08'] = {
    fecha: '2027-02-08',
    hay_curso: false,
    inhabil: false,
    callados: [],
    clases: [],
    por_revisar: [],
  }
  await abrir(<Asistencia />)
  expect(screen.getByText(/en «Días de clase» di cuándo empiezan/)).toBeInTheDocument()
})

it('el docente enlaza su celular y justifica una clase', async () => {
  await abrir(<MiAsistencia />)
  expect(screen.getByText(/^De 4 clases: 2 a tiempo, 1 tarde/)).toBeInTheDocument()
  await pulsar('Usar este celular')
  expect(mandar).toHaveBeenCalledWith('/horarios/mio/celular/', {})
  await pulsar(/^Justificar Cálculo del 8 feb/)
  escribir('Motivo', 'olvido')
  await pulsar('Mandar a revisión')
  expect(mandar).toHaveBeenLastCalledWith('/horarios/mio/justificaciones/', {
    desde: '2027-02-08',
    hasta: '2027-02-08',
    motivo: 'olvido',
    nota: '',
  })
})

it('si ya tenía otro celular, avisa que deja de servir', async () => {
  respuestas['/horarios/mio/asistencia/'] = { ...MIA, celular: true }
  const confirmar = vi.spyOn(window, 'confirm').mockReturnValue(false)
  await abrir(<MiAsistencia />)
  await pulsar('Usar este celular')
  expect(confirmar).toHaveBeenCalled()
  expect(mandar).not.toHaveBeenCalled()
})

it('al escanear queda registrado, y el código se quita de la dirección', async () => {
  publico.mockResolvedValue({
    nombre: 'ANA PRUEBA',
    hora: '06:58',
    clases: [{ ...CLASE, estado: 'a_tiempo' }],
  })
  await abrir(<Checar />, '/checar#7:abc')
  expect(publico).toHaveBeenCalledExactlyOnceWith('/horarios/checar/', { codigo: '7:abc' })
  expect(screen.getByRole('heading', { name: 'Llegaste a las 06:58' })).toBeInTheDocument()
  expect(screen.getByText('A tiempo')).toBeInTheDocument()
  expect(screen.getByText('/checar')).toBeInTheDocument()
})

it('con un celular sin enlazar dice qué hacer', async () => {
  publico.mockRejectedValue(new ApiError(404, {}))
  await abrir(<Checar />, '/checar#x')
  expect(screen.getByRole('link', { name: 'Enlazarlo' })).toHaveAttribute('href', '/mi-asistencia')
})

it('un código vencido no se da por registrado', async () => {
  publico.mockRejectedValue(new ApiError(400, { non_field_errors: ['Ese código ya venció.'] }))
  await abrir(<Checar />, '/checar#x')
  expect(screen.getByRole('alert')).toHaveTextContent('Ese código ya venció.')
})

it('la pantalla cambia de código, y sin conexión no deja uno viejo', async () => {
  window.history.replaceState(null, '', '/checador#llave')
  const p = { nombre: 'Entrada', qr: ['10', '01'], cambia: 15, hora: '06:50' }
  publico.mockResolvedValueOnce(p).mockResolvedValueOnce({ ...p, hora: '06:51' })
  publico.mockRejectedValueOnce(new TypeError('sin red'))
  await abrir(<Checador />)
  expect(publico).toHaveBeenLastCalledWith('/horarios/checar/codigo/', { clave: 'llave' })
  expect(window.location.hash).toBe('')
  expect(screen.getByRole('img', { name: /registrar tu llegada/ })).toBeInTheDocument()
  await act(() => vi.advanceTimersByTimeAsync(15_000))
  expect(publico).toHaveBeenLastCalledWith('/horarios/checar/codigo/', {})
  expect(screen.getByRole('heading', { name: '06:51' })).toBeInTheDocument()
  await act(() => vi.advanceTimersByTimeAsync(15_000))
  expect(screen.queryByRole('img', { name: /registrar tu llegada/ })).not.toBeInTheDocument()
  expect(screen.getByText(/^Sin conexión/)).toBeInTheDocument()
})

it('sin tabletas no se le pide enlazar su celular', async () => {
  respuestas['/horarios/mio/asistencia/'] = { ...MIA, con_celular: false }
  await abrir(<MiAsistencia />)
  expect(screen.getByText(/^Regístrate en el checador al llegar/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Usar este celular' })).not.toBeInTheDocument()
})

it('avisa si un checador dejó de responder', async () => {
  respuestas['/horarios/asistencia/?fecha=2027-02-08'] = {
    ...(respuestas['/horarios/asistencia/?fecha=2027-02-08'] as object),
    callados: [{ nombre: 'Entrada', visto: '2027-02-08T08:10:00' }],
  }
  await abrir(<Asistencia />)
  expect(screen.getByText(/^El checador «Entrada» no responde desde/)).toBeInTheDocument()
})

it('el checador físico se agrega con su serie, y dice qué hay que corregir', async () => {
  const c = { id: 1, nombre: 'Entrada', serie: 'CKJF201260001', visto: null, enlace: '' }
  respuestas['/horarios/checadores/'] = [
    { ...c, conectado: false, desconocidos: [], adelantado: false },
    {
      ...{ ...c, id: 2, nombre: 'Taller', serie: 'CKJF201260002' },
      ...{ visto: '2027-02-08T08:10:00', conectado: false },
      ...{ desconocidos: ['99', '120'], adelantado: true },
    },
  ]
  mandar.mockResolvedValue(c as never)
  await abrir(<Checadores />)
  escribir('Dónde va a estar', 'Entrada')
  escribir(/^Número de serie/, ' CKJF201260001 ')
  await pulsar('Agregar checador')
  expect(mandar).toHaveBeenCalledWith('/horarios/checadores/', {
    nombre: 'Entrada',
    serie: 'CKJF201260001',
  })
  expect(screen.getByText('Todavía no se conecta')).toBeInTheDocument()
  expect(screen.getByText('No responde')).toBeInTheDocument()
  expect(screen.getByText(/^Serie CKJF201260002. Última vez: 8 feb 2027/)).toBeInTheDocument()
  expect(screen.getByText(/no son el expediente de nadie: 99, 120\./)).toBeInTheDocument()
  expect(screen.getByText(/^Su hora está adelantada/)).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: 'Abrirlo aquí' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /^Otro enlace/ })).not.toBeInTheDocument()
})

it('el enlace de una tableta se da al agregarla', async () => {
  mandar.mockResolvedValue({ id: 1, nombre: 'Entrada', visto: null, enlace: 'llave' } as never)
  await abrir(<Checadores />)
  escribir('Dónde va a estar', 'Entrada')
  await pulsar('Agregar checador')
  expect(mandar).toHaveBeenCalledWith('/horarios/checadores/', { nombre: 'Entrada', serie: '' })
  expect(screen.getByRole('link', { name: 'Abrirlo aquí' })).toHaveAttribute(
    'href',
    `${window.location.origin}/checador#llave`,
  )
})

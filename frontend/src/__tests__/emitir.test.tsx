import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { Link, MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Emitir from '../pages/Emitir'

const sesion = vi.hoisted(() => ({ perfil: { username: 'sec1', es_admin: false, modulos: [] } }))
vi.mock('../auth/AuthContext', () => ({ useAuth: () => sesion }))

const tipos = [
  { id: 1, clave: '01', nombre: 'Constancia de Estudios', lleva_pago: true, campos: [] },
  {
    id: 2,
    clave: '02',
    nombre: 'Constancia de Terminación de Estudios',
    lleva_pago: true,
    campos: [],
  },
  { id: 3, clave: '04', nombre: 'Justificante de Faltas', lleva_pago: false, campos: [] },
]

const carreras = [
  {
    id: 1,
    nombre: 'Ingeniería Mecánica Eléctrica',
    siglas: 'IME',
    activa: true,
    planes: [{ clave: '966', duracion_semestres: 9, activo: true }],
  },
]

function json(cuerpo: unknown): Response {
  return new Response(JSON.stringify(cuerpo), { status: 200 })
}

function simular() {
  return vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
    const url = String(entrada)
    if (url.includes('/tipos/')) return Promise.resolve(json(tipos))
    if (url.includes('/carreras/')) return Promise.resolve(json(carreras))
    if (init?.method === 'POST') return Promise.resolve(json({ folio: 'SACAD-2026-00001' }))
    return Promise.resolve(json({}))
  })
}

async function abrirFormulario() {
  render(
    <MemoryRouter>
      <Emitir />
    </MemoryRouter>,
  )
  await screen.findByRole('option', { name: 'Constancia de Terminación de Estudios' })
  await screen.findByRole('option', { name: 'IME · Ingeniería Mecánica Eléctrica' })
}

afterEach(() => vi.restoreAllMocks())

describe('Emitir', () => {
  it('solo pide el estado de pago: nada de monto', async () => {
    simular()
    await abrirFormulario()
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '2' } })
    expect(screen.getByLabelText('Estado de pago')).toBeInTheDocument()
    expect(screen.queryByLabelText('Monto')).not.toBeInTheDocument()
    // «Sin costo» lo pone el sistema: no es una opción para elegir.
    expect(screen.queryByRole('option', { name: 'Sin costo' })).not.toBeInTheDocument()
  })

  it('el justificante de faltas no muestra el recuadro de pago', async () => {
    simular()
    await abrirFormulario()
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '2' } })
    expect(screen.getByText('Pago')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '3' } })
    expect(screen.queryByText('Pago')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Estado de pago')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Folio de recibo')).not.toBeInTheDocument()
  })

  it('el justificante de faltas se envía sin datos de pago', async () => {
    const fetchMock = simular()
    await abrirFormulario()
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '3' } })
    fireEvent.change(screen.getByLabelText('Matrícula'), { target: { value: '1234567' } })
    fireEvent.change(screen.getByLabelText('Nombre completo'), { target: { value: 'Juan Perez' } })
    fireEvent.change(screen.getByLabelText('Carrera'), {
      target: { value: 'Ingeniería Mecánica Eléctrica' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Revisar la hoja' }))

    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(true),
    )
    const envio = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST')
    const cuerpo = JSON.parse(String(envio?.[1]?.body))
    expect(cuerpo.tipo).toBe(3)
    expect(cuerpo).not.toHaveProperty('estado_pago')
    expect(cuerpo).not.toHaveProperty('recibo')
  })

  it('envía el estado de pago y ningún monto', async () => {
    const fetchMock = simular()
    await abrirFormulario()
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '2' } })
    fireEvent.change(screen.getByLabelText('Matrícula'), { target: { value: '1234567' } })
    fireEvent.change(screen.getByLabelText('Nombre completo'), { target: { value: 'Juan Perez' } })
    fireEvent.change(screen.getByLabelText('Carrera'), {
      target: { value: 'Ingeniería Mecánica Eléctrica' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Revisar la hoja' }))

    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(true),
    )
    const envio = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST')
    const cuerpo = JSON.parse(String(envio?.[1]?.body))
    expect(cuerpo.estado_pago).toBe('pendiente')
    expect(cuerpo).not.toHaveProperty('monto')
    expect(cuerpo.tipo).toBe(2)
  })
})

describe('Emitir: revisión antes de generar', () => {
  it('enseña la hoja y genera justo lo que se revisó', async () => {
    URL.createObjectURL = vi.fn(() => 'blob:hoja')
    URL.revokeObjectURL = vi.fn()
    const fetchMock = simular()
    const enviados = () =>
      fetchMock.mock.calls
        .filter(([, init]) => init?.method === 'POST')
        .map(([ruta, init]) => [String(ruta), JSON.parse(String(init?.body))])
    await abrirFormulario()
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '2' } })
    fireEvent.change(screen.getByLabelText('Matrícula'), { target: { value: '1234567' } })
    fireEvent.change(screen.getByLabelText('Nombre completo'), { target: { value: 'Juan Peres' } })
    fireEvent.change(screen.getByLabelText('Carrera'), {
      target: { value: 'Ingeniería Mecánica Eléctrica' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Revisar la hoja' }))
    const titulo = await screen.findByRole('heading', { name: 'Revisa la hoja' })
    await waitFor(() => expect(titulo).toHaveFocus())
    expect(screen.getByRole('link', { name: 'Abrir la hoja' })).toHaveAttribute('href', 'blob:hoja')
    expect(enviados().map(([ruta]) => ruta)).toEqual(['/api/documentos/vista-previa/'])

    // al corregir, lo capturado sigue ahí
    fireEvent.click(screen.getByRole('button', { name: 'Corregir datos' }))
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:hoja')
    expect(screen.getByLabelText('Matrícula')).toHaveValue('1234567')
    fireEvent.change(screen.getByLabelText('Nombre completo'), { target: { value: 'Juan Perez' } })
    fireEvent.click(screen.getByRole('button', { name: 'Revisar la hoja' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Generar documento' }))
    await waitFor(() => expect(enviados()).toHaveLength(3))
    const [, [, revisado], [ruta, generado]] = enviados()
    expect(ruta).toBe('/api/documentos/')
    expect(generado).toEqual(revisado)
    expect(generado.alumno.nombre).toBe('Juan Perez')
  })

  it('si al generar algo está mal, vuelve al formulario y lo marca', async () => {
    URL.createObjectURL = vi.fn(() => 'blob:hoja')
    URL.revokeObjectURL = vi.fn()
    const fetchMock = simular()
    await abrirFormulario()
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '3' } })
    fireEvent.change(screen.getByLabelText('Matrícula'), { target: { value: '1234567' } })
    fireEvent.change(screen.getByLabelText('Nombre completo'), { target: { value: 'Juan Perez' } })
    fireEvent.change(screen.getByLabelText('Carrera'), {
      target: { value: 'Ingeniería Mecánica Eléctrica' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Revisar la hoja' }))
    const generar = await screen.findByRole('button', { name: 'Generar documento' })
    fetchMock.mockImplementation(() =>
      Promise.resolve(
        new Response(JSON.stringify({ alumno: { matricula: ['Está dado de baja.'] } }), {
          status: 400,
        }),
      ),
    )
    fireEvent.click(generar)
    expect(await screen.findByText('Está dado de baja.')).toBeInTheDocument()
    expect(screen.getByLabelText(/^Matrícula/)).toHaveValue('1234567')
  })
})

describe('Emitir lo que pidió un alumno en su página', () => {
  it('llega lleno y se genera desde su solicitud', async () => {
    URL.createObjectURL = vi.fn(() => 'blob:hoja')
    URL.revokeObjectURL = vi.fn()
    const alumno = {
      matricula: '1234567',
      nombre: 'ANA PEÑA',
      carrera: 'Ingeniería Mecánica Eléctrica',
      plan: '966',
    }
    const captura = { tipo: 2, alumno, campos: {}, foto: '', estado_pago: 'pendiente' }
    const enviadas: string[] = []
    vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
      const url = String(entrada)
      if (init?.method === 'POST') enviadas.push(url)
      if (url.includes('/tipos/')) return Promise.resolve(json(tipos))
      if (url.includes('/carreras/')) return Promise.resolve(json(carreras))
      if (url === '/api/solicitudes/9/captura/') return Promise.resolve(json(captura))
      return Promise.resolve(
        json({ ...alumno, recientes: [], cuotas: [], debe: [], codigo: 'ABCD' }),
      )
    })
    render(
      <MemoryRouter initialEntries={['/emitir?solicitud=9']}>
        <Emitir />
      </MemoryRouter>,
    )
    await waitFor(() => expect(screen.getByLabelText('Matrícula')).toHaveValue('1234567'))
    expect(screen.getByText(/Con lo que pidió el alumno/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Revisar la hoja' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Generar documento' }))
    await waitFor(() =>
      expect(enviadas).toEqual(['/api/documentos/vista-previa/', '/api/solicitudes/9/emitir/']),
    )
  })
})

describe('Emitir lo que ya se pagó', () => {
  it('llega con el alumno y el número de su ficha; el documento, si no se sabe, se elige', async () => {
    const alumno = {
      matricula: '1234567',
      nombre: 'ANA PEÑA',
      carrera: 'Ingeniería Mecánica Eléctrica',
      plan: '966',
    }
    const ficha = {
      tipo: null,
      alumno,
      campos: {},
      foto: '',
      estado_pago: 'pagado',
      recibo: '260525059812013',
      observaciones: '',
    }
    vi.spyOn(globalThis, 'fetch').mockImplementation((entrada) => {
      const url = String(entrada)
      if (url.includes('/tipos/')) return Promise.resolve(json(tipos))
      if (url.includes('/carreras/')) return Promise.resolve(json(carreras))
      if (url === '/api/pagos/fichas/9/captura/') return Promise.resolve(json(ficha))
      return Promise.resolve(json({ ...alumno, recientes: [], cuotas: [], debe: [] }))
    })
    render(
      <MemoryRouter initialEntries={['/emitir?ficha=9']}>
        <Emitir />
      </MemoryRouter>,
    )
    await waitFor(() => expect(screen.getByLabelText('Matrícula')).toHaveValue('1234567'))
    expect(screen.getByText(/Ya está pagado/)).toBeInTheDocument()
    expect(screen.getByDisplayValue('260525059812013')).toBeInTheDocument()
  })
})

describe('Emitir con los datos de un documento cancelado', () => {
  const captura = {
    tipo: 2,
    alumno: {
      matricula: '1234567',
      nombre: 'JUAN PERES',
      carrera: 'Ingeniería Mecánica Eléctrica',
      plan: '966',
    },
    campos: {},
    foto: 'data:image/jpeg;base64,Zm90bw==',
    estado_pago: 'pagado',
    recibo: 'R-7',
    observaciones: '',
  }

  function abrirCon(respuesta: () => Response) {
    vi.spyOn(globalThis, 'fetch').mockImplementation((entrada) => {
      const url = String(entrada)
      if (url.includes('/tipos/')) return Promise.resolve(json(tipos))
      if (url.includes('/carreras/')) return Promise.resolve(json(carreras))
      if (url === '/api/documentos/CE-1/captura/') return Promise.resolve(respuesta())
      return Promise.resolve(new Response('{}', { status: 404 }))
    })
    render(
      <MemoryRouter initialEntries={['/emitir?de=CE-1']}>
        <Link to="/emitir">Menú</Link>
        <Emitir />
      </MemoryRouter>,
    )
  }

  it('llega todo lleno, y al pedir uno nuevo empieza vacío', async () => {
    abrirCon(() => json(captura))
    expect(await screen.findByDisplayValue('JUAN PERES')).toBeInTheDocument()
    expect(screen.getByLabelText('Tipo')).toHaveValue('2')
    expect(screen.getByLabelText('Matrícula')).toHaveValue('1234567')
    expect(screen.getByLabelText('Plan de estudios')).toHaveValue('966')
    expect(screen.getByLabelText('Estado de pago')).toHaveValue('pagado')
    expect(screen.getByLabelText('Folio de recibo')).toHaveValue('R-7')
    expect(screen.getByAltText('Vista previa de la fotografía')).toBeInTheDocument()

    fireEvent.click(screen.getByText('Menú'))
    await waitFor(() => expect(screen.getByLabelText('Matrícula')).toHaveValue(''))
    expect(screen.queryByAltText('Vista previa de la fotografía')).not.toBeInTheDocument()
  })

  it('si no se pueden traer, dice por qué', async () => {
    const detail = 'Tu perfil no permite emitir este documento.'
    abrirCon(() => new Response(JSON.stringify({ detail }), { status: 403 }))
    expect(await screen.findAllByText(detail)).not.toHaveLength(0)
    expect(screen.queryByText(/Con los datos del documento cancelado/)).not.toBeInTheDocument()
  })
})

describe('Emitir: aviso de documento repetido', () => {
  it('avisa si el alumno ya tiene uno igual, y no impide hacer otro', async () => {
    URL.createObjectURL = vi.fn(() => 'blob:hoja')
    URL.revokeObjectURL = vi.fn()
    vi.spyOn(globalThis, 'fetch').mockImplementation((entrada) => {
      const url = String(entrada)
      if (url.includes('/tipos/')) return Promise.resolve(json(tipos))
      if (url.includes('/carreras/')) return Promise.resolve(json(carreras))
      if (url.includes('/alumnos/1234567/'))
        return Promise.resolve(
          json({
            matricula: '1234567',
            nombre: 'JUAN PEREZ',
            carrera: 'Ingeniería Mecánica Eléctrica',
            plan: '966',
            estado: 'activo',
            semestre: null,
            situacion: '',
            recientes: [{ tipo: 3, fecha: '2026-12-20T18:00:00Z', emitido_por: 'sofia' }],
            cuotas: [],
            debe: [],
          }),
        )
      return Promise.resolve(json({}))
    })
    await abrirFormulario()
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '2' } })
    fireEvent.change(screen.getByLabelText('Matrícula'), { target: { value: '1234567' } })
    fireEvent.blur(screen.getByLabelText('Matrícula'))
    await screen.findByDisplayValue('JUAN PEREZ')
    expect(screen.queryByText(/Ya tiene este documento/)).not.toBeInTheDocument() // es de otro tipo

    // no debe su cuota: no se le avisa nada
    expect(screen.queryByText(/Hasta que lo pague/)).not.toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '3' } })
    const aviso =
      'Ya tiene este documento: lo hizo sofia el 20/12/2026. Haz otro solo si lo necesita.'
    expect(screen.getByText(aviso)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Revisar la hoja' }))
    expect(await screen.findByRole('button', { name: 'Generar documento' })).toBeEnabled()
    expect(screen.getByText(aviso)).toBeInTheDocument()
  })
})

describe('Emitir: la constancia de no adeudo', () => {
  const elegir = async (alumno: object, permisos = {}) => {
    Object.assign(sesion.perfil, { permisos })
    const deNoAdeudo = { ...tipos[1], para: 'egresado', sin_adeudos: true }
    const fetch = vi.spyOn(globalThis, 'fetch').mockImplementation((entrada) => {
      const url = String(entrada)
      if (url.includes('/tipos/')) return Promise.resolve(json([deNoAdeudo]))
      if (url.includes('/carreras/')) return Promise.resolve(json(carreras))
      if (url.includes('/alumnos/')) return Promise.resolve(json(alumno))
      return Promise.resolve(json({}))
    })
    await abrirFormulario()
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '2' } })
    fireEvent.change(screen.getByLabelText('Matrícula'), { target: { value: '1234567' } })
    fireEvent.blur(screen.getByLabelText('Matrícula'))
    await screen.findByDisplayValue('JUAN PEREZ')
    return fetch
  }
  const JUAN = {
    matricula: '1234567',
    nombre: 'JUAN PEREZ',
    carrera: 'Ingeniería Mecánica Eléctrica',
    plan: '966',
    estado: 'egresado',
    recientes: [],
    cuotas: [],
    debe: [],
    cuenta_revisada: false,
  }
  const REVISE = 'Ya revisé: no debe nada de ciclos anteriores'

  it('si debe algo lo dice, aunque todavía no se venza', async () => {
    await elegir({ ...JUAN, debe: ['Quinta, enero – junio 2026'] }, { carga_adeudos: true })
    expect(
      screen.getByText(/^Debe Quinta, enero – junio 2026\. Hasta que lo pague/),
    ).toHaveTextContent('no se le puede hacer este documento')
    expect(screen.queryByLabelText(REVISE)).toBeNull()
  })

  it('quien carga adeudos dice ahí mismo que ya revisó lo de antes', async () => {
    URL.createObjectURL = vi.fn(() => 'blob:x')
    URL.revokeObjectURL = vi.fn()
    const fetch = await elegir(JUAN, { carga_adeudos: true })
    expect(screen.getByLabelText(REVISE)).toBeRequired()
    fireEvent.click(screen.getByLabelText(REVISE))
    fireEvent.click(screen.getByRole('button', { name: 'Revisar la hoja' }))
    await screen.findByRole('button', { name: 'Generar documento' })
    const cuerpo = JSON.parse(fetch.mock.lastCall?.[1]?.body as string)
    expect(cuerpo.cuenta_revisada).toBe(true)
  })

  it('sin ese permiso dice quién lo revisa; ya revisada, no pregunta', async () => {
    await elegir(JUAN)
    expect(screen.getByText(/^Falta revisar si debía/)).toBeInTheDocument()
    expect(screen.queryByLabelText(REVISE)).toBeNull()
    cleanup()
    await elegir({ ...JUAN, cuenta_revisada: true })
    expect(screen.queryByText(/^Falta revisar si debía/)).toBeNull()
  })
})

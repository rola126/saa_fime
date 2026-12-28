import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type {
  AlumnoConsulta,
  AlumnoGestion,
  CampoTipo,
  PadronEstado,
  ResumenAlumnos,
  VistaPreviaPadron,
} from '../api/types'
import Avisos from '../components/administracion/Avisos'
import Emitir from '../pages/Emitir'
import Alumnos from '../pages/administracion/Alumnos'
import { avisoDelPadron, desdePadron } from '../utils/padron'

const sesion = vi.hoisted(() => ({
  perfil: { username: 'admin', es_admin: true, modulos: ['pagos'] },
}))
vi.mock('../auth/AuthContext', () => ({ useAuth: () => sesion }))

const json = (cuerpo: unknown, status = 200): Response =>
  new Response(JSON.stringify(cuerpo), { status })

interface Llamada {
  metodo: string
  ruta: string
  cuerpo: Record<string, unknown> | FormData
}

type Responder = (metodo: string, ruta: string, cuerpo: Llamada['cuerpo']) => Response

/** Simula la API; devuelve todas las llamadas (los GET también, para ver los filtros). */
function simular(responder: Responder) {
  const llamadas: Llamada[] = []
  vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
    const ruta = String(entrada).replace(/^\/api/, '')
    const metodo = init?.method ?? 'GET'
    const cuerpo =
      init?.body instanceof FormData
        ? init.body
        : init?.body
          ? (JSON.parse(String(init.body)) as Record<string, unknown>)
          : {}
    llamadas.push({ metodo, ruta, cuerpo })
    return Promise.resolve(responder(metodo, ruta, cuerpo))
  })
  return llamadas
}

/** El cuerpo de una llamada que se espera que sea un formulario con archivo. */
function formulario(llamada: Llamada | undefined): FormData {
  if (!(llamada?.cuerpo instanceof FormData)) throw new Error('La llamada no mandó un formulario')
  return llamada.cuerpo
}

afterEach(() => {
  vi.restoreAllMocks()
  vi.useRealTimers()
})

const alumno = (extra: Partial<AlumnoGestion>): AlumnoGestion => ({
  id: 1,
  matricula: '90000001',
  nombre: 'PRUEBA UNO ALUMNO',
  carrera: '',
  plan: '',
  correo: 'a@uadec.edu.mx',
  semestre: 4,
  estatus: 'AI',
  situacion: 'irregular',
  estado: 'activo',
  documentos: 0,
  ...extra,
})

const RESUMEN: ResumenAlumnos = {
  total: 6,
  activos: 3,
  egresados: 1,
  bajas: 1,
  por_clasificar: 1,
  sin_carrera: 3,
  ultima_carga: {
    id: 1,
    fecha: '2026-12-20T18:00:00Z',
    usuario: 'admin',
    archivo: 'PadronEstudiante.xls',
    ciclo: '202620271',
    fecha_del_padron: '20-dic.-2026',
    nuevos: 3,
    actualizados: 1,
    sin_cambios: 0,
    reactivados: 0,
    desactivados: 2,
  },
}

describe('avisoDelPadron', () => {
  const padron: PadronEstado = { cargado: true, ciclo: '1', fecha: '' }
  const consulta = (estado: AlumnoConsulta['estado']): AlumnoConsulta => ({
    matricula: '1',
    nombre: 'X',
    carrera: '',
    plan: '',
    estado,
    semestre: 4,
    situacion: 'irregular',
    recientes: [],
    cuotas: [],
    debe: [],
    cuenta_revisada: false,
  })

  it('sin padrón cargado o sin consulta no dice nada', () => {
    expect(avisoDelPadron(null, consulta('activo'), 'activo')).toBeNull()
    expect(avisoDelPadron({ ...padron, cargado: false }, consulta('baja'), 'activo')).toBeNull()
    expect(avisoDelPadron(padron, null, 'activo')).toBeNull()
  })

  it('un activo se ve con su semestre y su situación', () => {
    expect(avisoDelPadron(padron, consulta('activo'), 'activo')).toEqual({
      texto: 'En el padrón: activo · 4.º semestre · Irregular',
      nivel: 'ok',
    })
  })

  it('un documento normal solo va a activos', () => {
    for (const estado of ['egresado', 'baja', 'por_clasificar'] as const) {
      expect(avisoDelPadron(padron, consulta(estado), 'activo')?.nivel).toBe('error')
    }
    expect(avisoDelPadron(padron, 'desconocido', 'activo')?.nivel).toBe('error')
    expect(avisoDelPadron(padron, consulta('egresado'), 'activo')?.texto).toMatch(/egresado/)
    expect(avisoDelPadron(padron, consulta('baja'), 'activo')?.texto).toMatch(/baja/)
  })

  it('la terminación va a egresados y a quien no está registrado, no a bajas', () => {
    expect(avisoDelPadron(padron, consulta('egresado'), 'egresado')?.nivel).toBe('ok')
    expect(avisoDelPadron(padron, 'desconocido', 'egresado')?.nivel).toBe('ok')
    expect(avisoDelPadron(padron, 'desconocido', 'egresado')?.texto).toMatch(/se presume egresado/)
    expect(avisoDelPadron(padron, consulta('baja'), 'egresado')?.nivel).toBe('error')
    expect(avisoDelPadron(padron, consulta('por_clasificar'), 'egresado')?.texto).toMatch(
      /clasifique/,
    )
  })

  it('la terminación no va a un activo hasta que sea egresado', () => {
    const aviso = avisoDelPadron(padron, consulta('activo'), 'egresado')
    expect(aviso?.nivel).toBe('error')
    expect(aviso?.texto).toMatch(/activo.*solo se emite a egresados/)
    // y un documento normal sigue siendo para él
    expect(avisoDelPadron(padron, consulta('activo'), 'activo')?.nivel).toBe('ok')
    // antes de elegir documento solo se informa su estado
    expect(avisoDelPadron(padron, consulta('activo'), null)?.nivel).toBe('ok')
  })

  it('la de estudios parciales va a quien causó baja y a quien no está registrado', () => {
    expect(avisoDelPadron(padron, consulta('baja'), 'baja')?.nivel).toBe('ok')
    expect(avisoDelPadron(padron, 'desconocido', 'baja')?.texto).toMatch(/registrado como baja/)
    for (const estado of ['activo', 'egresado', 'por_clasificar'] as const)
      expect(avisoDelPadron(padron, consulta(estado), 'baja')?.nivel).toBe('error')
    expect(avisoDelPadron(padron, consulta('activo'), 'baja')?.texto).toMatch(/Si ya causó baja/)
  })

  it('antes de elegir el documento solo advierte', () => {
    expect(avisoDelPadron(padron, consulta('baja'), null)?.nivel).toBe('alerta')
  })
})

describe('desdePadron', () => {
  const campo = (extra: Partial<CampoTipo>): CampoTipo => ({
    clave: 'x',
    etiqueta: 'X',
    tipo: 'texto',
    opciones: [],
    requerido: true,
    valor_inicial: '',
    ...extra,
  })
  const a: AlumnoConsulta = {
    matricula: '1',
    nombre: 'X',
    carrera: '',
    plan: '',
    estado: 'activo',
    semestre: 6,
    situacion: 'irregular',
    recientes: [],
    cuotas: [],
    debe: [],
    cuenta_revisada: false,
  }

  it('sugiere el semestre y la situación académica', () => {
    const campos = [
      campo({ clave: 'sem', tipo: 'semestre' }),
      campo({ clave: 'situacion', tipo: 'eleccion', opciones: ['regular', 'irregular'] }),
      campo({ clave: 'motivo' }),
    ]
    expect(desdePadron(campos, a)).toEqual({ sem: '6', situacion: 'irregular' })
  })

  it('no inventa: sin semestre o con opciones distintas no sugiere nada', () => {
    const campos = [
      campo({ tipo: 'semestre' }),
      campo({ clave: 'situacion', tipo: 'eleccion', opciones: ['sí', 'no'] }),
    ]
    expect(desdePadron(campos, { ...a, semestre: null })).toEqual({})
  })
})

const pintar = (pagina: ReactNode) =>
  render(
    <MemoryRouter>
      <Avisos>{pagina}</Avisos>
    </MemoryRouter>,
  )

describe('Alumnos', () => {
  const ALUMNOS = [
    alumno({ id: 1 }),
    alumno({ id: 2, matricula: '90000002', nombre: 'PRUEBA DOS ALUMNO', estado: 'por_clasificar' }),
    alumno({
      id: 3,
      matricula: '90000003',
      nombre: 'PRUEBA TRES ALUMNO',
      estado: 'por_clasificar',
    }),
  ]
  const servidor =
    (lista: AlumnoGestion[] = ALUMNOS): Responder =>
    (m, r) => {
      if (m === 'GET' && r.startsWith('/gestion/alumnos/resumen/')) return json(RESUMEN)
      if (m === 'GET' && r.startsWith('/gestion/alumnos/?'))
        return json({ count: lista.length, next: null, previous: null, results: lista })
      if (r === '/carreras/')
        return json([
          {
            id: 1,
            nombre: 'INGENIERO DE PRUEBA',
            siglas: 'IP',
            activa: true,
            planes: [{ id: 7, carrera: 1, clave: 'A34', duracion_semestres: 9, activo: true }],
          },
        ])
      return json({}, 404)
    }

  it('muestra el resumen por estado, la última carga y la lista', async () => {
    simular(servidor())
    pintar(<Alumnos />)
    expect(await screen.findByText('PRUEBA UNO ALUMNO')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Pagos de PRUEBA UNO ALUMNO' })).toHaveAttribute(
      'href',
      '/pagos/alumno/90000001',
    )
    const grupo = within(screen.getByRole('group', { name: 'Filtrar por estado' }))
    expect(grupo.getByRole('button', { name: /Activos 3/ })).toBeInTheDocument()
    expect(grupo.getByRole('button', { name: /Por clasificar 1/ })).toBeInTheDocument()
    expect(grupo.getByRole('button', { name: /Egresados 1/ })).toBeInTheDocument()
    expect(grupo.getByRole('button', { name: /Bajas 1/ })).toBeInTheDocument()
    expect(screen.getByText(/ciclo 202620271/)).toBeInTheDocument()
    expect(screen.getAllByText(/4\.º semestre · Irregular/)).toHaveLength(3)
  })

  it('sin ningún padrón cargado invita a subirlo', async () => {
    simular((_m, r) =>
      r.startsWith('/gestion/alumnos/resumen/')
        ? json({ ...RESUMEN, total: 0, activos: 0, ultima_carga: null })
        : json({ count: 0, next: null, previous: null, results: [] }),
    )
    pintar(<Alumnos />)
    expect(await screen.findByText('Todavía no se ha cargado ningún padrón.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Subir el padrón' })).toBeInTheDocument()
  })

  it('cambiar el filtro pide ese estado', async () => {
    const llamadas = simular(servidor())
    pintar(<Alumnos />)
    await screen.findByText('PRUEBA UNO ALUMNO')
    fireEvent.click(screen.getByRole('button', { name: /Egresados/ }))
    await waitFor(() =>
      expect(llamadas.some((l) => l.ruta.startsWith('/gestion/alumnos/?estado=egresados'))).toBe(
        true,
      ),
    )
  })

  it('la búsqueda espera a que se deje de escribir y manda el texto', async () => {
    const llamadas = simular(servidor())
    pintar(<Alumnos />)
    await screen.findByText('PRUEBA UNO ALUMNO')
    const antes = llamadas.length
    const caja = screen.getByLabelText('Buscar alumnos')
    fireEvent.change(caja, { target: { value: 'ab' } })
    fireEvent.change(caja, { target: { value: 'abrego' } })
    await waitFor(() => expect(llamadas.some((l) => l.ruta.includes('q=abrego'))).toBe(true))
    expect(llamadas.slice(antes).filter((l) => l.ruta.includes('q=ab&')).length).toBe(0)
  })

  it('cambiar el estado de un alumno lo guarda y avisa', async () => {
    const llamadas = simular((m, r, c) =>
      m === 'PATCH' ? json(alumno({ id: 2, estado: 'egresado' })) : servidor()(m, r, c),
    )
    pintar(<Alumnos />)
    const select = await screen.findByLabelText('Estado de PRUEBA DOS ALUMNO')
    fireEvent.change(select, { target: { value: 'egresado' } })
    expect(await screen.findByText(/«PRUEBA DOS ALUMNO»: egresado\./)).toBeInTheDocument()
    expect(llamadas.find((l) => l.metodo === 'PATCH')).toEqual({
      metodo: 'PATCH',
      ruta: '/gestion/alumnos/2/',
      cuerpo: { estado: 'egresado' },
    })
  })

  it('se eligen varios inactivos y se marcan todos como egresados de una vez', async () => {
    const llamadas = simular((m, r, c) =>
      m === 'POST' ? json({ actualizados: 2 }) : servidor()(m, r, c),
    )
    pintar(<Alumnos />)
    await screen.findByText('PRUEBA UNO ALUMNO')
    // Con un activo entre los elegidos no se puede clasificar.
    fireEvent.click(screen.getByLabelText('Elegir a todos los de esta página'))
    expect(screen.queryByRole('button', { name: 'Son egresados' })).not.toBeInTheDocument()
    fireEvent.click(screen.getByLabelText('Elegir a PRUEBA UNO ALUMNO'))
    expect(screen.getByText('2 elegidos:')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Son egresados' }))
    expect(await screen.findByText('2 alumnos: egresado.')).toBeInTheDocument()
    expect(llamadas.find((l) => l.metodo === 'POST')).toEqual({
      metodo: 'POST',
      ruta: '/gestion/alumnos/clasificar/',
      cuerpo: { ids: [2, 3], estado: 'egresado' },
    })
  })

  it('a los elegidos se les cambia la carrera, también a los activos', async () => {
    const llamadas = simular((m, r, c) =>
      m === 'POST' ? json({ actualizados: 2 }) : servidor()(m, r, c),
    )
    pintar(<Alumnos />)
    await screen.findByText('PRUEBA UNO ALUMNO')
    fireEvent.click(screen.getByLabelText('Elegir a PRUEBA UNO ALUMNO'))
    fireEvent.click(screen.getByLabelText('Elegir a PRUEBA DOS ALUMNO'))
    await screen.findByRole('option', { name: 'IP, plan A34' })
    fireEvent.change(screen.getByLabelText('Carrera y plan'), { target: { value: '7' } })
    fireEvent.click(screen.getByRole('button', { name: 'Cambiar carrera' }))
    expect(await screen.findByText('2 alumnos cambiaron de carrera.')).toBeInTheDocument()
    expect(llamadas.find((l) => l.metodo === 'POST')).toEqual({
      metodo: 'POST',
      ruta: '/gestion/alumnos/cambiar-carrera/',
      cuerpo: { ids: [1, 2], plan: 7 },
    })
  })

  it('sin ser administrador se cambia carrera y estado, pero no se sube el padrón', async () => {
    sesion.perfil.es_admin = false
    try {
      simular(servidor())
      pintar(<Alumnos />)
      fireEvent.click(await screen.findByLabelText('Elegir a PRUEBA DOS ALUMNO'))
      expect(screen.getByRole('button', { name: 'Cambiar carrera' })).toBeInTheDocument()
      expect(screen.queryByRole('button', { name: 'Actualizar padrón' })).not.toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Son egresados' })).toBeInTheDocument()
      expect(screen.getByLabelText('Estado de PRUEBA DOS ALUMNO')).toBeInTheDocument()
    } finally {
      sesion.perfil.es_admin = true
    }
  })

  it('lo que se marca no se pierde cuando pasa la espera de la búsqueda', async () => {
    simular(servidor())
    pintar(<Alumnos />)
    await screen.findByText('PRUEBA UNO ALUMNO')
    fireEvent.click(screen.getByLabelText('Elegir a PRUEBA DOS ALUMNO'))
    await new Promise((listo) => setTimeout(listo, 450)) // más que la espera de la búsqueda
    expect(screen.getByLabelText('Elegir a PRUEBA DOS ALUMNO')).toBeChecked()
    expect(screen.getByText('1 elegidos:')).toBeInTheDocument()
  })

  it('pagina cuando hay más de 50', async () => {
    const llamadas = simular((_m, r) =>
      r.startsWith('/gestion/alumnos/resumen/')
        ? json(RESUMEN)
        : json({ count: 120, next: 'x', previous: null, results: ALUMNOS }),
    )
    pintar(<Alumnos />)
    await screen.findByText('Página 1 de 3 · 120 alumnos')
    fireEvent.click(screen.getByRole('button', { name: 'Siguiente →' }))
    await waitFor(() => expect(llamadas.some((l) => l.ruta.includes('page=2'))).toBe(true))
  })
})

describe('Actualizar el padrón', () => {
  const VISTA: VistaPreviaPadron = {
    archivo: 'PadronEstudiante.xls',
    ciclo: '202620271',
    fecha: '20-dic.-2026',
    total: 1104,
    nuevos: 1090,
    cambian: 10,
    sin_cambios: 4,
    reaparecen: 0,
    bajas: 3,
    activos_actuales: 20,
    sin_correo: 12,
    al_irse: {
      despues: { egresados: 1, bajas: 0, por_clasificar: 2 },
      semestre: { egresados: 2, bajas: 1, por_clasificar: 0 },
      egresados: { egresados: 3, bajas: 0, por_clasificar: 0 },
      bajas: { egresados: 0, bajas: 3, por_clasificar: 0 },
    },
    por_estatus: [
      { codigo: 'AR', etiqueta: 'Regular', total: 563 },
      { codigo: 'AI', etiqueta: 'Irregular', total: 527 },
    ],
    reaparecidos: [],
    ejemplos: {
      nuevos: [{ matricula: '1', nombre: 'NUEVO UNO' }],
      cambian: [{ matricula: '2', nombre: 'CAMBIA DOS', cambios: ['semestre: 3 → 4'] }],
      bajas: [{ matricula: '3', nombre: 'SE VA TRES' }],
    },
    advertencias: ['3 nombre(s) miden 40 caracteres o más: pueden venir cortados.'],
    requiere_confirmar_bajas: false,
  }

  const servidor =
    (vista: VistaPreviaPadron = VISTA, importar?: Responder): Responder =>
    (m, r, c) => {
      if (r.startsWith('/gestion/alumnos/resumen/')) return json(RESUMEN)
      if (m === 'GET') return json({ count: 0, next: null, previous: null, results: [] })
      if (r.endsWith('/padron-vista-previa/')) return json(vista)
      if (r.endsWith('/padron-importar/'))
        return importar ? importar(m, r, c) : json(RESUMEN.ultima_carga, 201)
      return json({}, 404)
    }

  /** El texto de «Quedarían…» va partido en varias etiquetas: se compara el conjunto. */
  const quedarian = (panel: ReturnType<typeof within>) =>
    (panel.getByText(/Quedarían:/).textContent ?? '').replace(/\s+/g, ' ').trim()

  async function abrirYRevisar() {
    pintar(<Alumnos />)
    fireEvent.click(await screen.findByRole('button', { name: 'Actualizar padrón' }))
    const panel = within(await screen.findByRole('dialog', { name: /Actualizar el padrón/ }))
    const archivo = new File(['x'], 'PadronEstudiante.xls', { type: 'application/vnd.ms-excel' })
    fireEvent.change(panel.getByLabelText('Archivo del padrón'), { target: { files: [archivo] } })
    fireEvent.click(panel.getByRole('button', { name: 'Revisar archivo' }))
    await panel.findByText(/1104 alumnos en el archivo/)
    return panel
  }

  it('el botón de revisar espera a que haya un archivo', async () => {
    simular(servidor())
    pintar(<Alumnos />)
    fireEvent.click(await screen.findByRole('button', { name: 'Actualizar padrón' }))
    const panel = within(await screen.findByRole('dialog', { name: /Actualizar el padrón/ }))
    expect(panel.getByRole('button', { name: 'Revisar archivo' })).toBeDisabled()
  })

  it('revisar sube el archivo y muestra qué cambiaría, sin guardar nada', async () => {
    const llamadas = simular(servidor())
    const panel = await abrirYRevisar()
    const subida = llamadas.find((l) => l.ruta.endsWith('/padron-vista-previa/'))
    expect(subida?.metodo).toBe('POST')
    expect(formulario(subida).get('archivo')).toBeInstanceOf(File)
    expect(panel.getByText('1090')).toBeInTheDocument()
    expect(panel.getByText(/Regular 563 · Irregular 527/)).toBeInTheDocument()
    expect(panel.getByText(/miden 40 caracteres/)).toBeInTheDocument()
    expect(llamadas.some((l) => l.ruta.endsWith('/padron-importar/'))).toBe(false)
  })

  it('para quien deja de aparecer se elige qué hacer y se ve cuántos quedarían', async () => {
    simular(servidor())
    const panel = await abrirYRevisar()
    expect(panel.getByText(/3 alumnos activos ya no aparecen/)).toBeInTheDocument()
    expect(panel.getByRole('radio', { name: /Dejarlos por clasificar/ })).toBeChecked()
    expect(quedarian(panel)).toBe('Quedarían: 1 egresados · 0 bajas · 2 por clasificar.')
    fireEvent.click(panel.getByRole('radio', { name: /Según su último semestre/ }))
    expect(quedarian(panel)).toBe('Quedarían: 2 egresados · 1 bajas · 0 por clasificar.')
  })

  it('cargar manda el archivo, la decisión y la confirmación, y avisa el resultado', async () => {
    const llamadas = simular(servidor())
    const panel = await abrirYRevisar()
    fireEvent.click(panel.getByRole('radio', { name: /Todos son egresados/ }))
    fireEvent.click(panel.getByRole('button', { name: 'Cargar el padrón' }))
    expect(await screen.findByText(/Padrón cargado: 3 nuevos, 1 actualizados/)).toBeInTheDocument()
    const carga = llamadas.find((l) => l.ruta.endsWith('/padron-importar/'))
    const datos = formulario(carga)
    expect(datos.get('al_irse')).toBe('egresados')
    expect(datos.get('confirmar_bajas')).toBe('false')
    expect(datos.get('archivo')).toBeInstanceOf(File)
    await waitFor(() =>
      expect(
        screen.queryByRole('dialog', { name: /Actualizar el padrón/ }),
      ).not.toBeInTheDocument(),
    )
  })

  it('si se desactivaría a muchos, hay que confirmarlo antes de poder cargar', async () => {
    const llamadas = simular(servidor({ ...VISTA, requiere_confirmar_bajas: true }))
    const panel = await abrirYRevisar()
    const cargar = panel.getByRole('button', { name: 'Cargar el padrón' })
    expect(cargar).toBeDisabled()
    fireEvent.click(panel.getByLabelText(/Confirmo que el archivo está completo/))
    expect(cargar).toBeEnabled()
    fireEvent.click(cargar)
    await waitFor(() =>
      expect(llamadas.some((l) => l.ruta.endsWith('/padron-importar/'))).toBe(true),
    )
    const datos = formulario(llamadas.find((l) => l.ruta.endsWith('/padron-importar/')))
    expect(datos.get('confirmar_bajas')).toBe('true')
  })

  describe('inactivos que reaparecen', () => {
    const CON_REAPARECIDOS: VistaPreviaPadron = {
      ...VISTA,
      reaparecen: 2,
      reaparecidos: [
        { matricula: '2001', nombre: 'ABREGO UNO', estado: 'baja', estado_etiqueta: 'Baja' },
        {
          matricula: '2002',
          nombre: 'BRAVO DOS',
          estado: 'egresado',
          estado_etiqueta: 'Egresado',
        },
      ],
    }
    const datosDeLaCarga = (llamadas: Llamada[]) =>
      formulario(llamadas.find((l) => l.ruta.endsWith('/padron-importar/')))

    it('no aparece nada si nadie reaparece', async () => {
      simular(servidor())
      const panel = await abrirYRevisar()
      expect(panel.queryByText(/vuelven a aparecer/)).not.toBeInTheDocument()
    })

    it('pregunta por cada uno y los deja sin marcar: no se reactivan solos', async () => {
      const llamadas = simular(servidor(CON_REAPARECIDOS))
      const panel = await abrirYRevisar()
      expect(panel.getByText(/2 alumnos que estaban inactivos vuelven a aparecer/)).toBeVisible()
      const uno = panel.getByRole('checkbox', { name: /ABREGO UNO.*2001.*Baja/ })
      const dos = panel.getByRole('checkbox', { name: /BRAVO DOS.*2002.*Egresado/ })
      expect(uno).not.toBeChecked()
      expect(dos).not.toBeChecked()
      expect(panel.getByText(/Se reactivarán:/).textContent).toMatch(/0\s*de 2/)
      fireEvent.click(panel.getByRole('button', { name: 'Cargar el padrón' }))
      await waitFor(() =>
        expect(llamadas.some((l) => l.ruta.endsWith('/padron-importar/'))).toBe(true),
      )
      expect(datosDeLaCarga(llamadas).getAll('reactivar')).toEqual([])
    })

    it('manda solo las matrículas marcadas', async () => {
      const llamadas = simular(servidor(CON_REAPARECIDOS))
      const panel = await abrirYRevisar()
      fireEvent.click(panel.getByRole('checkbox', { name: /BRAVO DOS/ }))
      expect(panel.getByText(/Se reactivarán:/).textContent).toMatch(/1\s*de 2/)
      fireEvent.click(panel.getByRole('button', { name: 'Cargar el padrón' }))
      await waitFor(() =>
        expect(llamadas.some((l) => l.ruta.endsWith('/padron-importar/'))).toBe(true),
      )
      expect(datosDeLaCarga(llamadas).getAll('reactivar')).toEqual(['2002'])
    })

    it('marcar a todos y quitar las marcas', async () => {
      const llamadas = simular(servidor(CON_REAPARECIDOS))
      const panel = await abrirYRevisar()
      fireEvent.click(panel.getByRole('button', { name: 'Marcar a todos' }))
      expect(panel.getByRole('checkbox', { name: /ABREGO UNO/ })).toBeChecked()
      expect(panel.getByRole('checkbox', { name: /BRAVO DOS/ })).toBeChecked()
      const quitar = panel.getByRole('button', { name: 'Quitar las marcas' })
      fireEvent.click(quitar)
      expect(panel.getByRole('checkbox', { name: /ABREGO UNO/ })).not.toBeChecked()
      expect(quitar).toBeDisabled()
      fireEvent.click(panel.getByRole('button', { name: 'Marcar a todos' }))
      fireEvent.click(panel.getByRole('button', { name: 'Cargar el padrón' }))
      await waitFor(() =>
        expect(llamadas.some((l) => l.ruta.endsWith('/padron-importar/'))).toBe(true),
      )
      expect(datosDeLaCarga(llamadas).getAll('reactivar')).toEqual(['2001', '2002'])
    })

    it('al revisar otro archivo las marcas se borran', async () => {
      simular(servidor(CON_REAPARECIDOS))
      const panel = await abrirYRevisar()
      fireEvent.click(panel.getByRole('button', { name: 'Marcar a todos' }))
      fireEvent.change(panel.getByLabelText('Archivo del padrón'), {
        target: { files: [new File(['y'], 'otro.xls')] },
      })
      fireEvent.click(panel.getByRole('button', { name: 'Revisar archivo' }))
      await panel.findByText(/vuelven a aparecer/)
      expect(panel.getByRole('checkbox', { name: /ABREGO UNO/ })).not.toBeChecked()
    })
  })

  it('un archivo que no sirve muestra el motivo y no deja cargar', async () => {
    simular((m, r, c) =>
      r.endsWith('/padron-vista-previa/')
        ? json({ archivo: ['El archivo no es un Excel. Sube el padrón tal como lo exporta.'] }, 400)
        : servidor()(m, r, c),
    )
    pintar(<Alumnos />)
    fireEvent.click(await screen.findByRole('button', { name: 'Actualizar padrón' }))
    const panel = within(await screen.findByRole('dialog', { name: /Actualizar el padrón/ }))
    fireEvent.change(panel.getByLabelText('Archivo del padrón'), {
      target: { files: [new File(['x'], 'malo.csv')] },
    })
    fireEvent.click(panel.getByRole('button', { name: 'Revisar archivo' }))
    expect(await panel.findByText(/no es un Excel/)).toBeInTheDocument()
    expect(panel.queryByRole('button', { name: 'Cargar el padrón' })).not.toBeInTheDocument()
  })

  it('si el servidor pide confirmar al cargar, lo dice', async () => {
    simular(
      servidor(VISTA, () =>
        json(
          { detail: 'Se desactivarían 39 de 40 alumnos activos.', requiere_confirmar_bajas: true },
          409,
        ),
      ),
    )
    const panel = await abrirYRevisar()
    fireEvent.click(panel.getByRole('button', { name: 'Cargar el padrón' }))
    expect(await panel.findByText(/Se desactivarían 39 de 40/)).toBeInTheDocument()
    expect(panel.getByRole('button', { name: 'Cargar el padrón' })).toBeEnabled()
  })

  it('al cambiar de archivo hay que revisarlo otra vez', async () => {
    simular(servidor())
    const panel = await abrirYRevisar()
    fireEvent.change(panel.getByLabelText('Archivo del padrón'), {
      target: { files: [new File(['y'], 'otro.xls')] },
    })
    expect(panel.queryByRole('button', { name: 'Cargar el padrón' })).not.toBeInTheDocument()
  })
})

describe('Emitir con padrón', () => {
  const semestre: CampoTipo = {
    clave: 'semestre',
    etiqueta: 'Semestre que cursa',
    tipo: 'semestre',
    opciones: [],
    requerido: true,
    valor_inicial: '',
  }
  const situacion: CampoTipo = {
    clave: 'situacion',
    etiqueta: 'Situación académica',
    tipo: 'eleccion',
    opciones: ['regular', 'irregular'],
    requerido: true,
    valor_inicial: '',
  }
  const tipos = [
    {
      id: 1,
      clave: '01',
      nombre: 'Constancia de Estudios',
      lleva_pago: true,
      para: 'activo',
      sin_adeudos: false,
      campos: [semestre, situacion],
    },
    {
      id: 2,
      clave: '02',
      nombre: 'Constancia de Terminación de Estudios',
      lleva_pago: true,
      para: 'egresado',
      sin_adeudos: false,
      campos: [],
    },
  ]
  const carreras = [
    {
      id: 1,
      nombre: 'Ingeniería Mecánica Eléctrica',
      siglas: 'IME',
      activa: true,
      planes: [{ clave: '966', duracion_semestres: 10, activo: true }],
    },
  ]

  function servidor(padron: PadronEstado, consulta: AlumnoConsulta | null): Responder {
    return (_m, r) => {
      if (r.startsWith('/tipos/')) return json(tipos)
      if (r.startsWith('/carreras/')) return json(carreras)
      if (r.startsWith('/padron/')) return json(padron)
      if (r.startsWith('/alumnos/')) return consulta ? json(consulta) : json({}, 404)
      return json({})
    }
  }

  const ACTIVO: AlumnoConsulta = {
    matricula: '90000001',
    nombre: 'PRUEBA UNO ALUMNO',
    carrera: '',
    plan: '',
    estado: 'activo',
    semestre: 4,
    situacion: 'irregular',
    recientes: [],
    cuotas: [],
    debe: [],
    cuenta_revisada: false,
  }
  const CARGADO: PadronEstado = { cargado: true, ciclo: '202620271', fecha: '20-dic.-2026' }

  async function abrir() {
    render(
      <MemoryRouter>
        <Emitir />
      </MemoryRouter>,
    )
    await screen.findByRole('option', { name: 'Constancia de Estudios' })
  }

  const escribirMatricula = (valor: string) => {
    const campo = screen.getByLabelText('Matrícula')
    fireEvent.change(campo, { target: { value: valor } })
    fireEvent.blur(campo)
  }

  it('al teclear la matrícula de un activo llena el nombre y fija semestre y situación', async () => {
    simular(servidor(CARGADO, ACTIVO))
    await abrir()
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '1' } })
    escribirMatricula('90000001')
    expect(
      await screen.findByText(/En el padrón: activo · 4\.º semestre · Irregular/),
    ).toBeInTheDocument()
    await waitFor(() =>
      expect(screen.getByLabelText('Nombre completo')).toHaveValue('PRUEBA UNO ALUMNO'),
    )
    expect(screen.getByLabelText(/^Situación académica/)).toHaveValue('irregular')
  })

  it('el semestre del padrón se conserva al elegir carrera y plan', async () => {
    simular(servidor(CARGADO, ACTIVO))
    await abrir()
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '1' } })
    escribirMatricula('90000001')
    await screen.findByText(/En el padrón: activo/)
    fireEvent.change(screen.getByLabelText(/^Carrera/), {
      target: { value: 'Ingeniería Mecánica Eléctrica' },
    })
    expect(screen.getByLabelText(/^Plan de estudios/)).toBeEnabled()
    fireEvent.change(screen.getByLabelText(/^Plan de estudios/), { target: { value: '966' } })
    await waitFor(() => expect(screen.getByLabelText(/^Semestre que cursa/)).toHaveValue('4 de 10'))
    expect(screen.getByLabelText(/^Semestre que cursa/)).toHaveAttribute('readonly')
  })

  it('si el tipo se elige después de la matrícula, también se llena', async () => {
    simular(servidor(CARGADO, ACTIVO))
    await abrir()
    escribirMatricula('90000001')
    await screen.findByText(/No es un alumno activo|En el padrón: activo/)
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '1' } })
    await waitFor(() =>
      expect(screen.getByLabelText(/^Situación académica/)).toHaveValue('irregular'),
    )
  })

  it('a un egresado le avisa que Estudios no se puede, pero Terminación sí', async () => {
    simular(servidor(CARGADO, { ...ACTIVO, estado: 'egresado' }))
    await abrir()
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '1' } })
    escribirMatricula('90000001')
    const aviso = await screen.findByText(
      /Es egresado: este documento solo se emite a alumnos activos/,
    )
    expect(aviso).toHaveClass('error')
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '2' } })
    expect(await screen.findByText('Egresado.')).toHaveClass('ok')
  })

  it('a un activo le avisa que la terminación espera a que sea egresado', async () => {
    simular(servidor(CARGADO, ACTIVO))
    await abrir()
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '1' } })
    escribirMatricula('90000001')
    expect(await screen.findByText(/En el padrón: activo/)).toHaveClass('ok')
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '2' } })
    expect(await screen.findByText(/Sigue como alumno activo/)).toHaveClass('error')
  })

  it('a una baja le avisa que ningún documento se puede emitir', async () => {
    simular(servidor(CARGADO, { ...ACTIVO, estado: 'baja' }))
    await abrir()
    for (const tipo of ['1', '2']) {
      fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: tipo } })
      escribirMatricula('90000001')
      expect(await screen.findByText(/Está dado de baja/)).toHaveClass('error')
    }
  })

  it('una matrícula que no está registrada, con padrón, avisa para un documento normal', async () => {
    simular(servidor(CARGADO, null))
    await abrir()
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '1' } })
    escribirMatricula('29999999')
    expect(await screen.findByText(/No aparece en el padrón de estudiantes activos/)).toHaveClass(
      'error',
    )
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '2' } })
    expect(await screen.findByText(/se presume egresado, así que se puede emitir/)).toHaveClass(
      'ok',
    )
  })

  it('sin padrón cargado no dice nada y todo sigue como siempre', async () => {
    simular(servidor({ cargado: false, ciclo: '', fecha: '' }, null))
    await abrir()
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '1' } })
    escribirMatricula('29999999')
    await waitFor(() => expect(screen.getByLabelText('Matrícula')).toHaveValue('29999999'))
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('el rechazo del servidor sale junto a la matrícula', async () => {
    simular((m, r, c) =>
      m === 'POST'
        ? json({ alumno: { matricula: ['Está dado de baja: solo se emite a egresados.'] } }, 400)
        : servidor({ cargado: false, ciclo: '', fecha: '' }, null)(m, r, c),
    )
    await abrir()
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: '2' } })
    fireEvent.change(screen.getByLabelText('Matrícula'), { target: { value: '90000001' } })
    fireEvent.change(screen.getByLabelText('Nombre completo'), { target: { value: 'ANA' } })
    fireEvent.change(screen.getByLabelText(/^Carrera/), {
      target: { value: 'Ingeniería Mecánica Eléctrica' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Revisar la hoja' }))
    expect(
      await screen.findByText(/Está dado de baja: solo se emite a egresados/),
    ).toBeInTheDocument()
  })
})

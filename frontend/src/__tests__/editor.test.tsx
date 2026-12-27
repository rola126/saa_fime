import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { CampoGestion, TipoGestion, VistaPrevia } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import TiposDocumento from '../pages/administracion/TiposDocumento'
import { parseBloques, parseInline, sinEntidades } from '../utils/marcado'
import { claveDesdeEtiqueta } from '../utils/texto'

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ perfil: { username: 'admin', es_admin: true } }),
}))

type Responder = (metodo: string, ruta: string, cuerpo: Record<string, unknown>) => Response

interface Llamada {
  metodo: string
  ruta: string
  cuerpo: Record<string, unknown>
}

const json = (cuerpo: unknown, status = 200): Response =>
  new Response(JSON.stringify(cuerpo), { status })

/** Simula la API y devuelve las llamadas que no son GET. */
function simular(responder: Responder) {
  const llamadas: Llamada[] = []
  vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
    const ruta = String(entrada).replace(/^\/api/, '')
    const metodo = init?.method ?? 'GET'
    const cuerpo = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : {}
    if (metodo !== 'GET') llamadas.push({ metodo, ruta, cuerpo })
    return Promise.resolve(responder(metodo, ruta, cuerpo))
  })
  return llamadas
}

const pintar = (pagina: ReactNode) => render(<Avisos>{pagina}</Avisos>)

const campo = (extra: Partial<CampoGestion> = {}): CampoGestion => ({
  id: 10,
  tipo_documento: 1,
  clave: 'semestre',
  etiqueta: 'Semestre',
  tipo: 'texto',
  opciones: '',
  requerido: true,
  valor_inicial: '',
  orden: 1,
  ...extra,
})

const CAMPOS = [
  campo(),
  campo({ id: 11, clave: 'motivo', etiqueta: 'Motivo', requerido: false, orden: 2 }),
]

const tipo = (extra: Partial<TipoGestion> = {}): TipoGestion => ({
  id: 1,
  clave: '01',
  nombre: 'Constancia de Estudios',
  formato: 'oficial',
  folio_prefijo: 'SACAD',
  puesto_firmante: null,
  firmante: { nombre: '', cargo: 'Director de la Facultad' },
  activo: true,
  lleva_pago: true,
  acepta_planes_inactivos: false,
  para_bajas: false,
  sin_adeudos: false,
  en_linea: false,
  documentos: 0,
  cuerpo: 'Se hace constar que {nombre} cursa el {semestre}.',
  campos: CAMPOS,
  variables: [
    { clave: 'semestre', descripcion: 'Semestre', campo: true },
    { clave: 'motivo', descripcion: 'Motivo', campo: true },
    { clave: 'nombre', descripcion: 'Nombre del alumno', campo: false },
    { clave: 'matricula', descripcion: 'Matrícula', campo: false },
  ],
  de_fabrica: false,
  ...extra,
})

const VISTA: VistaPrevia = {
  titulo: 'CONSTANCIA DE ESTUDIOS',
  texto: 'Se hace constar que JUAN PÉREZ cursa el 5.',
  firmante: { nombre: '', cargo: 'Director de la Facultad' },
}

/** Responde a lo habitual: la lista, la vista previa y los guardados. */
type Parcial = (
  metodo: string,
  ruta: string,
  cuerpo: Record<string, unknown>,
) => Response | undefined

function servidor(estado: { tipo: TipoGestion }, extra?: Parcial): Responder {
  return (m, r, c) => {
    const otro = extra?.(m, r, c)
    if (otro) return otro
    if (m === 'GET' && r === '/gestion/tipos/') return json([estado.tipo])
    if (m === 'GET' && r === `/gestion/tipos/${estado.tipo.id}/`) return json(estado.tipo)
    if (m === 'POST' && r.endsWith('/vista-previa/')) return json(VISTA)
    return json({}, 404)
  }
}

async function abrirEditor() {
  fireEvent.click(
    await screen.findByRole('button', {
      name: 'Editar el texto y los campos de Constancia de Estudios',
    }),
  )
  return within(
    await screen.findByRole('dialog', { name: 'Texto y campos: Constancia de Estudios' }),
  )
}

const hojaDeTexto = (editor: ReturnType<typeof within>) =>
  editor.getByLabelText('Texto de la hoja', { selector: 'textarea' }) as HTMLTextAreaElement

beforeEach(() => {
  // jsdom no trae confirm(): se define para poder espiarlo.
  window.confirm = () => true
})

afterEach(() => {
  vi.restoreAllMocks()
  vi.useRealTimers()
})

describe('marcado de la vista previa', () => {
  it('quita las entidades que escapa el servidor', () => {
    expect(sinEntidades('A &amp; B &lt;i&gt;')).toBe('A & B <i>')
  })

  it('arma negrita, cursiva, subrayado y saltos anidados', () => {
    expect(parseInline('Hola <b>mundo <i>feliz</i></b><br/>fin')).toEqual([
      { tipo: 'texto', texto: 'Hola ' },
      {
        tipo: 'b',
        hijos: [
          { tipo: 'texto', texto: 'mundo ' },
          { tipo: 'i', hijos: [{ tipo: 'texto', texto: 'feliz' }] },
        ],
      },
      { tipo: 'br' },
      { tipo: 'texto', texto: 'fin' },
    ])
  })

  it('cierra las marcas que quedaron abiertas y no inventa HTML', () => {
    expect(parseInline('<u>subrayado <script>')).toEqual([
      {
        tipo: 'u',
        hijos: [{ tipo: 'texto', texto: 'subrayado <script>' }],
      },
    ])
  })

  it('reconoce los bloques de ficha, destacados, subtítulo y párrafo', () => {
    const bloques = parseBloques(
      [
        '# Datos',
        '| Matrícula | 123 |\n| Carrera | ISC |',
        '! Folio | CE-1',
        '> JUAN PÉREZ\n> Matrícula 123',
        'Un párrafo\ncon dos líneas',
      ].join('\n\n'),
    )
    expect(bloques.map((b) => b.tipo)).toEqual([
      'subtitulo',
      'tabla',
      'destacados',
      'ficha',
      'parrafo',
    ])
    const tabla = bloques[1]
    expect(tabla.tipo === 'tabla' && tabla.filas).toHaveLength(2)
    const ficha = bloques[3]
    expect(ficha.tipo === 'ficha' && ficha.nombre).toBe('JUAN PÉREZ')
  })
})

describe('claveDesdeEtiqueta', () => {
  it('convierte la etiqueta en una clave válida', () => {
    expect(claveDesdeEtiqueta('Fecha de salida')).toBe('fecha_de_salida')
    expect(claveDesdeEtiqueta('  Número / Año ')).toBe('numero_ano')
    expect(claveDesdeEtiqueta('1er semestre')).toBe('c_1er_semestre')
    expect(claveDesdeEtiqueta('a'.repeat(60))).toHaveLength(40)
  })
})

describe('Editor de texto y campos', () => {
  it('abre con el texto guardado, las variables y la vista previa', async () => {
    simular(servidor({ tipo: tipo() }))
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    expect(hojaDeTexto(editor).value).toBe('Se hace constar que {nombre} cursa el {semestre}.')
    expect(editor.getByRole('button', { name: '{semestre}' })).toBeInTheDocument()
    expect(editor.getByRole('button', { name: '{matricula}' })).toBeInTheDocument()
    expect(
      await editor.findByText('Se hace constar que JUAN PÉREZ cursa el 5.', {}, { timeout: 3000 }),
    ).toBeInTheDocument()
    expect(editor.getByText('CONSTANCIA DE ESTUDIOS')).toBeInTheDocument()
  })

  it('una variable se escribe donde está el cursor', async () => {
    simular(servidor({ tipo: tipo({ cuerpo: 'Hola , bienvenido' }) }))
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    const area = hojaDeTexto(editor)
    area.setSelectionRange(5, 5)
    fireEvent.click(editor.getByRole('button', { name: '{nombre}' }))
    expect(area.value).toBe('Hola {nombre}, bienvenido')
  })

  it('Negrita rodea lo seleccionado', async () => {
    simular(servidor({ tipo: tipo({ cuerpo: 'Hola mundo' }) }))
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    const area = hojaDeTexto(editor)
    area.setSelectionRange(5, 10)
    fireEvent.click(editor.getByRole('button', { name: 'Negrita' }))
    expect(area.value).toBe('Hola <b>mundo</b>')
  })

  it('escribir no le quita el foco al texto', async () => {
    simular(servidor({ tipo: tipo() }))
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    const area = hojaDeTexto(editor)
    area.focus()
    fireEvent.change(area, { target: { value: 'Otro texto' } })
    fireEvent.change(area, { target: { value: 'Otro texto más' } })
    expect(document.activeElement).toBe(area)
  })

  it('la vista previa espera a que se deje de escribir y manda el texto actual', async () => {
    const llamadas = simular(servidor({ tipo: tipo() }))
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    const area = hojaDeTexto(editor)
    fireEvent.change(area, { target: { value: 'Uno' } })
    fireEvent.change(area, { target: { value: 'Uno dos' } })
    await waitFor(
      () => expect(llamadas.filter((l) => l.ruta.endsWith('/vista-previa/'))).toHaveLength(1),
      { timeout: 3000 },
    )
    expect(llamadas[0]).toEqual({
      metodo: 'POST',
      ruta: '/gestion/tipos/1/vista-previa/',
      cuerpo: { cuerpo: 'Uno dos' },
    })
  })

  it('los errores del texto salen todos y bloquean Guardar texto', async () => {
    simular(
      servidor({ tipo: tipo() }, (m, r) =>
        m === 'POST' && r.endsWith('/vista-previa/')
          ? json({ cuerpo: ['La variable {foo} no existe.', 'Falta cerrar una llave.'] }, 400)
          : undefined,
      ),
    )
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    fireEvent.change(hojaDeTexto(editor), { target: { value: 'Hola {foo' } })
    expect(
      await editor.findByText('La variable {foo} no existe.', {}, { timeout: 3000 }),
    ).toBeInTheDocument()
    expect(editor.getByText('Falta cerrar una llave.')).toBeInTheDocument()
    expect(editor.getByRole('button', { name: 'Guardar texto' })).toBeDisabled()
    expect(editor.getByRole('button', { name: 'Ver PDF de ejemplo' })).toBeDisabled()
  })

  it('Guardar texto manda solo el cuerpo y avisa', async () => {
    const estado = { tipo: tipo() }
    const llamadas = simular(
      servidor(estado, (m, _r, c) => {
        if (m !== 'PATCH') return undefined
        estado.tipo = { ...estado.tipo, cuerpo: String(c.cuerpo) }
        return json(estado.tipo)
      }),
    )
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    const guardar = editor.getByRole('button', { name: 'Guardar texto' })
    expect(guardar).toBeDisabled() // sin cambios
    fireEvent.change(hojaDeTexto(editor), { target: { value: 'Texto nuevo para {nombre}' } })
    await waitFor(() => expect(guardar).toBeEnabled())
    fireEvent.click(guardar)
    expect(await screen.findByText(/Se guardó el texto/)).toBeInTheDocument()
    expect(llamadas.filter((l) => l.metodo === 'PATCH')).toEqual([
      {
        metodo: 'PATCH',
        ruta: '/gestion/tipos/1/',
        cuerpo: { cuerpo: 'Texto nuevo para {nombre}' },
      },
    ])
    await waitFor(() => expect(guardar).toBeDisabled())
  })

  it('Descartar cambios regresa al texto guardado', async () => {
    simular(servidor({ tipo: tipo() }))
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    fireEvent.change(hojaDeTexto(editor), { target: { value: 'Otra cosa' } })
    fireEvent.click(editor.getByRole('button', { name: 'Descartar cambios' }))
    expect(hojaDeTexto(editor).value).toBe('Se hace constar que {nombre} cursa el {semestre}.')
  })

  it('al cerrar con cambios sin guardar pregunta, y si se niega no cierra', async () => {
    simular(servidor({ tipo: tipo() }))
    const confirmar = vi.fn(() => false)
    window.confirm = confirmar
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    fireEvent.change(hojaDeTexto(editor), { target: { value: 'Otra cosa' } })
    fireEvent.click(editor.getByRole('button', { name: 'Cerrar panel' }))
    expect(confirmar).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('dialog', { name: /Texto y campos/ })).toBeInTheDocument()
    confirmar.mockReturnValue(true)
    fireEvent.click(editor.getByRole('button', { name: 'Cerrar panel' }))
    expect(screen.queryByRole('dialog', { name: /Texto y campos/ })).not.toBeInTheDocument()
  })

  it('sin cambios cierra sin preguntar', async () => {
    simular(servidor({ tipo: tipo() }))
    const confirmar = vi.fn(() => false)
    window.confirm = confirmar
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    fireEvent.click(editor.getByRole('button', { name: 'Cerrar panel' }))
    expect(confirmar).not.toHaveBeenCalled()
    expect(screen.queryByRole('dialog', { name: /Texto y campos/ })).not.toBeInTheDocument()
  })

  it('Ver PDF de ejemplo pide el PDF con el texto actual y lo abre en otra pestaña', async () => {
    const ventana = { location: { href: '' }, close: vi.fn() }
    vi.spyOn(window, 'open').mockReturnValue(ventana as unknown as Window)
    URL.createObjectURL = vi.fn(() => 'blob:ejemplo')
    URL.revokeObjectURL = vi.fn()
    const llamadas = simular(
      servidor({ tipo: tipo() }, (m, r) =>
        m === 'POST' && r.endsWith('/vista-previa-pdf/')
          ? new Response('%PDF-1.4', { status: 200 })
          : undefined,
      ),
    )
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    fireEvent.change(hojaDeTexto(editor), { target: { value: 'Borrador {nombre}' } })
    fireEvent.click(editor.getByRole('button', { name: 'Ver PDF de ejemplo' }))
    await waitFor(() => expect(ventana.location.href).toBe('blob:ejemplo'))
    expect(llamadas.find((l) => l.ruta.endsWith('/vista-previa-pdf/'))).toEqual({
      metodo: 'POST',
      ruta: '/gestion/tipos/1/vista-previa-pdf/',
      cuerpo: { cuerpo: 'Borrador {nombre}' },
    })
  })

  it('si el navegador bloquea la ventana del PDF lo dice', async () => {
    vi.spyOn(window, 'open').mockReturnValue(null)
    simular(servidor({ tipo: tipo() }))
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    fireEvent.click(editor.getByRole('button', { name: 'Ver PDF de ejemplo' }))
    expect(await editor.findByText(/bloqueó la ventana del PDF/)).toBeInTheDocument()
  })
})

describe('Campos del documento', () => {
  it('lista los campos en orden con su clave y si son obligatorios', async () => {
    simular(servidor({ tipo: tipo() }))
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    const lista = within(editor.getByRole('region', { name: 'Campos que se capturan' }))
    expect(lista.getByText('Semestre')).toBeInTheDocument()
    expect(lista.getByText('Obligatorio')).toBeInTheDocument()
    expect(lista.getByText('Opcional')).toBeInTheDocument()
    expect(lista.getByRole('button', { name: 'Subir el campo Semestre' })).toBeDisabled()
    expect(lista.getByRole('button', { name: 'Bajar el campo Motivo' })).toBeDisabled()
  })

  it('bajar un campo manda el nuevo orden y recarga el documento', async () => {
    const estado = { tipo: tipo() }
    const llamadas = simular(
      servidor(estado, (m, r, c) => {
        if (m === 'POST' && r.endsWith('/orden-campos/')) {
          const ids = c.ids as number[]
          estado.tipo = {
            ...estado.tipo,
            campos: ids.map((id) => estado.tipo.campos.find((x) => x.id === id) as CampoGestion),
          }
          return json({})
        }
        return undefined
      }),
    )
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    fireEvent.click(editor.getByRole('button', { name: 'Bajar el campo Semestre' }))
    expect(await screen.findByText('Se cambió el orden de los campos.')).toBeInTheDocument()
    expect(llamadas.find((l) => l.ruta.endsWith('/orden-campos/'))?.cuerpo).toEqual({
      ids: [11, 10],
    })
    await waitFor(() =>
      expect(editor.getByRole('button', { name: 'Subir el campo Semestre' })).toBeEnabled(),
    )
  })

  it('agregar un campo propone la clave desde la etiqueta y la manda', async () => {
    const estado = { tipo: tipo() }
    const llamadas = simular(
      servidor(estado, (m, r, c) => {
        if (m === 'POST' && r === '/gestion/campos/') {
          const nuevo = campo({ id: 12, clave: String(c.clave), etiqueta: String(c.etiqueta) })
          estado.tipo = { ...estado.tipo, campos: [...estado.tipo.campos, nuevo] }
          return json(nuevo, 201)
        }
        return undefined
      }),
    )
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    fireEvent.click(editor.getByRole('button', { name: 'Agregar campo' }))
    const formulario = within(editor.getByRole('form', { name: 'Nuevo campo' }))
    fireEvent.change(formulario.getByLabelText('Etiqueta'), {
      target: { value: 'Fecha de salida' },
    })
    expect(formulario.getByLabelText('Clave')).toHaveValue('fecha_de_salida')
    fireEvent.change(formulario.getByLabelText('Tipo de dato'), { target: { value: 'fecha' } })
    fireEvent.click(formulario.getByRole('button', { name: 'Guardar campo' }))
    expect(await screen.findByText('Se agregó el campo «Fecha de salida».')).toBeInTheDocument()
    expect(llamadas.find((l) => l.ruta === '/gestion/campos/')?.cuerpo).toEqual({
      tipo_documento: 1,
      clave: 'fecha_de_salida',
      etiqueta: 'Fecha de salida',
      tipo: 'fecha',
      opciones: '',
      requerido: true,
      valor_inicial: '',
    })
    expect(await editor.findByText('Fecha de salida')).toBeInTheDocument()
  })

  it('una clave a mano ya no se pisa al seguir escribiendo la etiqueta', async () => {
    simular(servidor({ tipo: tipo() }))
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    fireEvent.click(editor.getByRole('button', { name: 'Agregar campo' }))
    const formulario = within(editor.getByRole('form', { name: 'Nuevo campo' }))
    fireEvent.change(formulario.getByLabelText('Clave'), { target: { value: 'mi_clave' } })
    fireEvent.change(formulario.getByLabelText('Etiqueta'), { target: { value: 'Otra cosa' } })
    expect(formulario.getByLabelText('Clave')).toHaveValue('mi_clave')
  })

  it('«Elegir de una lista» pide las opciones', async () => {
    simular(servidor({ tipo: tipo() }))
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    fireEvent.click(editor.getByRole('button', { name: 'Agregar campo' }))
    const formulario = within(editor.getByRole('form', { name: 'Nuevo campo' }))
    expect(formulario.queryByLabelText('Opciones')).not.toBeInTheDocument()
    fireEvent.change(formulario.getByLabelText('Tipo de dato'), { target: { value: 'eleccion' } })
    expect(formulario.getByLabelText('Opciones')).toBeInTheDocument()
  })

  it('el error del servidor sale junto a la clave y el formulario sigue abierto', async () => {
    simular(
      servidor({ tipo: tipo() }, (m, r) =>
        m === 'POST' && r === '/gestion/campos/'
          ? json({ clave: ['Ya existe un campo con esa clave.'] }, 400)
          : undefined,
      ),
    )
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    fireEvent.click(editor.getByRole('button', { name: 'Agregar campo' }))
    const formulario = within(editor.getByRole('form', { name: 'Nuevo campo' }))
    fireEvent.change(formulario.getByLabelText('Etiqueta'), { target: { value: 'Semestre' } })
    fireEvent.click(formulario.getByRole('button', { name: 'Guardar campo' }))
    expect(await formulario.findByText('Ya existe un campo con esa clave.')).toBeInTheDocument()
    expect(formulario.getByRole('button', { name: 'Guardar campo' })).toBeEnabled()
  })

  it('al editar, la clave no se cambia y manda solo lo demás por PATCH', async () => {
    const llamadas = simular(
      servidor({ tipo: tipo() }, (m, r) =>
        m === 'PATCH' && r === '/gestion/campos/10/'
          ? json(campo({ etiqueta: 'Grado' }))
          : undefined,
      ),
    )
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    fireEvent.click(editor.getByRole('button', { name: 'Editar el campo Semestre' }))
    const formulario = within(editor.getByRole('form', { name: 'Editar el campo Semestre' }))
    expect(formulario.getByLabelText('Clave')).toBeDisabled()
    fireEvent.change(formulario.getByLabelText('Etiqueta'), { target: { value: 'Grado' } })
    fireEvent.click(formulario.getByRole('button', { name: 'Guardar campo' }))
    expect(await screen.findByText('Se guardó el campo «Grado».')).toBeInTheDocument()
    const parche = llamadas.find((l) => l.metodo === 'PATCH')
    expect(parche?.cuerpo).toEqual({
      etiqueta: 'Grado',
      tipo: 'texto',
      opciones: '',
      requerido: true,
      valor_inicial: '',
    })
  })

  it('con documentos emitidos el tipo de dato no se puede cambiar', async () => {
    const fecha = campo({ id: 12, clave: 'salida', etiqueta: 'Salida', tipo: 'fecha' })
    simular(servidor({ tipo: tipo({ documentos: 3, campos: [fecha] }) }))
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    fireEvent.click(editor.getByRole('button', { name: 'Editar el campo Salida' }))
    const formulario = within(editor.getByRole('form', { name: 'Editar el campo Salida' }))
    expect(formulario.getByLabelText('Tipo de dato')).toBeDisabled()
  })

  it('con documentos emitidos un texto solo alterna con los periodos', async () => {
    simular(servidor({ tipo: tipo({ documentos: 3 }) }))
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    fireEvent.click(editor.getByRole('button', { name: 'Editar el campo Semestre' }))
    const formulario = within(editor.getByRole('form', { name: 'Editar el campo Semestre' }))
    const select = formulario.getByLabelText('Tipo de dato')
    expect(select).toBeEnabled()
    expect(
      within(select)
        .getAllByRole('option')
        .map((o) => o.textContent),
    ).toEqual([
      'Texto corto',
      'Periodo escolar (se calcula con la fecha de expedición)',
      'Periodo vacacional (lo define el administrador)',
    ])
  })

  it('el periodo escolar no pide valor inicial ni obligatoriedad y se guarda obligatorio', async () => {
    const llamadas = simular(
      servidor({ tipo: tipo() }, (m, r) =>
        m === 'POST' && r === '/gestion/campos/' ? json(campo({ id: 12 }), 201) : undefined,
      ),
    )
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    fireEvent.click(editor.getByRole('button', { name: 'Agregar campo' }))
    const formulario = within(editor.getByRole('form', { name: 'Nuevo campo' }))
    fireEvent.change(formulario.getByLabelText('Etiqueta'), { target: { value: 'Periodo' } })
    fireEvent.change(formulario.getByLabelText('Valor inicial'), { target: { value: 'viejo' } })
    fireEvent.click(formulario.getByLabelText('Obligatorio')) // lo apaga
    fireEvent.change(formulario.getByLabelText('Tipo de dato'), { target: { value: 'periodo' } })
    expect(formulario.queryByLabelText('Valor inicial')).not.toBeInTheDocument()
    expect(formulario.queryByLabelText('Obligatorio')).not.toBeInTheDocument()
    expect(formulario.getByText(/El sistema lo pone solo/)).toBeInTheDocument()
    fireEvent.click(formulario.getByRole('button', { name: 'Guardar campo' }))
    await waitFor(() => expect(llamadas.some((l) => l.ruta === '/gestion/campos/')).toBe(true))
    expect(llamadas.find((l) => l.ruta === '/gestion/campos/')?.cuerpo).toMatchObject({
      clave: 'periodo',
      tipo: 'periodo',
      requerido: true,
      valor_inicial: '',
    })
  })

  it('Quitar pide confirmación y borra el campo', async () => {
    const estado = { tipo: tipo() }
    const llamadas = simular(
      servidor(estado, (m) => {
        if (m !== 'DELETE') return undefined
        estado.tipo = { ...estado.tipo, campos: estado.tipo.campos.filter((c) => c.id !== 11) }
        return new Response(null, { status: 204 })
      }),
    )
    const confirmar = vi.fn(() => true)
    window.confirm = confirmar
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    fireEvent.click(editor.getByRole('button', { name: 'Quitar el campo Motivo' }))
    expect(confirmar).toHaveBeenCalledWith('¿Quitar el campo «Motivo»?')
    expect(await screen.findByText('Se quitó «Motivo».')).toBeInTheDocument()
    expect(llamadas).toContainEqual({ metodo: 'DELETE', ruta: '/gestion/campos/11/', cuerpo: {} })
    await waitFor(() =>
      expect(editor.queryByRole('button', { name: 'Quitar el campo Motivo' })).toBeNull(),
    )
  })

  it('si Quitar se cancela no se borra nada', async () => {
    const llamadas = simular(servidor({ tipo: tipo() }))
    window.confirm = () => false
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    fireEvent.click(editor.getByRole('button', { name: 'Quitar el campo Motivo' }))
    expect(llamadas.filter((l) => l.metodo === 'DELETE')).toEqual([])
  })

  it('si el servidor no deja quitar el campo, explica por qué', async () => {
    const motivo = 'El texto de la hoja usa {motivo}: quítalo del texto primero.'
    simular(
      servidor({ tipo: tipo() }, (m) =>
        m === 'DELETE' ? json({ detail: motivo }, 409) : undefined,
      ),
    )
    pintar(<TiposDocumento />)
    const editor = await abrirEditor()
    fireEvent.click(editor.getByRole('button', { name: 'Quitar el campo Motivo' }))
    expect(await screen.findByText(motivo)).toBeInTheDocument()
    expect(editor.getByText('Motivo')).toBeInTheDocument()
  })
})

describe('Documentos nuevos y nombre', () => {
  it('«Nuevo documento» crea uno apagado, avisa y abre su editor', async () => {
    const nuevo = tipo({
      id: 9,
      clave: '09',
      nombre: 'Carta de Pasantía',
      activo: false,
      campos: [],
      cuerpo: 'Texto inicial',
    })
    let creado = false // la lista que devuelve el servidor ya incluye el documento nuevo
    const llamadas = simular((m, r) => {
      if (m === 'GET' && r === '/gestion/tipos/') return json(creado ? [tipo(), nuevo] : [tipo()])
      if (m === 'POST' && r === '/gestion/tipos/') {
        creado = true
        return json(nuevo, 201)
      }
      if (m === 'POST' && r.endsWith('/vista-previa/')) return json(VISTA)
      return json({}, 404)
    })
    pintar(<TiposDocumento />)
    fireEvent.click(await screen.findByRole('button', { name: 'Nuevo documento' }))
    const panel = within(screen.getByRole('dialog', { name: 'Nuevo documento' }))
    fireEvent.change(panel.getByLabelText('Nombre del documento'), {
      target: { value: '  Carta de Pasantía ' },
    })
    fireEvent.change(panel.getByLabelText('Empezar desde'), { target: { value: '1' } })
    fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
    expect(await screen.findByText(/Se creó «Carta de Pasantía»/)).toBeInTheDocument()
    expect(llamadas.find((l) => l.ruta === '/gestion/tipos/')?.cuerpo).toEqual({
      nombre: 'Carta de Pasantía',
      copiar_de: 1,
    })
    expect(
      await screen.findByRole('dialog', { name: 'Texto y campos: Carta de Pasantía' }),
    ).toBeInTheDocument()
    expect(screen.getByText('Apagado')).toBeInTheDocument()
  })

  it('en blanco no manda de dónde copiar, y el error del nombre sale en el formulario', async () => {
    const llamadas = simular((m, r) => {
      if (m === 'GET' && r === '/gestion/tipos/') return json([tipo()])
      if (m === 'POST' && r === '/gestion/tipos/')
        return json({ nombre: ['Ya existe un documento con ese nombre.'] }, 400)
      return json({}, 404)
    })
    pintar(<TiposDocumento />)
    fireEvent.click(await screen.findByRole('button', { name: 'Nuevo documento' }))
    const panel = within(screen.getByRole('dialog', { name: 'Nuevo documento' }))
    fireEvent.change(panel.getByLabelText('Nombre del documento'), {
      target: { value: 'Constancia de Estudios' },
    })
    fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
    expect(await panel.findByText('Ya existe un documento con ese nombre.')).toBeInTheDocument()
    expect(llamadas[0].cuerpo).toEqual({ nombre: 'Constancia de Estudios', copiar_de: null })
  })

  it('Configurar deja cambiar el nombre de un documento propio y lo manda', async () => {
    const llamadas = simular(
      servidor({ tipo: tipo({ nombre: 'Carta X' }) }, (m) =>
        m === 'PATCH' ? json(tipo({ nombre: 'Carta Y' })) : undefined,
      ),
    )
    pintar(<TiposDocumento />)
    fireEvent.click(await screen.findByRole('button', { name: 'Configurar Carta X' }))
    const panel = within(screen.getByRole('dialog', { name: 'Editar Carta X' }))
    fireEvent.change(panel.getByLabelText('Nombre del documento'), {
      target: { value: ' Carta Y ' },
    })
    fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
    await waitFor(() => expect(llamadas).toHaveLength(1))
    expect(llamadas[0].cuerpo).toMatchObject({ nombre: 'Carta Y' })
  })

  it('el nombre de un documento de fábrica no se puede cambiar ni se manda', async () => {
    const llamadas = simular(
      servidor({ tipo: tipo({ de_fabrica: true }) }, (m) =>
        m === 'PATCH' ? json(tipo({ de_fabrica: true })) : undefined,
      ),
    )
    pintar(<TiposDocumento />)
    fireEvent.click(
      await screen.findByRole('button', { name: 'Configurar Constancia de Estudios' }),
    )
    const panel = within(screen.getByRole('dialog', { name: 'Editar Constancia de Estudios' }))
    expect(panel.getByLabelText('Nombre del documento')).toBeDisabled()
    fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
    await waitFor(() => expect(llamadas).toHaveLength(1))
    expect(llamadas[0].cuerpo).not.toHaveProperty('nombre')
  })

  it('cada tarjeta dice si está apagada y cuántos campos tiene', async () => {
    simular(servidor({ tipo: tipo({ activo: false }) }))
    pintar(<TiposDocumento />)
    expect(await screen.findByText('Apagado')).toBeInTheDocument()
    expect(screen.getByText(/2 campos/)).toBeInTheDocument()
  })
})

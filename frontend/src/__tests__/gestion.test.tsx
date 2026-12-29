import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type {
  CarreraGestion,
  GrupoPermisos,
  ModuloGestion,
  Permisos,
  TipoGestion,
  UsuarioGestion,
} from '../api/types'
import Avisos from '../components/administracion/Avisos'
import { NINGUNO } from '../modulos'
import Carreras from '../pages/administracion/Carreras'
import Grupos from '../pages/administracion/Grupos'
import Modulos from '../pages/administracion/Modulos'
import TiposDocumento from '../pages/administracion/TiposDocumento'
import Usuarios from '../pages/administracion/Usuarios'
import { contiene, iniciales } from '../utils/texto'

const { recargar } = vi.hoisted(() => ({ recargar: vi.fn() }))
vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ perfil: { username: 'admin', es_admin: true }, recargar }),
}))

type Responder = (metodo: string, ruta: string, cuerpo: Record<string, unknown>) => Response

interface Llamada {
  metodo: string
  ruta: string
  cuerpo: Record<string, unknown>
}

function json(cuerpo: unknown, status = 200): Response {
  return new Response(JSON.stringify(cuerpo), { status })
}

/** Simula la API; devuelve la lista de llamadas hechas (sin contar los GET). */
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

afterEach(() => {
  vi.restoreAllMocks()
  vi.useRealTimers()
})

/** Lo de documentos de alumnos, como nace una cuenta sin grupo. */
const TODO: Permisos = {
  ...NINGUNO,
  usa_tramites: true,
  usa_mantenimiento: true,
  todos_los_documentos: true,
  puede_cancelar: true,
  ve_todo: true,
  ve_reportes: true,
}

const MODULOS: ModuloGestion[] = [
  {
    clave: 'tramites',
    nombre: 'Trámites',
    descripcion: '',
    activo: true,
    permisos: [
      { clave: 'usa_tramites', etiqueta: 'Entrar a Trámites' },
      { clave: 'todos_los_documentos', etiqueta: 'Emitir todos' },
      { clave: 'puede_cancelar', etiqueta: 'Cancelar documentos' },
    ],
  },
  {
    clave: 'mantenimiento',
    nombre: 'Mantenimiento',
    descripcion: '',
    activo: true,
    permisos: [
      { clave: 'usa_mantenimiento', etiqueta: 'Entrar a Mantenimiento' },
      { clave: 'mantenimiento', etiqueta: 'Atender' },
    ],
  },
]

const SECRETARIAS: GrupoPermisos = {
  ...NINGUNO,
  id: 7,
  nombre: 'Secretarias',
  personas: 1,
  usa_tramites: true,
  puede_cancelar: true,
}

const usuario = (extra: Partial<UsuarioGestion>): UsuarioGestion => ({
  id: 1,
  username: 'sec1',
  first_name: 'Ana',
  last_name: 'López',
  email: 'ana@uadec.edu.mx',
  es_admin: false,
  is_active: true,
  last_login: null,
  documentos: 3,
  usa_codigo: false,
  grupos: [],
  permisos: TODO,
  ...extra,
})

const USUARIOS = [
  usuario({ id: 1, username: 'admin', first_name: '', last_name: '', es_admin: true, email: '' }),
  usuario({ id: 2, username: 'sec1' }),
  usuario({ id: 3, username: 'sec2', first_name: 'Rosa', last_name: 'Díaz', documentos: 1 }),
  usuario({ id: 4, username: 'vieja', first_name: 'Luz', last_name: 'Paz', is_active: false }),
]

describe('texto', () => {
  it('busca sin importar acentos ni mayúsculas', () => {
    expect(contiene('Ana López', 'lopez')).toBe(true)
    expect(contiene('Ana López', ' ANA ')).toBe(true)
    expect(contiene('Ana López', 'diaz')).toBe(false)
  })

  it('saca las iniciales para el avatar', () => {
    expect(iniciales('Ana López Ruiz', 'sec1')).toBe('AL')
    expect(iniciales('', 'admin')).toBe('A')
  })
})

describe('Usuarios', () => {
  const lista: Responder = (metodo, ruta) =>
    metodo !== 'GET'
      ? json({}, 404)
      : ruta === '/gestion/modulos/'
        ? json(MODULOS)
        : ruta === '/gestion/grupos/'
          ? json([SECRETARIAS])
          : ruta === '/gestion/usuarios/'
            ? json(USUARIOS)
            : json({}, 404)

  it('lista a todos con rol, estado y documentos; el propio usuario no se puede apagar', async () => {
    simular(lista)
    pintar(<Usuarios />)
    expect(await screen.findByText('Rosa Díaz')).toBeInTheDocument()
    expect(screen.getAllByText('Administrador').length).toBeGreaterThan(0)
    expect(screen.getByText('tú')).toBeInTheDocument()
    expect(screen.getByRole('switch', { name: 'Cuenta activa de admin' })).toBeDisabled()
    expect(screen.getByRole('switch', { name: 'Cuenta activa de sec1' })).toBeChecked()
    expect(screen.getByRole('switch', { name: 'Cuenta activa de vieja' })).not.toBeChecked()
    expect(screen.getByText(/1 documento ·/)).toBeInTheDocument()
  })

  it('la búsqueda filtra al escribir, sin acentos', async () => {
    simular(lista)
    pintar(<Usuarios />)
    await screen.findByText('Rosa Díaz')
    fireEvent.change(screen.getByLabelText('Buscar usuarios'), { target: { value: 'diaz' } })
    expect(screen.getByText('Rosa Díaz')).toBeInTheDocument()
    expect(screen.queryByText('Ana López')).not.toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Buscar usuarios'), { target: { value: 'zzz' } })
    expect(screen.getByText('Ningún usuario coincide con la búsqueda.')).toBeInTheDocument()
  })

  it('los filtros por rol y estado muestran sus conteos', async () => {
    simular(lista)
    pintar(<Usuarios />)
    await screen.findByText('Rosa Díaz')
    const grupo = within(screen.getByRole('group', { name: 'Filtrar por rol o estado' }))
    expect(grupo.getByRole('button', { name: /Todos 4/ })).toBeInTheDocument()
    expect(grupo.getByRole('button', { name: /Administradores 1/ })).toBeInTheDocument()
    fireEvent.click(grupo.getByRole('button', { name: /Inactivos 1/ }))
    expect(screen.getByText('Luz Paz')).toBeInTheDocument()
    expect(screen.queryByText('Rosa Díaz')).not.toBeInTheDocument()
  })

  it('el interruptor guarda al instante y avisa', async () => {
    const llamadas = simular((m, r, c) =>
      m === 'PATCH' ? json(usuario({ id: 2, is_active: c.is_active as boolean })) : lista(m, r, c),
    )
    pintar(<Usuarios />)
    const interruptor = await screen.findByRole('switch', { name: 'Cuenta activa de sec1' })
    fireEvent.click(interruptor)
    expect(interruptor).not.toBeChecked() // se ve apagado de inmediato
    expect(await screen.findByText('«sec1» ya no puede entrar.')).toBeInTheDocument()
    expect(llamadas).toEqual([
      { metodo: 'PATCH', ruta: '/gestion/usuarios/2/', cuerpo: { is_active: false } },
    ])
  })

  it('si el servidor lo rechaza, el interruptor vuelve y se explica por qué', async () => {
    simular((m, r, c) =>
      m === 'PATCH'
        ? json({ is_active: ['No puedes desactivar tu propia cuenta.'] }, 400)
        : lista(m, r, c),
    )
    pintar(<Usuarios />)
    const interruptor = await screen.findByRole('switch', { name: 'Cuenta activa de sec1' })
    fireEvent.click(interruptor)
    expect(await screen.findByText('No puedes desactivar tu propia cuenta.')).toBeInTheDocument()
    await waitFor(() => expect(interruptor).toBeChecked())
  })

  it('crea un usuario desde el panel y recarga la lista', async () => {
    let creado = false
    const llamadas = simular((m, r, c) => {
      if (m === 'POST') {
        creado = true
        return json(usuario({ id: 9, username: 'nueva' }), 201)
      }
      return creado && r === '/gestion/usuarios/'
        ? json([...USUARIOS, usuario({ id: 9, username: 'nueva' })])
        : lista(m, r, c)
    })
    pintar(<Usuarios />)
    await screen.findByText('Rosa Díaz')
    fireEvent.click(screen.getByRole('button', { name: 'Nuevo usuario' }))
    const panel = within(screen.getByRole('dialog', { name: 'Nuevo usuario' }))
    fireEvent.change(panel.getByLabelText('Usuario'), { target: { value: ' nueva ' } })
    fireEvent.change(panel.getByLabelText('Nombre'), { target: { value: 'Nora' } })
    fireEvent.change(panel.getByLabelText('Rol'), { target: { value: 'admin' } })
    fireEvent.change(panel.getByLabelText(/^Contraseña/), { target: { value: 'Clave-larga-2026' } })
    fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
    expect(await screen.findByText('Se creó el usuario «nueva».')).toBeInTheDocument()
    expect(llamadas[0]).toEqual({
      metodo: 'POST',
      ruta: '/gestion/usuarios/',
      cuerpo: {
        first_name: 'Nora',
        last_name: '',
        email: '',
        es_admin: true,
        password: 'Clave-larga-2026',
        username: 'nueva',
      },
    })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(
      await screen.findByRole('switch', { name: 'Cuenta activa de nueva' }),
    ).toBeInTheDocument()
  })

  it('muestra los errores del servidor junto a su campo y no cierra el panel', async () => {
    simular((m, r, c) =>
      m === 'POST'
        ? json({ password: ['Esta contraseña es demasiado corta.', 'Es muy común.'] }, 400)
        : lista(m, r, c),
    )
    pintar(<Usuarios />)
    await screen.findByText('Rosa Díaz')
    fireEvent.click(screen.getByRole('button', { name: 'Nuevo usuario' }))
    const panel = within(screen.getByRole('dialog'))
    fireEvent.change(panel.getByLabelText('Usuario'), { target: { value: 'x' } })
    fireEvent.change(panel.getByLabelText(/^Contraseña/), { target: { value: 'corta' } })
    fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
    expect(
      await panel.findByText('Esta contraseña es demasiado corta. Es muy común.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })

  it('al editar no se cambia el usuario y la contraseña vacía no se manda', async () => {
    const llamadas = simular((m, r, c) =>
      m === 'PATCH' ? json(usuario({ id: 2 })) : lista(m, r, c),
    )
    pintar(<Usuarios />)
    fireEvent.click(await screen.findByRole('button', { name: 'Editar sec1' }))
    const panel = within(screen.getByRole('dialog', { name: 'Editar a sec1' }))
    expect(panel.getByLabelText('Usuario')).toBeDisabled()
    fireEvent.change(panel.getByLabelText('Nombre'), { target: { value: 'Ana María' } })
    fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
    expect(await screen.findByText('Se guardaron los cambios de «sec1».')).toBeInTheDocument()
    expect(llamadas[0].cuerpo).toEqual({
      first_name: 'Ana María',
      last_name: 'López',
      email: 'ana@uadec.edu.mx',
      es_admin: false,
      is_active: true,
      grupos: [],
    })
  })

  it('a una secretaria se le quitan permisos desde Editar', async () => {
    const llamadas = simular((m, r, c) =>
      m === 'PATCH' ? json(usuario({ id: 2 })) : lista(m, r, c),
    )
    pintar(<Usuarios />)
    fireEvent.click(await screen.findByRole('button', { name: 'Editar sec1' }))
    const panel = within(screen.getByRole('dialog'))
    expect(await panel.findByLabelText('Cancelar documentos')).toBeChecked()
    fireEvent.click(panel.getByLabelText('Cancelar documentos'))
    // sin entrar al módulo, sus demás permisos se van con él
    fireEvent.click(panel.getByLabelText('Entrar a Mantenimiento'))
    expect(panel.queryByLabelText('Atender')).not.toBeInTheDocument()
    fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
    await screen.findByText('Se guardaron los cambios de «sec1».')
    expect(llamadas[0].cuerpo.permisos).toEqual({
      ...TODO,
      puede_cancelar: false,
      usa_mantenimiento: false,
    })
  })

  it('una cuenta nueva nace sin nada; lo que da su grupo sale marcado y se le puede quitar', async () => {
    const llamadas = simular((m, r, c) =>
      m === 'POST' ? json(usuario({ id: 9 }), 201) : lista(m, r, c),
    )
    pintar(<Usuarios />)
    fireEvent.click(await screen.findByRole('button', { name: 'Nuevo usuario' }))
    const panel = within(screen.getByRole('dialog'))
    expect(await panel.findByLabelText('Entrar a Trámites')).not.toBeChecked()
    expect(panel.queryByLabelText('Cancelar documentos')).not.toBeInTheDocument()
    fireEvent.click(await panel.findByLabelText('Secretarias'))
    expect(panel.getByLabelText('Cancelar documentos')).toBeChecked()
    fireEvent.click(panel.getByLabelText('Cancelar documentos'))
    expect(panel.getByLabelText('Cancelar documentos')).not.toBeChecked()
    expect(
      panel.getByText('El grupo Secretarias lo da; a esta persona se le quitó.'),
    ).toBeInTheDocument()
    fireEvent.change(panel.getByLabelText('Usuario'), { target: { value: 'nueva' } })
    fireEvent.change(panel.getByLabelText(/^Contraseña/), { target: { value: 'Clave-larga-2026' } })
    fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
    await screen.findByText('Se creó el usuario «nueva».')
    expect(llamadas[0].cuerpo).toMatchObject({
      grupos: [7],
      permisos: { ...NINGUNO, quitados: ['puede_cancelar'] },
    })
  })

  it('se le quita un formato que da su grupo, y se le puede devolver', async () => {
    const formatos = [
      { id: 1, nombre: 'Constancia' },
      { id: 2, nombre: 'Kárdex' },
      { id: 3, nombre: 'Carta laboral', para_empleados: true },
    ]
    const editar = async (grupo: Partial<GrupoPermisos>, tocar: string[]) => {
      const llamadas = simular((m, r, c) =>
        m === 'PATCH'
          ? json(usuario({ id: 2 }))
          : r === '/gestion/tipos/'
            ? json(formatos)
            : r === '/gestion/grupos/'
              ? json([{ ...SECRETARIAS, ...grupo }])
              : r === '/gestion/usuarios/'
                ? json([usuario({ id: 2, grupos: [7], permisos: NINGUNO })])
                : lista(m, r, c),
      )
      const { unmount } = pintar(<Usuarios />)
      fireEvent.click(await screen.findByRole('button', { name: 'Editar sec1' }))
      const panel = within(screen.getByRole('dialog'))
      expect(await panel.findByLabelText('Emitir Kárdex')).toBeChecked()
      // los de empleados van con su propio permiso
      expect(panel.queryByLabelText('Emitir Carta laboral')).not.toBeInTheDocument()
      for (const etiqueta of tocar) fireEvent.click(panel.getByLabelText(etiqueta))
      const marcado = (e: string) => panel.getByLabelText<HTMLInputElement>(e).checked
      const quedan = ['Emitir todos', 'Emitir Constancia', 'Emitir Kárdex'].map(marcado)
      fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
      await screen.findByText('Se guardaron los cambios de «sec1».')
      unmount()
      const { quitados, documentos, documentos_quitados } = llamadas[0].cuerpo.permisos as Permisos
      return { quedan, quitados, documentos, documentos_quitados }
    }

    // el grupo da todos: quedan los demás, uno por uno
    const todos = { todos_los_documentos: true }
    expect(await editar(todos, ['Emitir Kárdex'])).toEqual({
      quedan: [false, true, false],
      quitados: ['todos_los_documentos'],
      documentos: [1],
      documentos_quitados: [],
    })
    expect(await editar(todos, ['Emitir Kárdex', 'Emitir todos'])).toEqual({
      quedan: [true, true, true],
      quitados: [],
      documentos: [],
      documentos_quitados: [],
    })
    // el grupo los da uno por uno: se anota solo el quitado
    const sueltos = { documentos: [1, 2] }
    expect(await editar(sueltos, ['Emitir Kárdex'])).toEqual({
      quedan: [false, true, false],
      quitados: [],
      documentos: [],
      documentos_quitados: [2],
    })
    expect(await editar(sueltos, ['Emitir Kárdex', 'Emitir Kárdex'])).toEqual({
      quedan: [false, true, true],
      quitados: [],
      documentos: [],
      documentos_quitados: [],
    })
  })

  it('restablece la contraseña cuando se escribe una nueva', async () => {
    const llamadas = simular((m, r, c) =>
      m === 'PATCH' ? json(usuario({ id: 2 })) : lista(m, r, c),
    )
    pintar(<Usuarios />)
    fireEvent.click(await screen.findByRole('button', { name: 'Editar sec1' }))
    const panel = within(screen.getByRole('dialog'))
    fireEvent.change(panel.getByLabelText(/^Contraseña nueva/), {
      target: { value: 'Otra-clave-2026' },
    })
    fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
    await screen.findByText('Se guardaron los cambios de «sec1».')
    expect(llamadas[0].cuerpo.password).toBe('Otra-clave-2026')
  })

  it('editándote a ti no puedes quitarte el rol ni apagarte', async () => {
    simular(lista)
    pintar(<Usuarios />)
    fireEvent.click(await screen.findByRole('button', { name: 'Editar admin' }))
    const panel = within(screen.getByRole('dialog'))
    expect(panel.getByLabelText('Rol')).toBeDisabled()
    expect(panel.getByRole('checkbox', { name: /Cuenta activa/ })).toBeDisabled()
  })

  it('Esc cierra el panel sin guardar', async () => {
    const llamadas = simular(lista)
    pintar(<Usuarios />)
    fireEvent.click(await screen.findByRole('button', { name: 'Editar sec1' }))
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(llamadas).toEqual([])
  })

  it('se actualiza sola cada cierto tiempo', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
    const f = vi
      .spyOn(globalThis, 'fetch')
      .mockImplementation(() => Promise.resolve(json(USUARIOS)))
    pintar(<Usuarios />)
    await screen.findByText('Rosa Díaz')
    expect(f).toHaveBeenCalledTimes(1)
    vi.advanceTimersByTime(30_000)
    await waitFor(() => expect(f).toHaveBeenCalledTimes(2))
  })
})

const carrera = (extra: Partial<CarreraGestion> = {}): CarreraGestion => ({
  id: 1,
  nombre: 'Ingeniería Biomédica',
  siglas: 'IB',
  activa: true,
  planes: [
    { id: 10, carrera: 1, clave: '937', duracion_semestres: 9, activo: true },
    { id: 11, carrera: 1, clave: 'A33', duracion_semestres: 10, activo: false },
  ],
  ...extra,
})

const CARRERAS = [
  carrera(),
  carrera({ id: 2, nombre: 'Ingeniería Mecatrónica', siglas: 'IMTC', planes: [] }),
]

describe('Módulos y grupos', () => {
  it('apaga un módulo al instante y actualiza el menú', async () => {
    const llamadas = simular((m) =>
      m === 'PATCH' ? json({ ...MODULOS[1], activo: false }) : json(MODULOS),
    )
    pintar(<Modulos />)
    fireEvent.click(await screen.findByRole('switch', { name: 'Módulo Mantenimiento' }))
    expect(
      await screen.findByText('Se apagó Mantenimiento. Sus datos se conservan.'),
    ).toBeInTheDocument()
    expect(llamadas).toEqual([
      { metodo: 'PATCH', ruta: '/gestion/modulos/mantenimiento/', cuerpo: { activo: false } },
    ])
    expect(recargar).toHaveBeenCalled()
  })

  it('crea un grupo solo con lo que se marca', async () => {
    const llamadas = simular((m, r) =>
      m === 'POST' ? json({}, 201) : r === '/gestion/modulos/' ? json(MODULOS) : json([]),
    )
    pintar(<Grupos />)
    fireEvent.click(await screen.findByRole('button', { name: 'Nuevo grupo' }))
    const panel = within(screen.getByRole('dialog'))
    fireEvent.change(panel.getByLabelText('Nombre'), { target: { value: 'Vigilancia' } })
    fireEvent.click(await panel.findByLabelText('Entrar a Mantenimiento'))
    fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
    await screen.findByText('Se guardó el grupo «Vigilancia».')
    expect(llamadas[0].cuerpo).toEqual({
      ...NINGUNO,
      nombre: 'Vigilancia',
      usa_mantenimiento: true,
    })
  })

  it('usa botones rápidos y búsqueda en permisos por módulo, y copia permisos de otro usuario', async () => {
    const compa = usuario({
      id: 5,
      username: 'maria',
      first_name: 'María',
      last_name: 'Solís',
      grupos: [7],
      grupos_nombres: ['Secretarias'],
      permisos: NINGUNO,
    })
    const llamadas = simular((m, r) =>
      m === 'POST'
        ? json(usuario({ id: 9 }), 201)
        : r === '/gestion/usuarios/'
          ? json([compa])
          : r === '/gestion/grupos/'
            ? json([SECRETARIAS])
            : r === '/gestion/modulos/'
              ? json(MODULOS)
              : json([]),
    )
    pintar(<Usuarios />)
    expect(await screen.findByText('Secretarias')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Nuevo usuario' }))
    const panel = within(screen.getByRole('dialog'))
    fireEvent.change(panel.getByLabelText(/Copiar permisos de otra persona/), {
      target: { value: '5' },
    })
    expect(
      await panel.findByText(/Se copiaron los grupos y permisos de María Solís/),
    ).toBeInTheDocument()
    // Botón rápido «Todo» en Mantenimiento
    fireEvent.click(await panel.findByRole('button', { name: 'Todo en Mantenimiento' }))
    // Buscador filtra módulos
    fireEvent.change(panel.getByLabelText('Buscar permiso o módulo'), {
      target: { value: 'mantenimiento' },
    })
    expect(panel.queryByRole('group', { name: 'Trámites' })).not.toBeInTheDocument()
    fireEvent.change(panel.getByLabelText('Usuario'), { target: { value: 'lucia' } })
    fireEvent.change(panel.getByLabelText(/^Contraseña/), { target: { value: 'Clave-larga-2026' } })
    fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
    await screen.findByText('Se creó el usuario «lucia».')
    expect(llamadas[0].cuerpo).toMatchObject({
      grupos: [7],
      permisos: { ...NINGUNO, usa_mantenimiento: true, mantenimiento: true },
    })
  })

  it('abre la guía de grupos recomendados y gestiona integrantes desde Personas', async () => {
    const PLANTILLA = {
      clave: 'caja',
      nombre: 'Caja',
      quien: 'Encargado de caja',
      resumen: 'Valida pagos y corte.',
      segregacion: 'No concilia el banco.',
      permisos: { ...NINGUNO, usa_pagos: true, confirma_pagos: true },
      grupo_id: null,
      coincide: false,
    }
    const llamadas = simular((m, r) =>
      m === 'POST' && r === '/gestion/grupos/aplicar-plantilla/'
        ? json({ creados: ['Caja'], actualizados: [] })
        : m === 'POST' && r === '/gestion/grupos/7/miembros/'
          ? json({ ...SECRETARIAS, miembros: [2], personas: 1 })
          : r === '/gestion/grupos/plantillas/'
            ? json([PLANTILLA])
            : r === '/gestion/grupos/'
              ? json([{ ...SECRETARIAS, miembros: [] }])
              : r === '/gestion/usuarios/'
                ? json([usuario({ id: 2, username: 'sec1', es_admin: false })])
                : r === '/gestion/modulos/'
                  ? json(MODULOS)
                  : json([]),
    )
    pintar(<Grupos />)
    fireEvent.click(await screen.findByRole('button', { name: 'Guía de grupos recomendados' }))
    const guia = within(
      await screen.findByRole('dialog', { name: 'Guía de grupos recomendados FIME' }),
    )
    fireEvent.click(guia.getByRole('button', { name: 'Crear grupo' }))
    expect(await screen.findByText('Grupos creados: Caja.')).toBeInTheDocument()
    fireEvent.click(guia.getByRole('button', { name: 'Cerrar panel' }))

    fireEvent.click(screen.getByRole('button', { name: 'Personas de Secretarias' }))
    const miembros = within(await screen.findByRole('dialog', { name: 'Personas de Secretarias' }))
    fireEvent.click(await miembros.findByLabelText(/sec1/))
    fireEvent.click(miembros.getByRole('button', { name: 'Guardar' }))
    expect(await screen.findByText('«Secretarias»: 1 persona asignada.')).toBeInTheDocument()
    expect(llamadas).toEqual([
      { metodo: 'POST', ruta: '/gestion/grupos/aplicar-plantilla/', cuerpo: { clave: 'caja' } },
      { metodo: 'POST', ruta: '/gestion/grupos/7/miembros/', cuerpo: { usuarios: [2] } },
    ])
  })
})

describe('Carreras', () => {
  const lista: Responder = (m, r) =>
    m === 'GET' && r.startsWith('/gestion/carreras/') ? json(CARRERAS) : json({}, 404)

  it('lista las carreras con sus planes y cuenta todo', async () => {
    simular(lista)
    pintar(<Carreras />)
    expect(await screen.findByText('Plan 937')).toBeInTheDocument()
    expect(screen.getByText('2 carreras · 2 planes')).toBeInTheDocument()
    expect(screen.getByText(/Sin planes/)).toBeInTheDocument()
    expect(
      screen.getByRole('switch', { name: 'Plan A33 activo en Ingeniería Biomédica' }),
    ).not.toBeChecked()
  })

  it('busca por nombre, siglas o clave de plan', async () => {
    simular(lista)
    pintar(<Carreras />)
    await screen.findByText('Plan 937')
    fireEvent.change(screen.getByLabelText('Buscar carreras'), { target: { value: 'a33' } })
    expect(screen.getByText('Plan A33')).toBeInTheDocument()
    expect(screen.queryByText('Ingeniería Mecatrónica')).not.toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Buscar carreras'), { target: { value: 'imtc' } })
    expect(screen.getByText('Ingeniería Mecatrónica')).toBeInTheDocument()
    expect(screen.queryByText('Plan 937')).not.toBeInTheDocument()
  })

  it('apagar un plan se guarda al instante', async () => {
    const llamadas = simular((m, r, c) =>
      m === 'PATCH'
        ? json({ id: 10, carrera: 1, clave: '937', duracion_semestres: 9, activo: false })
        : lista(m, r, c),
    )
    pintar(<Carreras />)
    const interruptor = await screen.findByRole('switch', {
      name: 'Plan 937 activo en Ingeniería Biomédica',
    })
    fireEvent.click(interruptor)
    expect(interruptor).not.toBeChecked()
    expect(await screen.findByText('El plan 937 ya no se ofrece.')).toBeInTheDocument()
    expect(llamadas).toEqual([
      { metodo: 'PATCH', ruta: '/gestion/planes/10/', cuerpo: { activo: false } },
    ])
  })

  it('apagar una carrera conserva sus planes en pantalla', async () => {
    simular((m, r, c) =>
      m === 'PATCH' ? json({ ...carrera({ activa: false }), planes: [] }) : lista(m, r, c),
    )
    pintar(<Carreras />)
    fireEvent.click(
      await screen.findByRole('switch', { name: 'Carrera activa: Ingeniería Biomédica' }),
    )
    expect(
      await screen.findByText('«Ingeniería Biomédica» ya no se ofrece al emitir.'),
    ).toBeInTheDocument()
    expect(screen.getByText('Plan 937')).toBeInTheDocument()
  })

  it('crea una carrera y muestra el error de nombre repetido', async () => {
    let intento = 0
    const llamadas = simular((m, r, c) => {
      if (m !== 'POST') return lista(m, r, c)
      intento += 1
      return intento === 1
        ? json({ nombre: ['Ya existe una carrera con ese nombre.'] }, 400)
        : json(carrera({ id: 3, nombre: 'Nueva' }), 201)
    })
    pintar(<Carreras />)
    await screen.findByText('Plan 937')
    fireEvent.click(screen.getByRole('button', { name: 'Nueva carrera' }))
    const panel = within(screen.getByRole('dialog', { name: 'Nueva carrera' }))
    fireEvent.change(panel.getByLabelText('Nombre'), { target: { value: 'Ingeniería Biomédica' } })
    fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
    expect(await panel.findByText('Ya existe una carrera con ese nombre.')).toBeInTheDocument()
    fireEvent.change(panel.getByLabelText('Nombre'), { target: { value: 'Nueva' } })
    fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
    expect(await screen.findByText('Se creó la carrera «Nueva».')).toBeInTheDocument()
    expect(llamadas[1].cuerpo).toEqual({ nombre: 'Nueva', siglas: '', activa: true })
  })

  it('agrega un plan a la carrera elegida', async () => {
    const llamadas = simular((m, r, c) =>
      m === 'POST'
        ? json({ id: 20, carrera: 2, clave: 'B2', duracion_semestres: 10, activo: true }, 201)
        : lista(m, r, c),
    )
    pintar(<Carreras />)
    fireEvent.click(
      await screen.findByRole('button', { name: 'Agregar un plan a Ingeniería Mecatrónica' }),
    )
    const panel = within(
      screen.getByRole('dialog', { name: 'Nuevo plan de Ingeniería Mecatrónica' }),
    )
    fireEvent.change(panel.getByLabelText('Clave del plan'), { target: { value: ' B2 ' } })
    fireEvent.change(panel.getByLabelText('Duración (semestres)'), { target: { value: '10' } })
    fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
    expect(
      await screen.findByText('Se agregó el plan B2 a Ingeniería Mecatrónica.'),
    ).toBeInTheDocument()
    expect(llamadas[0]).toEqual({
      metodo: 'POST',
      ruta: '/gestion/planes/',
      cuerpo: { duracion_semestres: 10, activo: true, carrera: 2, clave: 'B2' },
    })
  })

  it('al editar un plan la clave queda fija y solo se manda duración y estado', async () => {
    const llamadas = simular((m, r, c) =>
      m === 'PATCH'
        ? json({ id: 10, carrera: 1, clave: '937', duracion_semestres: 8, activo: true })
        : lista(m, r, c),
    )
    pintar(<Carreras />)
    fireEvent.click(
      await screen.findByRole('button', { name: 'Editar el plan 937 de Ingeniería Biomédica' }),
    )
    const panel = within(screen.getByRole('dialog'))
    expect(panel.getByLabelText('Clave del plan')).toBeDisabled()
    fireEvent.change(panel.getByLabelText('Duración (semestres)'), { target: { value: '8' } })
    fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
    await screen.findByText('Se guardó el plan 937 de Ingeniería Biomédica.')
    expect(llamadas[0].cuerpo).toEqual({ duracion_semestres: 8, activo: true })
  })
})

const tipo = (extra: Partial<TipoGestion> = {}): TipoGestion => ({
  id: 1,
  clave: '01',
  nombre: 'Constancia de Estudios',
  formato: 'oficial',
  folio_prefijo: 'SACAD',
  puesto_firmante: null,
  firmante: { nombre: '', cargo: 'Director' },
  activo: true,
  lleva_pago: true,
  acepta_planes_inactivos: false,
  para_bajas: false,
  sin_adeudos: false,
  en_linea: false,
  documentos: 5,
  cuerpo: 'Hola {nombre}',
  campos: [],
  variables: [],
  de_fabrica: false,
  ...extra,
})

describe('Tipos de documento', () => {
  const TIPOS = [
    tipo(),
    tipo({
      id: 4,
      clave: '04',
      nombre: 'Justificante de Faltas',
      lleva_pago: false,
      documentos: 0,
    }),
  ]
  const lista: Responder = (m, r) =>
    m === 'GET' && r.startsWith('/gestion/tipos/') ? json(TIPOS) : json({}, 404)

  it('muestra cada tipo con sus reglas como interruptores', async () => {
    simular(lista)
    pintar(<TiposDocumento />)
    expect(await screen.findByText('Justificante de Faltas')).toBeInTheDocument()
    expect(
      screen.getByRole('switch', { name: 'Lleva control de pago: Constancia de Estudios' }),
    ).toBeChecked()
    expect(
      screen.getByRole('switch', { name: 'Lleva control de pago: Justificante de Faltas' }),
    ).not.toBeChecked()
    expect(screen.getByText(/5 emitidos/)).toBeInTheDocument()
  })

  it('un interruptor guarda solo esa regla y avisa', async () => {
    const llamadas = simular((m, r, c) =>
      m === 'PATCH' ? json(tipo({ acepta_planes_inactivos: true })) : lista(m, r, c),
    )
    pintar(<TiposDocumento />)
    fireEvent.click(
      await screen.findByRole('switch', { name: 'Acepta egresados: Constancia de Estudios' }),
    )
    expect(await screen.findByText(/acepta egresados activado/)).toBeInTheDocument()
    expect(llamadas).toEqual([
      { metodo: 'PATCH', ruta: '/gestion/tipos/1/', cuerpo: { acepta_planes_inactivos: true } },
    ])
  })

  it('si no se puede quitar el pago, vuelve y dice por qué', async () => {
    const motivo = 'Hay 2 documento(s) de este tipo sin pagar: registra su pago antes.'
    simular((m, r, c) => (m === 'PATCH' ? json({ lleva_pago: [motivo] }, 400) : lista(m, r, c)))
    pintar(<TiposDocumento />)
    const interruptor = await screen.findByRole('switch', {
      name: 'Lleva control de pago: Constancia de Estudios',
    })
    fireEvent.click(interruptor)
    expect(await screen.findByText(motivo)).toBeInTheDocument()
    await waitFor(() => expect(interruptor).toBeChecked())
  })

  const puestos = [{ id: 7, cargo: 'Control Escolar', nombre: 'Luis Paz', es_director: false }]

  it('Configurar edita prefijo y quién firma en un panel', async () => {
    const llamadas = simular((m, r, c) => {
      if (m === 'PATCH') return json(tipo({ folio_prefijo: 'CE' }))
      return r === '/gestion/puestos/' ? json(puestos) : lista(m, r, c)
    })
    pintar(<TiposDocumento />)
    fireEvent.click(
      await screen.findByRole('button', { name: 'Configurar Constancia de Estudios' }),
    )
    const panel = within(screen.getByRole('dialog', { name: 'Editar Constancia de Estudios' }))
    fireEvent.change(panel.getByLabelText('Prefijo del folio'), { target: { value: ' CE ' } })
    await panel.findByRole('option', { name: 'Control Escolar — Luis Paz' })
    fireEvent.change(panel.getByLabelText('Quién firma'), { target: { value: '7' } })
    fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
    expect(await screen.findByText('Se guardó «Constancia de Estudios».')).toBeInTheDocument()
    expect(llamadas[0].cuerpo).toEqual({
      formato: 'oficial',
      folio_prefijo: 'CE',
      puesto_firmante: 7,
    })
  })

  it('el error de un campo sale junto a él', async () => {
    simular((m, r, c) => {
      if (m === 'PATCH') return json({ puesto_firmante: ['Ese puesto ya no existe.'] }, 400)
      return r === '/gestion/puestos/' ? json(puestos) : lista(m, r, c)
    })
    pintar(<TiposDocumento />)
    fireEvent.click(
      await screen.findByRole('button', { name: 'Configurar Constancia de Estudios' }),
    )
    const panel = within(screen.getByRole('dialog'))
    fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
    expect(await panel.findByText('Ese puesto ya no existe.')).toBeInTheDocument()
  })
})

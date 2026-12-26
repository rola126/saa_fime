import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { CarreraGestion, TipoGestion, UsuarioGestion } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import Carreras from '../pages/administracion/Carreras'
import TiposDocumento from '../pages/administracion/TiposDocumento'
import Usuarios from '../pages/administracion/Usuarios'
import { contiene, iniciales } from '../utils/texto'

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ perfil: { username: 'admin', es_admin: true } }),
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
    ruta.startsWith('/gestion/usuarios/') && metodo === 'GET' ? json(USUARIOS) : json({}, 404)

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
      return creado ? json([...USUARIOS, usuario({ id: 9, username: 'nueva' })]) : lista(m, r, c)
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
    })
  })

  it('a una secretaria se le quitan permisos desde Editar', async () => {
    const llamadas = simular((m, r, c) =>
      m === 'PATCH' ? json(usuario({ id: 2 })) : lista(m, r, c),
    )
    pintar(<Usuarios />)
    fireEvent.click(await screen.findByRole('button', { name: 'Editar sec1' }))
    const panel = within(screen.getByRole('dialog'))
    expect(panel.getByLabelText('Cancelar documentos')).toBeChecked()
    fireEvent.click(panel.getByLabelText('Cancelar documentos'))
    fireEvent.click(panel.getByRole('button', { name: 'Guardar' }))
    await screen.findByText('Se guardaron los cambios de «sec1».')
    expect(llamadas[0].cuerpo.permisos).toEqual({
      todos_los_documentos: true,
      documentos: [],
      puede_cancelar: false,
      ve_todo: true,
      ve_reportes: true,
      empleados: false,
      mantenimiento: false,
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

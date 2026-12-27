import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { PeticionDeDatos } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import Alumno from '../pages/Alumno'
import DatosPersonales from '../pages/DatosPersonales'
import Privacidad from '../pages/Privacidad'

let admin = false
vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ perfil: { username: 'enlace', es_admin: admin, modulos: ['privacidad'] } }),
}))

const AVISO = {
  texto: 'Usamos tu nombre.',
  enlace: 'https://ejemplo.mx/aviso',
  publicado: '2026-12-27T18:00:00Z',
}
const PETICION: PeticionDeDatos = {
  id: 3,
  folio: 'DP-0003',
  derecho: 'Corregir un dato',
  detalle: 'Mi segundo apellido es Ruiz.',
  creada: '2026-12-01T18:00:00Z',
  limite: '2026-12-02',
  resultado: '',
  respuesta: '',
  matricula: '25059812',
  nombre: 'ANA PEÑA RUIZ',
  contacto: '',
  registrada_por: '',
  atendida: null,
  atendida_por: '',
}
const PAGINA = {
  alumno: { matricula: '25059812', nombre: 'ANA PEÑA RUIZ', estado: 'activo' },
  privacidad: { aviso: null, correo: 'ana@x.mx', carrera: 'IME', peticiones: [] },
  duracion: 9,
  tipos: [],
  solicitudes: [],
  debe: [],
  al_corriente: false,
  estado_de_cuenta: false,
  cuotas: [],
  fichas: [],
  servicios: [],
}

/** Cada ruta contesta lo suyo; guarda lo que se mandó. */
function abrir(ruta: string, contesta: Record<string, object>) {
  const enviadas: { ruta: string; cuerpo: unknown }[] = []
  vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
    const url = String(entrada).replace('/api', '').split('?')[0]
    const mandado = init?.method === 'POST'
    if (mandado) enviadas.push({ ruta: url, cuerpo: JSON.parse(init.body as string) })
    const cuerpo = contesta[(mandado ? 'POST ' : '') + url] ?? {}
    return Promise.resolve(new Response(JSON.stringify(cuerpo)))
  })
  render(
    <MemoryRouter initialEntries={[ruta]}>
      <Avisos>
        <Routes>
          <Route path="/alumnos" element={<Alumno />} />
          <Route path="/privacidad" element={<Privacidad />} />
          <Route path="/datos-personales/:id?" element={<DatosPersonales />} />
        </Routes>
      </Avisos>
    </MemoryRouter>,
  )
  return enviadas
}

const escribir = (etiqueta: string | RegExp, value: string) =>
  fireEvent.change(screen.getByLabelText(etiqueta), { target: { value } })

afterEach(() => vi.restoreAllMocks())

describe('El aviso de privacidad', () => {
  it('se lee antes de seguir a la página del alumno', async () => {
    const enviadas = abrir('/alumnos', {
      '/portal/': { ...PAGINA, privacidad: { ...PAGINA.privacidad, aviso: AVISO } },
      'POST /privacidad/mis-datos/enterado/': PAGINA,
    })
    expect(await screen.findByText('Usamos tu nombre.')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Tu página' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Ya lo leí, seguir' }))
    expect(await screen.findByRole('heading', { name: 'Tu página' })).toBeInTheDocument()
    expect(enviadas).toEqual([{ ruta: '/privacidad/mis-datos/enterado/', cuerpo: {} }])
  })

  it('lo abre cualquiera, y dice si todavía no hay', async () => {
    abrir('/privacidad', { '/privacidad/aviso/': { aviso: AVISO } })
    expect(await screen.findByRole('link', { name: /de la Universidad/ })).toHaveAttribute(
      'href',
      'https://ejemplo.mx/aviso',
    )
    cleanup()
    abrir('/privacidad', { '/privacidad/aviso/': { aviso: null } })
    expect(await screen.findByText(/Todavía no se publica/)).toBeInTheDocument()
  })

  it('lo publica el administrador, que empieza con una propuesta', async () => {
    const vacio = {
      '/privacidad/peticiones/': { count: 0, results: [] },
      '/privacidad/avisos/': { aviso: null, enterados: 0 },
    }
    abrir('/datos-personales/aviso', vacio)
    expect(await screen.findByText(/Lo publica el administrador/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Publicarlo' })).toBeNull()
    cleanup()

    admin = true
    const enviadas = abrir('/datos-personales/aviso', vacio)
    expect(await screen.findByText(/Este texto es una propuesta/)).toBeInTheDocument()
    expect(screen.getByLabelText('Texto')).toHaveDisplayValue(/es responsable de los datos/)
    escribir('Texto', 'El nuestro.')
    fireEvent.click(screen.getByRole('button', { name: 'Publicarlo' }))
    await waitFor(() =>
      expect(enviadas).toEqual([
        { ruta: '/privacidad/avisos/', cuerpo: { texto: 'El nuestro.', enlace: '' } },
      ]),
    )
    admin = false
  })
})

describe('Lo que piden sobre sus datos', () => {
  it('el alumno lo pide en su página y ahí lee la respuesta', async () => {
    const suya = { ...PETICION, resultado: 'Se hizo', respuesta: 'Ya quedó.' }
    const enviadas = abrir('/alumnos', {
      '/portal/': PAGINA,
      'POST /privacidad/mis-datos/': {
        ...PAGINA,
        privacidad: { ...PAGINA.privacidad, peticiones: [{ ...PETICION, id: 4 }, suya] },
      },
    })
    fireEvent.click(await screen.findByRole('tab', { name: 'Mis datos' }))
    expect(await screen.findByText('ana@x.mx')).toBeInTheDocument()
    fireEvent.click(screen.getByText('Pedir algo sobre mis datos'))
    escribir('¿Qué quieres pedir?', 'rectificacion')
    escribir(/^Explícalo/, 'Mi segundo apellido es Ruiz.')
    fireEvent.click(screen.getByRole('button', { name: 'Enviar' }))
    expect(await screen.findByText('Se hizo: Ya quedó.')).toBeInTheDocument()
    expect(screen.getByText(/a más tardar el 2 dic 2026/)).toBeInTheDocument()
    expect(enviadas[0].cuerpo).toEqual({
      derecho: 'rectificacion',
      detalle: 'Mi segundo apellido es Ruiz.',
    })
  })

  it('quien atiende ve lo vencido y contesta', async () => {
    const enviadas = abrir('/datos-personales/3', {
      '/privacidad/peticiones/': { count: 1, results: [PETICION] },
      '/privacidad/peticiones/3/': PETICION,
    })
    const panel = within(await screen.findByRole('dialog', { name: 'ANA PEÑA RUIZ' }))
    expect(panel.getByText(/Se venció el 2 dic 2026/)).toBeInTheDocument()
    fireEvent.change(panel.getByLabelText('¿Cómo quedó?'), { target: { value: 'hecha' } })
    fireEvent.change(panel.getByLabelText(/^Qué se le contesta/), {
      target: { value: 'Ya quedó.' },
    })
    fireEvent.click(panel.getByRole('button', { name: 'Contestar' }))
    expect(await screen.findByText(/ya lo puede leer en su página/)).toBeInTheDocument()
    expect(enviadas).toEqual([
      {
        ruta: '/privacidad/peticiones/3/atender/',
        cuerpo: { resultado: 'hecha', respuesta: 'Ya quedó.' },
      },
    ])
  })

  it('la de quien viene en persona lleva su matrícula o su nombre, no los dos', async () => {
    const enviadas = abrir('/datos-personales/nueva', {
      '/privacidad/peticiones/': { count: 0, results: [] },
      'POST /privacidad/peticiones/': { ...PETICION, matricula: '' },
    })
    escribir('Nombre completo', 'PERSONA DE FUERA')
    escribir('Matrícula, si tiene', '25059812')
    expect(screen.queryByLabelText('Nombre completo')).toBeNull()
    escribir('Matrícula, si tiene', '')
    escribir('Su teléfono o su correo', '866 000 0000')
    escribir('Qué pide', 'acceso')
    escribir('Con sus palabras', 'Todo')
    fireEvent.click(screen.getByRole('button', { name: 'Anotarla' }))
    expect(await screen.findByText(/Quedó con el folio DP-0003/)).toBeInTheDocument()
    expect(enviadas[0].cuerpo).toEqual({
      nombre: 'PERSONA DE FUERA',
      contacto: '866 000 0000',
      derecho: 'acceso',
      detalle: 'Todo',
    })
  })
})

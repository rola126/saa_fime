import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { CasoAtencionDetalle, Perfil, ResumenAtencion } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import Atencion from '../pages/Atencion'

let perfil: Partial<Perfil>
vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ perfil }) }))

const CASO: CasoAtencionDetalle = {
  id: 3,
  folio: 'AT-0003',
  alumno_matricula: '25059812',
  alumno_nombre: 'ANA PEÑA RUIZ',
  tipo: 'queja',
  categoria: 'tramites',
  asunto: 'Demora en constancia',
  mensaje: 'Llevo tres días esperando.',
  estado: 'abierta',
  asignado_a: null,
  asignado_nombre: '',
  limite: '2026-12-30',
  vencido: false,
  creado: '2026-12-27T15:00:00Z',
  respondido: null,
  cerrado: null,
  respuestas: [],
}

const RESUMEN: ResumenAtencion = {
  abiertos: 1,
  vencidos: 0,
  respondidos: 0,
  dias_promedio: null,
  por_categoria: { tramites: 1 },
}

function abrir(atiende: boolean, ruta = '/atencion', caso = CASO) {
  perfil = { es_admin: false, permisos: { atiende_atencion: atiende } } as Partial<Perfil>
  const enviadas: { ruta: string; cuerpo: unknown }[] = []
  vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
    const url = String(entrada)
    if (init?.method === 'POST') {
      enviadas.push({ ruta: url, cuerpo: JSON.parse(String(init.body)) })
    }
    const datos = url.includes('/resumen/')
      ? RESUMEN
      : url.includes('/personas/')
        ? [{ id: 5, nombre: 'Sofía Mora' }]
        : url.includes('/casos/3/')
          ? caso
          : { count: 1, results: [caso] }
    return Promise.resolve(new Response(JSON.stringify(datos)))
  })
  vi.spyOn(window, 'confirm').mockReturnValue(true)
  render(
    <Avisos>
      <MemoryRouter initialEntries={[ruta]}>
        <Routes>
          <Route path="/atencion" element={<Atencion />} />
        </Routes>
      </MemoryRouter>
    </Avisos>,
  )
  return enviadas
}

afterEach(() => vi.restoreAllMocks())

describe('Atención a alumnos', () => {
  it('muestra aviso de la UAdeC, KPIs y permite asignar, responder y cerrar', async () => {
    const enviadas = abrir(true, '/atencion', { ...CASO, respondido: '2026-12-27T18:00:00Z' })
    expect(await screen.findByText(/Defensoría o al Protocolo de la UAdeC/)).toBeInTheDocument()
    expect(screen.getByText('AT-0003')).toBeInTheDocument()
    expect(screen.getByText('Demora en constancia')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Ver' }))
    const selector = await screen.findByLabelText('Asignado a')
    fireEvent.change(selector, { target: { value: '5' } })
    await screen.findByText('Responsable actualizado.')

    fireEvent.change(screen.getByLabelText('Responder al alumno'), {
      target: { value: 'Hoy queda firmada.' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Enviar respuesta' }))
    await screen.findByText('Respuesta enviada al alumno.')

    fireEvent.click(screen.getByRole('button', { name: 'Cerrar caso' }))
    await screen.findByText('Caso cerrado.')

    expect(enviadas).toEqual([
      { ruta: '/api/atencion/casos/3/atender/', cuerpo: { asignado_a: 5 } },
      { ruta: '/api/atencion/casos/3/responder/', cuerpo: { mensaje: 'Hoy queda firmada.' } },
      { ruta: '/api/atencion/casos/3/cerrar/', cuerpo: {} },
    ])
  })

  it('no ofrece cerrar un caso que nadie ha contestado', async () => {
    abrir(true, '/atencion?caso=3')
    await screen.findByRole('button', { name: 'Enviar respuesta' })
    expect(screen.queryByRole('button', { name: 'Cerrar caso' })).toBeNull()
    expect(screen.getByText(/cuando ya se le haya contestado/)).toBeInTheDocument()
  })

  it('sin permiso para atender oculta asignación, respuesta y cierre', async () => {
    abrir(false, '/atencion?caso=3')
    await screen.findByText('Llevo tres días esperando.')
    expect(screen.queryByLabelText('Asignado a')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Enviar respuesta' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Cerrar caso' })).toBeNull()
  })
})

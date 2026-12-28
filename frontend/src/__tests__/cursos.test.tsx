import { cleanup, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import type {
  CursoPublico,
  OpcionesCursos,
  Perfil,
  ResumenCursos,
  VerificacionCursoPublica,
} from '../api/types'
import ConstanciaCursoPublica from '../pages/ConstanciaCursoPublica'
import CursosPublico from '../pages/CursosPublico'
import GestionCursos from '../pages/GestionCursos'
import InscripcionesCursos from '../pages/InscripcionesCursos'

const GESTOR: Perfil = {
  username: 'coord_cursos',
  es_admin: false,
  modulos: ['cursos'],
  correo_configurado: false,
  correo_dominio: 'uadec.edu.mx',
  permisos: {
    emite: false,
    cancela: false,
    ve_reportes: false,
    mantenimiento: false,
    maneja_cursos: true,
  },
}

const OPCIONES: OpcionesCursos = {
  conceptos: [],
  insignias: [],
  instructores: [],
}

const RESUMEN: ResumenCursos = {
  cursos_total: 0,
  cursos_publicados: 0,
  inscripciones_activas: 0,
  pendientes_pago: 0,
  completadas: 0,
  entregas_por_revisar: 0,
}

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ perfil: GESTOR }),
}))

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('Cursos y diplomados (LMS ligero)', () => {
  it('muestra el catálogo de gestión limpio y el botón Nuevo curso', async () => {
    vi.spyOn(api, 'get').mockImplementation(async (ruta) => {
      if (ruta === '/cursos/catalogo/') return []
      if (ruta === '/cursos/opciones/') return OPCIONES
      return null
    })

    render(
      <MemoryRouter initialEntries={['/gestion-cursos']}>
        <GestionCursos />
      </MemoryRouter>,
    )

    expect(await screen.findByText(/El catálogo está vacío/i)).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Nuevo curso' })).toBeTruthy()
  })

  it('muestra KPIs vacíos en inscritos y revisiones', async () => {
    vi.spyOn(api, 'get').mockImplementation(async (ruta) => {
      if (ruta === '/cursos/resumen/') return RESUMEN
      if (ruta === '/cursos/catalogo/') return []
      if (ruta.startsWith('/cursos/inscripciones/')) {
        return { count: 0, next: null, previous: null, results: [] }
      }
      return null
    })

    render(
      <MemoryRouter initialEntries={['/inscripciones-cursos']}>
        <InscripcionesCursos />
      </MemoryRouter>,
    )

    expect(await screen.findByText(/No hay inscripciones registradas/i)).toBeTruthy()
    expect(screen.getByText('entregas por revisar')).toBeTruthy()
  })

  it('muestra oferta pública en /cursos y acceso externos', async () => {
    const oferta: CursoPublico[] = [
      {
        id: 1,
        clave: 'python-jr',
        titulo: 'Programador Jr. en Python',
        tipo: 'curso',
        tipo_texto: 'Curso',
        modalidad: 'en_linea',
        modalidad_texto: 'En línea',
        descripcion: 'Bases de programación en Python.',
        objetivos: '',
        instructor_nombre: 'Ing. Ana Ruiz',
        duracion_horas: 20,
        fecha_inicio: null,
        fecha_fin: null,
        cupo: 30,
        inscritos: 0,
        cupo_disponible: 30,
        es_gratuito: true,
        precio: null,
        requiere_proyecto: false,
        requiere_asistencia: false,
        asistencia_minima_pct: 80,
        insignia_nombre: 'Programador Jr. en Python',
        temario: [],
      },
    ]

    vi.spyOn(api, 'publico').mockImplementation(async (ruta) => {
      if (ruta.startsWith('/cursos/publico/catalogo/')) return oferta
      throw new Error('sin sesión')
    })

    render(
      <MemoryRouter initialEntries={['/cursos']}>
        <CursosPublico />
      </MemoryRouter>,
    )

    expect(await screen.findByText('Programador Jr. en Python')).toBeTruthy()
    expect(screen.getByText('Acceso externos')).toBeTruthy()
    expect(screen.getByText('Gratuito')).toBeTruthy()
  })

  it('verifica una constancia pública por código QR', async () => {
    const verificacion: VerificacionCursoPublica = {
      valida: true,
      folio: 'CUR-0001',
      codigo_formateado: 'ABCD-EFGH-JKMN',
      participante: 'ANA LÓPEZ PÉREZ',
      curso_titulo: 'Programador Jr. en Python',
      curso_tipo: 'Curso',
      modalidad: 'En línea',
      duracion_horas: 20,
      instructor_nombre: 'Ing. Ana Ruiz',
      completada_en: '2026-12-28T10:00:00Z',
      calificacion_final: 100,
      badge_codigo: 'BADGE1234',
    }

    vi.spyOn(api, 'publico').mockResolvedValue(verificacion)

    render(
      <MemoryRouter initialEntries={['/constancia-curso/ABCDEFGHJKMN']}>
        <Routes>
          <Route path="/constancia-curso/:codigo" element={<ConstanciaCursoPublica />} />
        </Routes>
      </MemoryRouter>,
    )

    await waitFor(() => {
      expect(screen.getByText('Constancia válida')).toBeTruthy()
    })
    expect(screen.getByText('ANA LÓPEZ PÉREZ')).toBeTruthy()
    expect(screen.getByText('CUR-0001')).toBeTruthy()
    expect(screen.getByText('Ver insignia Open Badges 3.0')).toBeTruthy()
  })
})

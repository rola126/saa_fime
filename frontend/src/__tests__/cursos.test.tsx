import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import type {
  AulaCursoDetalle,
  AulaYo,
  CursoAdmin,
  CursoPublico,
  OpcionesCursos,
  Perfil,
  ResumenCursos,
  VerificacionCursoPublica,
} from '../api/types'
import MarkdownSeguro from '../components/MarkdownSeguro'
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
  conceptos: [
    { id: 1, clave: 77, nombre: 'Curso alumnos', precio: '500.00' },
    { id: 2, clave: 78, nombre: 'Curso externos', precio: '1500.00' },
  ],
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

  it('muestra selector de tarifa externos y formulario Duplicar en gestión', async () => {
    const curso: CursoAdmin = {
      id: 10,
      clave: 'python-base',
      titulo: 'Python Base',
      tipo: 'curso',
      tipo_texto: 'Curso',
      modalidad: 'en_linea',
      modalidad_texto: 'En línea',
      descripcion: '',
      objetivos: '',
      instructor_nombre: 'Ing. Ana Ruiz',
      instructor_usuario: null,
      duracion_horas: 20,
      fecha_inicio: null,
      fecha_fin: null,
      cupo: 25,
      inscritos: 2,
      concepto: 1,
      concepto_nombre: 'Curso alumnos',
      concepto_externo: 2,
      concepto_externo_nombre: 'Curso externos',
      es_gratuito: false,
      precio: '500.00',
      precio_alumno: '500.00',
      precio_externo: '1500.00',
      insignia: null,
      insignia_nombre: '',
      requiere_proyecto: false,
      instrucciones_proyecto: '',
      requiere_asistencia: false,
      asistencia_minima_pct: 80,
      publicado: true,
      activo: true,
      modulos_total: 1,
      evaluaciones_total: 0,
      puede_editar: true,
      creado: '2026-12-28T10:00:00Z',
      actualizado: '2026-12-28T10:00:00Z',
    }

    vi.spyOn(api, 'get').mockImplementation(async (ruta) => {
      if (ruta === '/cursos/catalogo/') return [curso]
      if (ruta === '/cursos/opciones/') return OPCIONES
      return null
    })

    render(
      <MemoryRouter initialEntries={['/gestion-cursos']}>
        <GestionCursos />
      </MemoryRouter>,
    )

    expect(await screen.findByText('Python Base')).toBeTruthy()
    expect(screen.getByText('Al: $500.00 / Ext: $1500.00')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Duplicar' }))
    expect(screen.getByText('Duplicar: Python Base')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Crear copia' })).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Nuevo curso' }))
    expect(screen.getByLabelText('Tarifa externos (opcional)')).toBeTruthy()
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
    expect(screen.getByRole('button', { name: 'Liberar fichas vencidas' })).toBeTruthy()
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
        precio_alumno: null,
        precio_externo: null,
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
    expect(screen.getByRole('button', { name: 'Olvidé mi contraseña' })).toBeTruthy()
  })

  it('renderiza MarkdownSeguro y bloquea enlaces javascript:', () => {
    const md = [
      '# Tema 1',
      '',
      'Usa **negrita** y [sitio oficial](https://fime.uadec.mx).',
      'Evita [ataque](javascript:alert(1)).',
      '',
      '- Punto uno',
      '',
      '```',
      'print("hola")',
      '```',
    ].join('\n')

    const { container } = render(<MarkdownSeguro texto={md} />)
    expect(screen.getByRole('heading', { name: 'Tema 1' })).toBeTruthy()
    expect(container.querySelector('strong')?.textContent).toBe('negrita')
    expect(container.querySelector('pre code')?.textContent).toBe('print("hola")')
    expect(screen.getByText('Punto uno').tagName).toBe('LI')

    const linkSeguro = screen.getByRole('link', { name: 'sitio oficial' })
    expect(linkSeguro.getAttribute('href')).toBe('https://fime.uadec.mx')

    expect(screen.getByText('ataque').tagName).toBe('SPAN')
    expect(container.querySelector('a[href^="javascript:"]')).toBeNull()
  })

  it('permite navegar lección por lección en el aula y muestra barra de progreso', async () => {
    const yo: AulaYo = {
      perfil: { tipo: 'externo', nombre: 'Carlos', correo: 'c@externo.mx', matricula: '' },
      inscripciones: [],
    }
    const pub: CursoPublico = {
      id: 1,
      clave: 'py-aula',
      titulo: 'Python en Aula',
      tipo: 'curso',
      tipo_texto: 'Curso',
      modalidad: 'en_linea',
      modalidad_texto: 'En línea',
      descripcion: '',
      objetivos: '',
      instructor_nombre: 'Ing. Ruiz',
      duracion_horas: 10,
      fecha_inicio: null,
      fecha_fin: null,
      cupo: null,
      inscritos: 1,
      cupo_disponible: null,
      es_gratuito: true,
      precio: null,
      requiere_proyecto: false,
      requiere_asistencia: false,
      asistencia_minima_pct: 80,
      insignia_nombre: '',
      temario: [],
    }
    const detalle: AulaCursoDetalle = {
      inscripcion: {
        id: 5,
        folio: 'CUR-0005',
        estado: 'activa',
        pago_cubierto: true,
        ficha_referencia: null,
        ficha_codigo: null,
        ficha_monto: null,
        ficha_vencida: false,
        asistencia_pct: 0,
        calificacion_final: null,
        codigo_constancia: null,
        badge_codigo: null,
        completada_en: null,
      },
      curso: {
        id: 1,
        clave: 'py-aula',
        titulo: 'Python en Aula',
        tipo_texto: 'Curso',
        modalidad_texto: 'En línea',
        descripcion: '',
        objetivos: '',
        instructor_nombre: 'Ing. Ruiz',
        duracion_horas: 10,
        requiere_proyecto: false,
        instrucciones_proyecto: '',
        requiere_asistencia: false,
        asistencia_minima_pct: 80,
        insignia_nombre: '',
      },
      progreso: {
        pago_cubierto: true,
        lecciones_completadas: 1,
        lecciones_totales: 2,
        porcentaje_lecciones: 50,
        evaluaciones_aprobadas: 0,
        evaluaciones_totales: 0,
        calificacion_promedio: null,
        proyecto_requerido: false,
        proyecto_estado: null,
        proyecto_ok: true,
        asistencia_requerida: false,
        asistencia_minima_pct: 80,
        asistencia_pct: 0,
        asistencia_ok: true,
        requisitos_cumplidos: false,
        lecciones_completadas_ids: [101],
      },
      modulos: [
        {
          id: 1,
          titulo: 'Bases',
          descripcion: '',
          orden: 1,
          lecciones: [
            {
              id: 101,
              titulo: 'Variables',
              contenido: 'Texto **uno**.',
              video_url: '',
              enlace_url: '',
              con_pdf: false,
              archivo_nombre: '',
              duracion_min: 10,
              obligatoria: true,
              completada: true,
            },
            {
              id: 102,
              titulo: 'Ciclos',
              contenido: 'Texto **dos**.',
              video_url: '',
              enlace_url: '',
              con_pdf: false,
              archivo_nombre: '',
              duracion_min: 15,
              obligatoria: true,
              completada: false,
            },
          ],
        },
      ],
      evaluaciones: [],
      entrega: null,
    }

    vi.spyOn(api, 'publico').mockImplementation(async (ruta) => {
      if (ruta === '/cursos/aula/yo/') return yo
      if (ruta.startsWith('/cursos/publico/catalogo/py-aula/')) return pub
      if (ruta.startsWith('/cursos/publico/catalogo/')) return [pub]
      if (ruta.startsWith('/cursos/aula/cursos/py-aula/')) return detalle
      throw new Error(`ruta inesperada: ${ruta}`)
    })

    render(
      <MemoryRouter initialEntries={['/cursos/py-aula']}>
        <Routes>
          <Route path="/cursos/:clave" element={<CursosPublico />} />
        </Routes>
      </MemoryRouter>,
    )

    const barra = await screen.findByRole('progressbar')
    expect(barra.getAttribute('aria-valuenow')).toBe('50')
    expect(screen.getByRole('heading', { name: 'Ciclos' })).toBeTruthy()
    expect(screen.getByText('dos').tagName).toBe('STRONG')

    fireEvent.click(screen.getByRole('button', { name: '← Anterior' }))
    expect(screen.getByRole('heading', { name: 'Variables' })).toBeTruthy()
    expect(screen.getByText('uno').tagName).toBe('STRONG')
  })

  it('muestra botón Generar nueva ficha cuando la ficha del aula está vencida', async () => {
    const yo: AulaYo = {
      perfil: { tipo: 'externo', nombre: 'Ana', correo: 'a@externo.mx', matricula: '' },
      inscripciones: [],
    }
    const pub: CursoPublico = {
      id: 2,
      clave: 'diplomado-vencido',
      titulo: 'Diplomado Pago',
      tipo: 'diplomado',
      tipo_texto: 'Diplomado',
      modalidad: 'en_linea',
      modalidad_texto: 'En línea',
      descripcion: '',
      objetivos: '',
      instructor_nombre: '',
      duracion_horas: 40,
      fecha_inicio: null,
      fecha_fin: null,
      cupo: 10,
      inscritos: 1,
      cupo_disponible: 9,
      es_gratuito: false,
      precio: '500.00',
      precio_alumno: '500.00',
      precio_externo: '1500.00',
      requiere_proyecto: false,
      requiere_asistencia: false,
      asistencia_minima_pct: 80,
      insignia_nombre: '',
      temario: [],
    }
    const detalle: AulaCursoDetalle = {
      inscripcion: {
        id: 8,
        folio: 'CUR-0008',
        estado: 'pendiente_pago',
        pago_cubierto: false,
        ficha_referencia: '267700000000019',
        ficha_codigo: 'COD123',
        ficha_monto: '1500.00',
        ficha_vencida: true,
        asistencia_pct: 0,
        calificacion_final: null,
        codigo_constancia: null,
        badge_codigo: null,
        completada_en: null,
      },
      curso: {
        id: 2,
        clave: 'diplomado-vencido',
        titulo: 'Diplomado Pago',
        tipo_texto: 'Diplomado',
        modalidad_texto: 'En línea',
        descripcion: '',
        objetivos: '',
        instructor_nombre: '',
        duracion_horas: 40,
        requiere_proyecto: false,
        instrucciones_proyecto: '',
        requiere_asistencia: false,
        asistencia_minima_pct: 80,
        insignia_nombre: '',
      },
      progreso: {
        pago_cubierto: false,
        lecciones_completadas: 0,
        lecciones_totales: 0,
        porcentaje_lecciones: 0,
        evaluaciones_aprobadas: 0,
        evaluaciones_totales: 0,
        calificacion_promedio: null,
        proyecto_requerido: false,
        proyecto_estado: null,
        proyecto_ok: true,
        asistencia_requerida: false,
        asistencia_minima_pct: 80,
        asistencia_pct: 0,
        asistencia_ok: true,
        requisitos_cumplidos: false,
        lecciones_completadas_ids: [],
      },
      modulos: [],
      evaluaciones: [],
      entrega: null,
    }

    vi.spyOn(api, 'publico').mockImplementation(async (ruta) => {
      if (ruta === '/cursos/aula/yo/') return yo
      if (ruta.startsWith('/cursos/publico/catalogo/diplomado-vencido/')) return pub
      if (ruta.startsWith('/cursos/publico/catalogo/')) return [pub]
      if (ruta.startsWith('/cursos/aula/cursos/diplomado-vencido/')) return detalle
      throw new Error(`ruta inesperada: ${ruta}`)
    })

    render(
      <MemoryRouter initialEntries={['/cursos/diplomado-vencido']}>
        <Routes>
          <Route path="/cursos/:clave" element={<CursosPublico />} />
        </Routes>
      </MemoryRouter>,
    )

    expect(await screen.findByText('Ficha vencida')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Generar nueva ficha' })).toBeTruthy()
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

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

  it('permite editar lección inline con vista previa Markdown en gestión', async () => {
    const cursoDetalle: CursoAdmin = {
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
      inscritos: 1,
      concepto: null,
      concepto_nombre: '',
      concepto_externo: null,
      concepto_externo_nombre: '',
      es_gratuito: true,
      precio: null,
      precio_alumno: null,
      precio_externo: null,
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
      modulos: [
        {
          id: 1,
          curso: 10,
          titulo: 'Unidad 1',
          descripcion: '',
          orden: 1,
          lecciones: [
            {
              id: 50,
              modulo: 1,
              titulo: 'Intro Markdown',
              contenido: 'Texto **fuerte** de ejemplo.',
              video_url: '',
              enlace_url: '',
              archivo_nombre: '',
              con_pdf: false,
              duracion_min: 15,
              orden: 1,
              obligatoria: true,
            },
          ],
        },
      ],
      evaluaciones: [],
    }

    vi.spyOn(api, 'get').mockImplementation(async (ruta) => {
      if (ruta === '/cursos/catalogo/') return [cursoDetalle]
      if (ruta === '/cursos/opciones/') return OPCIONES
      if (ruta === '/cursos/catalogo/10/') return cursoDetalle
      if (ruta === '/cursos/catalogo/10/estadisticas/') {
        return {
          total_inscritos: 1,
          activas: 1,
          pendientes_pago: 0,
          fichas_vencidas: 0,
          completadas: 0,
          canceladas: 0,
          tasa_completado_pct: 0,
          promedio_calificacion: null,
          avance_promedio_pct: 50,
          entregas_por_revisar: 0,
          badges_emitidas: 0,
        }
      }
      if (ruta === '/cursos/catalogo/10/avisos/') return []
      if (ruta === '/cursos/catalogo/10/mensajes/') return []
      if (ruta === '/cursos/catalogo/10/sesiones/') return []
      return null
    })

    render(
      <MemoryRouter initialEntries={['/gestion-cursos?curso=10']}>
        <GestionCursos />
      </MemoryRouter>,
    )

    expect(await screen.findByText('Estadísticas del curso')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Editar lección' }))
    fireEvent.click(screen.getByRole('button', { name: 'Vista previa' }))
    expect(screen.getByText('fuerte').tagName).toBe('STRONG')
  })

  it('muestra Mis cursos, avisos, sesiones, retroalimentación de examen y foro en el aula', async () => {
    const yo: AulaYo = {
      perfil: { tipo: 'externo', nombre: 'Luis', correo: 'l@externo.mx', matricula: '' },
      inscripciones: [
        {
          id: 9,
          folio: 'CUR-0009',
          curso_clave: 'py-completo',
          curso_titulo: 'Python Completo',
          curso_tipo: 'Curso',
          modalidad: 'En línea',
          estado: 'activa',
          pago_cubierto: true,
          ficha_codigo: null,
          porcentaje: 60,
          codigo_constancia: null,
          badge_codigo: null,
        },
      ],
    }
    const pub: CursoPublico = {
      id: 3,
      clave: 'py-completo',
      titulo: 'Python Completo',
      tipo: 'curso',
      tipo_texto: 'Curso',
      modalidad: 'en_linea',
      modalidad_texto: 'En línea',
      descripcion: '',
      objetivos: '',
      instructor_nombre: 'Ing. Ruiz',
      duracion_horas: 20,
      fecha_inicio: '2027-01-10',
      fecha_fin: '2027-02-10',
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
        id: 9,
        folio: 'CUR-0009',
        estado: 'activa',
        pago_cubierto: true,
        ficha_referencia: null,
        ficha_codigo: null,
        ficha_monto: null,
        asistencia_pct: 100,
        calificacion_final: 100,
        codigo_constancia: null,
        badge_codigo: null,
        completada_en: null,
      },
      curso: {
        id: 3,
        clave: 'py-completo',
        titulo: 'Python Completo',
        tipo_texto: 'Curso',
        modalidad_texto: 'En línea',
        descripcion: '',
        objetivos: '',
        instructor_nombre: 'Ing. Ruiz',
        duracion_horas: 20,
        requiere_proyecto: false,
        instrucciones_proyecto: '',
        requiere_asistencia: false,
        asistencia_minima_pct: 80,
        insignia_nombre: '',
      },
      progreso: {
        pago_cubierto: true,
        lecciones_completadas: 0,
        lecciones_totales: 0,
        porcentaje_lecciones: 100,
        evaluaciones_aprobadas: 1,
        evaluaciones_totales: 1,
        calificacion_promedio: 100,
        proyecto_requerido: false,
        proyecto_estado: null,
        proyecto_ok: true,
        asistencia_requerida: false,
        asistencia_minima_pct: 80,
        asistencia_pct: 100,
        asistencia_ok: true,
        requisitos_cumplidos: false,
        lecciones_completadas_ids: [],
      },
      modulos: [],
      evaluaciones: [
        {
          id: 7,
          titulo: 'Quiz Final',
          instrucciones: '',
          calificacion_minima: 70,
          intentos_maximos: 2,
          intentos_usados: 1,
          intentos_restantes: 1,
          mejor_calificacion: 100,
          aprobada: true,
          intentos: [
            {
              id: 1,
              aciertos: 1,
              total: 1,
              calificacion: 100,
              aprobado: true,
              enviado_en: '2026-12-28T10:00:00Z',
            },
          ],
          ultimo_detalle: [
            {
              pregunta: 70,
              correcta: true,
              explicacion: 'def define funciones en Python.',
            },
          ],
          preguntas: [
            { id: 70, enunciado: '¿Palabra para función?', opciones: ['fn', 'def'], orden: 1 },
          ],
        },
      ],
      avisos: [
        {
          id: 1,
          curso: 3,
          titulo: 'Aviso de inicio',
          mensaje: 'Bienvenidos al curso.',
          fijado: true,
          creado_por_nombre: 'Ing. Ruiz',
          creado: '2026-12-28T09:00:00Z',
        },
      ],
      mensajes: [
        {
          id: 11,
          curso: 3,
          leccion: null,
          leccion_titulo: '',
          autor_nombre: 'Luis',
          es_instructor: false,
          es_mio: true,
          texto: 'Gracias por el curso.',
          creado: '2026-12-28T09:30:00Z',
        },
      ],
      sesiones: [
        {
          id: 2,
          titulo: 'Sesión en vivo',
          fecha: '2027-01-12',
          hora_inicio: '10:00:00',
          hora_fin: '11:00:00',
          lugar_o_enlace: 'https://zoom.us/j/123456',
          orden: 1,
          presente: true,
        },
      ],
      entrega: null,
    }

    vi.spyOn(api, 'publico').mockImplementation(async (ruta) => {
      if (ruta === '/cursos/aula/yo/') return yo
      if (ruta.startsWith('/cursos/publico/catalogo/py-completo/')) return pub
      if (ruta.startsWith('/cursos/publico/catalogo/')) return [pub]
      if (ruta.startsWith('/cursos/aula/cursos/py-completo/')) return detalle
      throw new Error(`ruta inesperada: ${ruta}`)
    })

    // Estante Mis cursos en catálogo
    const { unmount } = render(
      <MemoryRouter initialEntries={['/cursos']}>
        <CursosPublico />
      </MemoryRouter>,
    )
    expect(await screen.findByText('Mis cursos')).toBeTruthy()
    expect(screen.getByText('60% completado · Folio CUR-0009')).toBeTruthy()
    unmount()

    // Aula con avisos, examen con explicación/historial, sesiones y foro
    render(
      <MemoryRouter initialEntries={['/cursos/py-completo']}>
        <Routes>
          <Route path="/cursos/:clave" element={<CursosPublico />} />
        </Routes>
      </MemoryRouter>,
    )

    expect(await screen.findByText('Aviso de inicio')).toBeTruthy()
    expect(screen.getByText('✓ Correcta')).toBeTruthy()
    expect(screen.getByText('def define funciones en Python.')).toBeTruthy()
    expect(screen.getByText('Historial de intentos')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: /Sesiones y asistencia/i }))
    expect(screen.getByText('✓ Asistió')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Sesión en Zoom' })).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: /Dudas del curso/i }))
    expect(screen.getByText('Gracias por el curso.')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Borrar' })).toBeTruthy()
  })

  it('soporta inscripción masiva, filtro de origen, nota de entrega y paginación', async () => {
    const cursoBasico: CursoAdmin = {
      id: 1,
      clave: 'py-lote',
      titulo: 'Python Lote',
      tipo: 'curso',
      tipo_texto: 'Curso',
      modalidad: 'en_linea',
      modalidad_texto: 'En línea',
      descripcion: '',
      objetivos: '',
      instructor_nombre: '',
      instructor_usuario: null,
      duracion_horas: 10,
      fecha_inicio: null,
      fecha_fin: null,
      cupo: null,
      inscritos: 1,
      concepto: null,
      concepto_nombre: '',
      concepto_externo: null,
      concepto_externo_nombre: '',
      es_gratuito: true,
      precio: null,
      precio_alumno: null,
      precio_externo: null,
      insignia: null,
      insignia_nombre: '',
      requiere_proyecto: true,
      instrucciones_proyecto: '',
      requiere_asistencia: false,
      asistencia_minima_pct: 80,
      publicado: true,
      activo: true,
      modulos_total: 0,
      evaluaciones_total: 0,
      creado: '2026-12-28T10:00:00Z',
      actualizado: '2026-12-28T10:00:00Z',
    }

    vi.spyOn(api, 'get').mockImplementation(async (ruta) => {
      if (ruta === '/cursos/resumen/') return RESUMEN
      if (ruta === '/cursos/catalogo/') return [cursoBasico]
      if (ruta.startsWith('/cursos/inscripciones/')) {
        return {
          count: 30,
          next: '/api/cursos/inscripciones/?page=2',
          previous: null,
          results: [
            {
              id: 21,
              folio: 'CUR-0021',
              codigo: 'COD21',
              codigo_formateado: 'COD2-1',
              curso: 1,
              curso_clave: 'py-lote',
              curso_titulo: 'Python Lote',
              curso_tipo_texto: 'Curso',
              curso_tiene_insignia: false,
              puede_editar: true,
              participante_nombre: 'ANA LÓPEZ',
              participante_correo: 'ana@uadec.edu.mx',
              tipo_participante: 'alumno',
              matricula: '25001122',
              estado: 'activa',
              estado_texto: 'Activa',
              pago_cubierto: true,
              ficha_referencia: '',
              ficha_codigo: '',
              asistencia_pct: 85,
              calificacion_final: null,
              badge_codigo: '',
              inscrita_en: '2026-12-28T10:00:00Z',
              completada_en: null,
              cancelada_en: null,
              motivo_cancelacion: '',
              progreso: {
                pago_cubierto: true,
                lecciones_completadas: 0,
                lecciones_totales: 0,
                porcentaje_lecciones: 100,
                evaluaciones_aprobadas: 0,
                evaluaciones_totales: 0,
                calificacion_promedio: null,
                proyecto_requerido: true,
                proyecto_estado: 'enviada',
                proyecto_ok: false,
                asistencia_requerida: false,
                asistencia_minima_pct: 80,
                asistencia_pct: 85,
                asistencia_ok: true,
                requisitos_cumplidos: false,
                lecciones_completadas_ids: [],
              },
              entrega: {
                id: 5,
                url_entrega: 'https://github.com/ejemplo/proyecto',
                archivo_nombre: '',
                con_pdf: false,
                nota: 'Adjunto enlace al repositorio final.',
                estado: 'enviada',
                estado_texto: 'En revisión',
                retroalimentacion: '',
                enviada_en: '2026-12-28T11:00:00Z',
                revisada_en: null,
              },
            },
          ],
        }
      }
      return null
    })

    render(
      <MemoryRouter initialEntries={['/inscripciones-cursos']}>
        <InscripcionesCursos />
      </MemoryRouter>,
    )

    expect(await screen.findByText('Página 1 · 30 registro(s) en total')).toBeTruthy()
    expect(screen.getByLabelText('Origen')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Inscripción masiva' }))
    expect(screen.getByRole('button', { name: 'Inscribir lote' })).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Revisar proyecto' }))
    expect(screen.getByText('Adjunto enlace al repositorio final.')).toBeTruthy()
  })

  it('muestra guía de 3 pasos, encola archivos al crear lección y abre Ver como alumno', async () => {
    const cursoVacio: CursoAdmin = {
      id: 30,
      clave: 'circuitos-1',
      titulo: 'Circuitos I',
      tipo: 'curso',
      tipo_texto: 'Curso',
      modalidad: 'en_linea',
      modalidad_texto: 'En línea',
      descripcion: '',
      objetivos: '',
      instructor_nombre: 'Ing. Ruiz',
      instructor_usuario: null,
      duracion_horas: 10,
      fecha_inicio: null,
      fecha_fin: null,
      cupo: null,
      inscritos: 0,
      concepto: null,
      concepto_nombre: '',
      concepto_externo: null,
      concepto_externo_nombre: '',
      es_gratuito: true,
      precio: null,
      precio_alumno: null,
      precio_externo: null,
      insignia: null,
      insignia_nombre: '',
      requiere_proyecto: false,
      instrucciones_proyecto: '',
      requiere_asistencia: false,
      asistencia_minima_pct: 80,
      publicado: false,
      activo: true,
      modulos_total: 0,
      evaluaciones_total: 0,
      creado: '2026-12-28T10:00:00Z',
      actualizado: '2026-12-28T10:00:00Z',
      modulos: [],
      evaluaciones: [],
    }

    const cursoConModulo: CursoAdmin = {
      ...cursoVacio,
      modulos_total: 1,
      modulos: [
        {
          id: 40,
          curso: 30,
          titulo: 'Unidad 1',
          descripcion: '',
          orden: 1,
          lecciones: [
            {
              id: 50,
              modulo: 40,
              titulo: 'Ley de Ohm',
              contenido: 'Texto **base** de la lección.',
              video_url: '',
              enlace_url: '',
              archivo_nombre: '',
              con_pdf: false,
              materiales: [],
              duracion_min: 15,
              orden: 1,
              obligatoria: true,
            },
          ],
        },
      ],
    }

    let fase: 'vacio' | 'con_modulo' = 'vacio'
    vi.spyOn(api, 'get').mockImplementation(async (ruta) => {
      if (ruta === '/cursos/catalogo/') return [fase === 'vacio' ? cursoVacio : cursoConModulo]
      if (ruta === '/cursos/opciones/') return OPCIONES
      if (ruta === '/cursos/catalogo/30/') return fase === 'vacio' ? cursoVacio : cursoConModulo
      if (ruta === '/cursos/catalogo/30/estadisticas/') {
        return {
          total_inscritos: 0,
          activas: 0,
          pendientes_pago: 0,
          fichas_vencidas: 0,
          completadas: 0,
          canceladas: 0,
          tasa_completado_pct: 0,
          promedio_calificacion: null,
          avance_promedio_pct: 0,
          entregas_por_revisar: 0,
          badges_emitidas: 0,
        }
      }
      if (ruta === '/cursos/catalogo/30/avisos/') return []
      if (ruta === '/cursos/catalogo/30/mensajes/') return []
      if (ruta === '/cursos/catalogo/30/sesiones/') return []
      return null
    })

    const postSpy = vi.spyOn(api, 'post').mockResolvedValue({
      id: 51,
      modulo: 40,
      titulo: 'Nueva con archivo',
      contenido: 'Guía',
      video_url: '',
      enlace_url: '',
      archivo_nombre: '',
      con_pdf: false,
      materiales: [],
      duracion_min: 15,
      orden: 1,
      obligatoria: true,
    })

    const postFormSpy = vi.spyOn(api, 'postForm').mockResolvedValue({
      id: 99,
      leccion: 51,
      titulo: 'apuntes',
      nombre_archivo: 'apuntes.pdf',
      tipo: 'pdf',
      tipo_texto: 'PDF',
      mime: 'application/pdf',
      tamano: 100,
      orden: 1,
      subido_en: '2026-12-28T10:00:00Z',
    })

    const { unmount } = render(
      <MemoryRouter initialEntries={['/gestion-cursos']}>
        <GestionCursos />
      </MemoryRouter>,
    )

    const botonContenido = await screen.findByRole('button', { name: 'Contenido y lecciones' })
    fireEvent.click(botonContenido)

    expect(await screen.findByText('Cómo cargar contenido en este curso')).toBeTruthy()
    unmount()

    fase = 'con_modulo'
    render(
      <MemoryRouter initialEntries={['/gestion-cursos?curso=30']}>
        <GestionCursos />
      </MemoryRouter>,
    )

    expect(await screen.findByRole('button', { name: 'Agregar lección' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Agregar lección' }))
    fireEvent.change(screen.getByLabelText('Título de la lección'), {
      target: { value: 'Nueva con archivo' },
    })

    const inputArchivo = screen.getByLabelText(/Seleccionar archivos/i)
    const archivoPdf = new File(['%PDF-1.4'], 'apuntes.pdf', { type: 'application/pdf' })
    fireEvent.change(inputArchivo, { target: { files: [archivoPdf] } })
    expect(screen.getByText(/se subirá al guardar/i)).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Guardar lección' }))
    await waitFor(() => {
      expect(postSpy).toHaveBeenCalledWith(
        '/cursos/modulos/40/lecciones/',
        expect.objectContaining({ titulo: 'Nueva con archivo' }),
      )
      expect(postFormSpy).toHaveBeenCalledWith(
        '/cursos/lecciones/51/materiales/',
        expect.any(FormData),
      )
    })

    fireEvent.click(screen.getByRole('button', { name: 'Ver como alumno' }))
    expect(
      await screen.findByText(/Vista previa como alumno — así verán los participantes/i),
    ).toBeTruthy()
    expect(screen.getByText('base').tagName).toBe('STRONG')
  })

  it('muestra galería de imágenes, visor PDF alternable y descarga de PPTX en el aula', async () => {
    const createObjOrig = URL.createObjectURL
    const revokeObjOrig = URL.revokeObjectURL
    let contador = 0
    Object.assign(URL, {
      createObjectURL: vi.fn(() => `blob:mock-${++contador}`),
      revokeObjectURL: vi.fn(),
    })

    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
      if (url.includes('/cursos/aula/materiales/101/')) {
        return {
          ok: true,
          status: 200,
          blob: async () => new Blob(['img'], { type: 'image/png' }),
          json: async () => ({}),
        } as Response
      }
      if (url.includes('/cursos/aula/materiales/102/')) {
        return {
          ok: true,
          status: 200,
          blob: async () => new Blob(['%PDF-1.4'], { type: 'application/pdf' }),
          json: async () => ({}),
        } as Response
      }
      throw new Error(`fetch inesperado: ${url}`)
    })

    try {
      const yo: AulaYo = {
        perfil: {
          tipo: 'alumno',
          nombre: 'ANA LÓPEZ',
          correo: 'ana@uadec.edu.mx',
          matricula: '25001122',
        },
        inscripciones: [
          {
            id: 9,
            folio: 'CUR-0009',
            curso_clave: 'redes-1',
            curso_titulo: 'Redes I',
            curso_tipo: 'Curso',
            modalidad: 'En línea',
            estado: 'activa',
            pago_cubierto: true,
            ficha_codigo: null,
            porcentaje: 0,
            codigo_constancia: null,
            badge_codigo: null,
          },
        ],
      }

      const pub: CursoPublico = {
        id: 5,
        clave: 'redes-1',
        titulo: 'Redes I',
        tipo: 'curso',
        tipo_texto: 'Curso',
        modalidad: 'en_linea',
        modalidad_texto: 'En línea',
        descripcion: '',
        objetivos: '',
        instructor_nombre: 'Ing. Díaz',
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
          id: 9,
          folio: 'CUR-0009',
          estado: 'activa',
          pago_cubierto: true,
          ficha_referencia: null,
          ficha_codigo: null,
          ficha_monto: null,
          asistencia_pct: 100,
          calificacion_final: null,
          codigo_constancia: null,
          badge_codigo: null,
          completada_en: null,
        },
        curso: {
          id: 5,
          clave: 'redes-1',
          titulo: 'Redes I',
          tipo_texto: 'Curso',
          modalidad_texto: 'En línea',
          descripcion: '',
          objetivos: '',
          instructor_nombre: 'Ing. Díaz',
          duracion_horas: 10,
          requiere_proyecto: false,
          instrucciones_proyecto: '',
          requiere_asistencia: false,
          asistencia_minima_pct: 80,
          insignia_nombre: '',
        },
        progreso: {
          pago_cubierto: true,
          lecciones_completadas: 0,
          lecciones_totales: 1,
          porcentaje_lecciones: 0,
          evaluaciones_aprobadas: 0,
          evaluaciones_totales: 0,
          calificacion_promedio: null,
          proyecto_requerido: false,
          proyecto_estado: null,
          proyecto_ok: true,
          asistencia_requerida: false,
          asistencia_minima_pct: 80,
          asistencia_pct: 100,
          asistencia_ok: true,
          requisitos_cumplidos: false,
          lecciones_completadas_ids: [],
        },
        modulos: [
          {
            id: 1,
            titulo: 'Fundamentos',
            descripcion: '',
            orden: 1,
            lecciones: [
              {
                id: 77,
                titulo: 'Topologías',
                contenido: 'Revisa los materiales adjuntos.',
                video_url: '',
                enlace_url: '',
                con_pdf: false,
                archivo_nombre: '',
                duracion_min: 20,
                obligatoria: true,
                completada: false,
                materiales: [
                  {
                    id: 101,
                    leccion: 77,
                    titulo: 'Diagrama de red',
                    nombre_archivo: 'red.png',
                    tipo: 'imagen',
                    tipo_texto: 'Imagen',
                    mime: 'image/png',
                    tamano: 2048,
                    orden: 1,
                    subido_en: '2026-12-28T10:00:00Z',
                  },
                  {
                    id: 102,
                    leccion: 77,
                    titulo: 'Manual rápido',
                    nombre_archivo: 'manual.pdf',
                    tipo: 'pdf',
                    tipo_texto: 'PDF',
                    mime: 'application/pdf',
                    tamano: 4096,
                    orden: 2,
                    subido_en: '2026-12-28T10:00:00Z',
                  },
                  {
                    id: 103,
                    leccion: 77,
                    titulo: 'Diapositivas clase',
                    nombre_archivo: 'clase.pptx',
                    tipo: 'presentacion',
                    tipo_texto: 'Presentación',
                    mime: 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
                    tamano: 8192,
                    orden: 3,
                    subido_en: '2026-12-28T10:00:00Z',
                  },
                ],
              },
            ],
          },
        ],
        evaluaciones: [],
        avisos: [],
        mensajes: [],
        sesiones: [],
        entrega: null,
      }

      vi.spyOn(api, 'publico').mockImplementation(async (ruta) => {
        if (ruta === '/cursos/aula/yo/') return yo
        if (ruta.startsWith('/cursos/publico/catalogo/redes-1/')) return pub
        if (ruta.startsWith('/cursos/publico/catalogo/')) return [pub]
        if (ruta.startsWith('/cursos/aula/cursos/redes-1/')) return detalle
        throw new Error(`ruta inesperada: ${ruta}`)
      })

      render(
        <MemoryRouter initialEntries={['/cursos/redes-1']}>
          <Routes>
            <Route path="/cursos/:clave" element={<CursosPublico />} />
          </Routes>
        </MemoryRouter>,
      )

      const img = await screen.findByAltText('Diagrama de red')
      await waitFor(() => {
        expect(img.getAttribute('src')).toMatch(/^blob:mock-/)
      })

      expect(screen.getByText('Presentación')).toBeTruthy()
      expect(screen.getByText('Diapositivas clase')).toBeTruthy()

      fireEvent.click(screen.getByRole('button', { name: 'Ver PDF aquí' }))
      const iframe = await screen.findByTitle('Manual rápido')
      expect(iframe.className).toContain('visor-pdf-leccion')
      expect(iframe.getAttribute('src')).toMatch(/^blob:mock-/)

      fireEvent.click(screen.getByRole('button', { name: 'Ocultar PDF' }))
      expect(screen.queryByTitle('Manual rápido')).toBeNull()
    } finally {
      Object.assign(URL, {
        createObjectURL: createObjOrig,
        revokeObjectURL: revokeObjOrig,
      })
      fetchMock.mockRestore()
    }
  })
})

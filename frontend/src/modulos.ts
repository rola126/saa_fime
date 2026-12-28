import type { Perfil, Permisos } from './api/types'

interface Enlace {
  a: string
  texto: string
  /** Sin ella, lo ve quien entra al módulo. */
  ve?: (perfil: Perfil) => boolean | undefined
}

export interface Area {
  clave: string
  nombre: string
  /** Es parte del sistema, no un módulo: no se apaga. */
  base?: true
  enlaces: Enlace[]
  /** Comienzos de ruta suyos que no salen en el menú. */
  rutas?: string[]
}

const admin = (p: Perfil) => p.es_admin
/** Ve las órdenes y lo que piden todos; quien solo pide, lo suyo. */
export const manejaCompras = (p: Perfil) =>
  p.es_admin || p.permisos?.maneja_compras || p.permisos?.autoriza_compras
export const atiendeMantenimiento = (p: Perfil) => p.es_admin || p.permisos?.mantenimiento
export const ponePrecios = (p: Perfil) => p.es_admin || p.permisos?.pone_precios
export const coordinaAE = (p: Perfil) =>
  p.es_admin ||
  Boolean(p.permisos?.coordina_extracurriculares) ||
  Boolean(p.permisos?.libera_extracurriculares)
export const liberaAE = (p: Perfil) => p.es_admin || Boolean(p.permisos?.libera_extracurriculares)
export const manejaOficios = (p: Perfil) => p.es_admin || Boolean(p.permisos?.maneja_oficios)
const veEvidencias = (p: Perfil) => p.es_admin || p.permisos?.ve_evidencias
export const manejaReservas = (p: Perfil) => p.es_admin || Boolean(p.permisos?.maneja_reservas)
export const manejaContabilidad = (p: Perfil) =>
  p.es_admin || Boolean(p.permisos?.maneja_contabilidad)
export const autorizaContabilidad = (p: Perfil) =>
  p.es_admin || Boolean(p.permisos?.autoriza_contabilidad)
export const manejaBadges = (p: Perfil) => p.es_admin || Boolean(p.permisos?.maneja_badges)
export const manejaCursos = (p: Perfil) => p.es_admin || Boolean(p.permisos?.maneja_cursos)
/** Ve lo de todos los docentes; cada docente, solo lo suyo. */
const veDocentes = (p: Perfil) => p.es_admin || p.permisos?.ve_docentes
const llevaAsistencia = (p: Perfil) => p.es_admin || p.permisos?.lleva_asistencia
const llevaAlumnos = (p: Perfil) => p.es_admin || p.permisos?.lleva_alumnos
const configura = (p: Perfil) => p.es_admin || p.permisos?.configura

/** El menú: un área por módulo, con la misma clave que en `acceso/modulos.py`. */
const AREAS: Area[] = [
  { clave: 'inicio', nombre: 'Inicio', base: true, enlaces: [{ a: '/', texto: 'Inicio' }] },
  {
    clave: 'tramites',
    nombre: 'Trámites',
    enlaces: [
      { a: '/documentos', texto: 'Documentos' },
      { a: '/emitir', texto: 'Nuevo documento', ve: (p) => p.permisos?.emite !== false },
      { a: '/reportes', texto: 'Reportes', ve: (p) => p.es_admin || p.permisos?.ve_reportes },
      { a: '/administracion/tipos', texto: 'Tipos de documento', ve: configura },
      { a: '/administracion/vacaciones', texto: 'Vacaciones', ve: configura },
      { a: '/administracion/puestos', texto: 'Puestos y firmas', ve: configura },
    ],
    rutas: ['/documento/'],
  },
  {
    clave: 'mantenimiento',
    nombre: 'Mantenimiento',
    enlaces: [
      { a: '/mantenimiento', texto: 'Fallas y limpieza' },
      { a: '/rutinas', texto: 'Rutinas (TPM)' },
      { a: '/equipos', texto: 'Equipo y talleres' },
      { a: '/insumos', texto: 'Insumos', ve: atiendeMantenimiento },
    ],
  },
  {
    clave: 'pagos',
    nombre: 'Pagos',
    enlaces: [
      { a: '/pagos', texto: 'Fichas de pago' },
      { a: '/adeudos', texto: 'Adeudos' },
      {
        a: '/conciliacion',
        texto: 'Conciliación',
        ve: (p) => p.es_admin || p.permisos?.concilia_pagos,
      },
      {
        a: '/corte',
        texto: 'Corte de caja',
        ve: (p) => p.es_admin || p.permisos?.confirma_pagos || p.permisos?.concilia_pagos,
      },
      {
        a: '/entradas-y-salidas',
        texto: 'Entradas y salidas',
        ve: (p) => p.es_admin || p.permisos?.ve_cuentas,
      },
      { a: '/administracion/conceptos', texto: 'Conceptos y precios', ve: ponePrecios },
      { a: '/administracion/cuenta-de-banco', texto: 'Cuenta de banco', ve: admin },
    ],
  },
  {
    clave: 'solicitudes',
    nombre: 'Solicitudes',
    enlaces: [{ a: '/solicitudes', texto: 'Solicitudes en línea' }],
  },
  {
    clave: 'compras',
    nombre: 'Compras',
    enlaces: [
      { a: '/requisiciones', texto: 'Solicitudes de compra' },
      { a: '/compras', texto: 'Órdenes de compra', ve: manejaCompras },
      { a: '/productos', texto: 'Productos y servicios', ve: admin },
      { a: '/proveedores', texto: 'Proveedores', ve: manejaCompras },
    ],
  },
  {
    clave: 'horarios',
    nombre: 'Materias',
    enlaces: [
      { a: '/grupos', texto: 'Grupos' },
      { a: '/horario', texto: 'Horario' },
      { a: '/armar', texto: 'Armar el horario' },
      { a: '/salones', texto: 'Salones' },
      { a: '/materias', texto: 'Materias' },
      { a: '/equivalentes', texto: 'Equivalentes' },
      { a: '/encuesta-de-materias', texto: 'Intra e intersemestrales' },
    ],
  },
  {
    clave: 'docentes',
    nombre: 'Docentes',
    enlaces: [
      { a: '/docentes', texto: 'Qué da cada uno', ve: veDocentes },
      { a: '/planeaciones', texto: 'Planeaciones', ve: veDocentes },
      { a: '/asistencia', texto: 'Asistencia', ve: llevaAsistencia },
      { a: '/checadores', texto: 'Checadores', ve: llevaAsistencia },
      { a: '/mi-horario', texto: 'Mi horario' },
      { a: '/mi-asistencia', texto: 'Mi asistencia' },
      { a: '/mis-planeaciones', texto: 'Mis planeaciones' },
      { a: '/academias', texto: 'Academias' },
    ],
  },
  {
    clave: 'privacidad',
    nombre: 'Privacidad',
    enlaces: [{ a: '/datos-personales', texto: 'Datos personales' }],
  },
  {
    clave: 'laboratorios',
    nombre: 'Talleres',
    enlaces: [
      { a: '/laboratorios', texto: 'Préstamos' },
      { a: '/laboratorios/material', texto: 'Material prestable' },
    ],
  },
  {
    clave: 'comunicacion',
    nombre: 'Agenda',
    enlaces: [
      { a: '/calendario', texto: 'Calendario' },
      { a: '/avisos', texto: 'Avisos oficiales' },
    ],
  },
  {
    clave: 'capacitacion',
    nombre: 'Capacitación',
    enlaces: [{ a: '/capacitacion', texto: 'Capacitación' }],
  },
  {
    clave: 'atencion',
    nombre: 'Atención',
    enlaces: [{ a: '/atencion', texto: 'Atención' }],
  },
  {
    clave: 'tablero',
    nombre: 'Tablero',
    enlaces: [{ a: '/tablero', texto: 'Tablero' }],
  },
  {
    clave: 'extracurriculares',
    nombre: 'Extracurriculares',
    enlaces: [
      { a: '/extracurriculares', texto: 'Actividades' },
      { a: '/liberacion-ae', texto: 'Liberación AE', ve: coordinaAE },
      { a: '/reportes-ae', texto: 'Avance y rezago', ve: coordinaAE },
    ],
  },
  {
    clave: 'oficios',
    nombre: 'Oficios',
    enlaces: [
      { a: '/oficios', texto: 'Oficios' },
      { a: '/minutas', texto: 'Minutas' },
      { a: '/acuerdos', texto: 'Acuerdos' },
    ],
  },
  {
    clave: 'reservas',
    nombre: 'Reservas',
    enlaces: [
      { a: '/reservas', texto: 'Reservas' },
      { a: '/espacios-recursos', texto: 'Espacios y recursos' },
    ],
  },
  {
    clave: 'evidencias',
    nombre: 'PTC',
    enlaces: [
      { a: '/evidencias', texto: 'Evidencias de PTC', ve: veEvidencias },
      { a: '/mis-evidencias', texto: 'Mis evidencias' },
    ],
  },
  {
    clave: 'contabilidad',
    nombre: 'Contabilidad',
    enlaces: [
      { a: '/contabilidad', texto: 'Estado financiero' },
      { a: '/gastos-contables', texto: 'Gastos y comisiones' },
      { a: '/clasificacion-contable', texto: 'Rubros y clasificación' },
    ],
  },
  {
    clave: 'badges',
    nombre: 'Badges',
    enlaces: [
      { a: '/badges', texto: 'Insignias emitidas' },
      { a: '/catalogo-badges', texto: 'Catálogo de insignias' },
    ],
  },
  {
    clave: 'cursos',
    nombre: 'Cursos',
    enlaces: [
      { a: '/gestion-cursos', texto: 'Cursos y diplomados' },
      { a: '/inscripciones-cursos', texto: 'Inscritos y revisiones' },
    ],
  },
  {
    clave: 'personas',
    nombre: 'Personas',
    base: true,
    enlaces: [
      { a: '/administracion/alumnos', texto: 'Alumnos', ve: llevaAlumnos },
      { a: '/administracion/empleados', texto: 'Empleados', ve: admin },
      { a: '/administracion/carreras', texto: 'Carreras y planes', ve: admin },
    ],
  },
  {
    clave: 'configuracion',
    nombre: 'Configuración',
    base: true,
    enlaces: [
      { a: '/administracion/modulos', texto: 'Módulos', ve: admin },
      { a: '/administracion/usuarios', texto: 'Usuarios', ve: admin },
      { a: '/administracion/grupos', texto: 'Grupos de permisos', ve: admin },
      { a: '/administracion/bitacora', texto: 'Bitácora', ve: admin },
    ],
  },
]

/** El módulo está encendido y esta persona puede entrar. */
export const usa = (perfil: Perfil | null, clave: string) =>
  perfil?.modulos.includes(clave) === true

/** Las áreas que ve esta persona, cada una solo con sus enlaces. */
export function areasDe(perfil: Perfil): Area[] {
  return AREAS.filter((area) => area.base || usa(perfil, area.clave))
    .map((area) => ({ ...area, enlaces: area.enlaces.filter((e) => !e.ve || e.ve(perfil)) }))
    .filter((area) => area.enlaces.length > 0)
}

/** A qué área pertenece una pantalla. */
export function areaDe(ruta: string): Area | undefined {
  const suya = (inicio: string) => (inicio === '/' ? ruta === '/' : ruta.startsWith(inicio))
  return AREAS.find((area) => [...area.enlaces.map((e) => e.a), ...(area.rutas ?? [])].some(suya))
}

/** Sin nada: lo que no se marca, no se da. */
export const NINGUNO: Permisos = {
  usa_tramites: false,
  usa_mantenimiento: false,
  usa_pagos: false,
  usa_solicitudes: false,
  usa_compras: false,
  usa_horarios: false,
  usa_docentes: false,
  usa_privacidad: false,
  usa_laboratorios: false,
  usa_comunicacion: false,
  usa_capacitacion: false,
  usa_atencion: false,
  usa_tablero: false,
  usa_extracurriculares: false,
  usa_oficios: false,
  usa_reservas: false,
  usa_contabilidad: false,
  usa_badges: false,
  usa_cursos: false,
  todos_los_documentos: false,
  documentos: [],
  puede_cancelar: false,
  ve_todo: false,
  registra_pagos: false,
  ve_reportes: false,
  empleados: false,
  configura_tramites: false,
  lleva_alumnos: false,
  mantenimiento: false,
  confirma_pagos: false,
  concilia_pagos: false,
  carga_adeudos: false,
  pone_plazo: false,
  pone_precios: false,
  ve_cuentas: false,
  maneja_compras: false,
  autoriza_compras: false,
  arma_horarios: false,
  ve_docentes: false,
  coordina_docentes: false,
  lleva_asistencia: false,
  maneja_laboratorios: false,
  publica_comunicacion: false,
  maneja_capacitacion: false,
  atiende_atencion: false,
  coordina_extracurriculares: false,
  libera_extracurriculares: false,
  maneja_oficios: false,
  maneja_reservas: false,
  usa_evidencias: false,
  ve_evidencias: false,
  maneja_contabilidad: false,
  autoriza_contabilidad: false,
  maneja_badges: false,
  maneja_cursos: false,
  quitados: [],
  documentos_quitados: [],
}

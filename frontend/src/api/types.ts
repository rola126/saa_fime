export type EstadoPago = 'pagado' | 'pendiente' | 'beca'

export interface Alumno {
  matricula: string
  nombre: string
  carrera: string
  plan: string
}

export interface Plan {
  clave: string
  duracion_semestres: number
  activo: boolean
}

export interface Carrera {
  id: number
  nombre: string
  siglas: string
  activa: boolean
  planes: Plan[]
}

export type TipoCampo = 'texto' | 'parrafo' | 'fecha' | 'numero' | 'anio' | 'eleccion' | 'semestre'

export interface CampoTipo {
  clave: string
  etiqueta: string
  tipo: TipoCampo
  opciones: string[]
  requerido: boolean
}

export interface Detalle {
  etiqueta: string
  valor: string
}

export interface Documento {
  folio: string
  tipo: string
  destinatario: string
  alumno: Alumno
  detalles: Detalle[]
  fecha: string
  emitido_por: string
  estado_pago: EstadoPago
  monto: string
  recibo: string
  observaciones: string
  cancelado: boolean
  motivo_cancelacion: string
}

export interface Pagina<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
  total_cobrado?: number | string
}

export interface TipoDocumento {
  id: number
  nombre: string
  costo: string
  /** Permite emitir a alumnos de carreras o planes inactivos (p. ej. egresados). */
  acepta_planes_inactivos: boolean
  campos: CampoTipo[]
}

export interface Perfil {
  username: string
  es_admin: boolean
  /** true cuando el backend está en el modo temporal de desarrollo sin login. */
  sin_login: boolean
}

export interface Verificacion {
  folio: string
  encontrado: boolean
  valido: boolean
  tipo: string | null
  nombre_parcial: string | null
  fecha: string | null
}

export interface DatosPago {
  estado_pago: EstadoPago
  monto: string
  recibo: string
  observaciones: string
}

export const ETIQUETA_PAGO: Record<EstadoPago, string> = {
  pagado: 'Pagado',
  pendiente: 'No pagado',
  beca: 'Beca',
}

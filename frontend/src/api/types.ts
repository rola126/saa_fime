export type EstadoPago = 'pagado' | 'pendiente' | 'beca'

export interface Alumno {
  matricula: string
  nombre: string
  carrera: string
  semestre: string
  promedio: string | null
}

export interface Documento {
  folio: string
  tipo: string
  alumno: Alumno
  periodo: string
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

export interface NuevoDocumento extends DatosPago {
  alumno: Omit<Alumno, 'promedio'> & { promedio?: string | null }
  tipo: number
  periodo: string
}

export const ETIQUETA_PAGO: Record<EstadoPago, string> = {
  pagado: 'Pagado',
  pendiente: 'No pagado',
  beca: 'Beca',
}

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
}

export interface Carrera {
  id: number
  nombre: string
  siglas: string
  planes: Plan[]
}

export type TipoCampo = 'texto' | 'parrafo' | 'fecha' | 'numero' | 'anio' | 'eleccion' | 'semestre'

export interface CampoTipo {
  clave: string
  etiqueta: string
  tipo: TipoCampo
  opciones: string[]
  requerido: boolean
  /** Texto ya escrito al abrir el formulario (se puede cambiar o, si es opcional, borrar). */
  valor_inicial: string
}

export interface Detalle {
  etiqueta: string
  valor: string
}

export interface Documento {
  folio: string
  codigo: string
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
  campos: CampoTipo[]
}

export interface Perfil {
  username: string
  es_admin: boolean
  /** true cuando el backend está en el modo temporal de desarrollo sin login. */
  sin_login: boolean
}

/** Lo que ve quien verifica: lo mismo que dice la hoja, sin datos de cobro. */
export interface DocumentoPublico {
  tipo: string
  folio: string
  /** Código de verificación en grupos: ABCD-EFGH-JKMN. */
  codigo: string
  nombre: string
  emisor: string
  fecha: string
  /** SHA-256 del PDF emitido. */
  huella_pdf: string
  detalles: Detalle[]
}

export type EstadoVerificacion = 'vigente' | 'cancelado' | 'alterado' | 'no_encontrado'

export interface Verificacion {
  encontrado: boolean
  estado: EstadoVerificacion
  valido: boolean
  documento: DocumentoPublico | null
  /** SHA-256 del archivo recibido (solo al verificar subiendo un PDF). */
  huella: string | null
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

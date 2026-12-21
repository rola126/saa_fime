export type EstadoPago = 'pagado' | 'pendiente' | 'beca' | 'gratis'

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

export type TipoCampo =
  | 'texto'
  | 'parrafo'
  | 'fecha'
  | 'mes_anio'
  | 'numero'
  | 'promedio'
  | 'anio'
  | 'eleccion'
  | 'semestre'
  | 'periodo'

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
  /** Número de tipo con dos dígitos: «01». */
  tipo_clave: string
  destinatario: string
  alumno: Alumno
  detalles: Detalle[]
  fecha: string
  emitido_por: string
  /** false en los documentos que siempre son gratis (no se captura su pago). */
  lleva_pago: boolean
  estado_pago: EstadoPago
  recibo: string
  observaciones: string
  cancelado: boolean
  motivo_cancelacion: string
  /** El documento se emitió con la fotografía del interesado. */
  tiene_foto: boolean
  /** false si está cancelado o «No pagado»: el servidor no entrega su PDF. */
  pdf_disponible: boolean
}

export interface Pagina<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export interface TipoDocumento {
  id: number
  clave: string
  nombre: string
  /** false si el documento siempre es gratis: no se pide el pago al emitirlo. */
  lleva_pago: boolean
  /** Permite emitir a alumnos de carreras o planes inactivos (p. ej. egresados). */
  acepta_planes_inactivos: boolean
  campos: CampoTipo[]
}

export interface Perfil {
  username: string
  es_admin: boolean
  /** true cuando el backend está en el modo temporal de desarrollo sin login. */
  sin_login: boolean
  /** El servidor tiene configurado el envío de documentos por correo. */
  correo_configurado: boolean
  /** Dominio al que se puede enviar un documento (p. ej. «uadec.edu.mx»). */
  correo_dominio: string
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
  detalles: Detalle[]
  tiene_foto: boolean
}

export type EstadoVerificacion = 'vigente' | 'cancelado' | 'alterado' | 'no_encontrado'

export interface Verificacion {
  encontrado: boolean
  estado: EstadoVerificacion
  valido: boolean
  documento: DocumentoPublico | null
}

export interface DatosPago {
  estado_pago: EstadoPago
  recibo: string
  observaciones: string
}

export const ETIQUETA_PAGO: Record<EstadoPago, string> = {
  pagado: 'Pagado',
  pendiente: 'No pagado',
  beca: 'Beca',
  gratis: 'Sin costo',
}

/** Resumen de documentos emitidos en un periodo (solo conteos, nunca montos). */
export interface ResumenReporte {
  desde: string | null
  hasta: string | null
  tipo: number | null
  total: number
  vigentes: number
  cancelados: number
  /** Solo documentos vigentes. */
  por_pago: { clave: EstadoPago; nombre: string; total: number }[]
  por_tipo: { nombre: string; total: number; cancelados: number }[]
  por_emisor: { nombre: string; total: number; cancelados: number }[]
  por_carrera: { nombre: string; total: number }[]
  /** Emitidos a lo largo del tiempo, con ceros: por día, o por mes en periodos largos. */
  serie: { agrupar: 'dia' | 'mes'; puntos: { fecha: string; total: number }[] }
}

/** Usuario tal como lo ve el administrador (nunca incluye la contraseña). */
export interface UsuarioGestion {
  id: number
  username: string
  first_name: string
  last_name: string
  email: string
  /** true = administrador; false = secretaria. */
  es_admin: boolean
  is_active: boolean
  last_login: string | null
  documentos: number
}

export interface PlanGestion {
  id: number
  carrera: number
  clave: string
  duracion_semestres: number
  activo: boolean
}

export interface CarreraGestion {
  id: number
  nombre: string
  siglas: string
  activa: boolean
  planes: PlanGestion[]
}

export type FormatoHoja = 'oficial' | 'sencillo'

export const ETIQUETA_TIPO_CAMPO: Record<TipoCampo, string> = {
  texto: 'Texto corto',
  parrafo: 'Párrafo',
  fecha: 'Fecha',
  mes_anio: 'Mes y año',
  numero: 'Número',
  promedio: 'Promedio (de 0 a 100, hasta 2 decimales)',
  anio: 'Año (4 dígitos)',
  eleccion: 'Elegir de una lista',
  semestre: 'Semestre (1 hasta la duración de la carrera)',
  periodo: 'Periodo escolar (se calcula con la fecha de expedición)',
}

/** Campo que se captura al emitir un documento. */
export interface CampoGestion {
  id: number
  tipo_documento: number
  clave: string
  etiqueta: string
  tipo: TipoCampo
  /** Solo para «Elegir de una lista»: una opción por línea. */
  opciones: string
  requerido: boolean
  valor_inicial: string
  orden: number
}

/** Algo que se puede escribir entre llaves en el texto de la hoja. */
export interface VariablePlantilla {
  clave: string
  descripcion: string
  /** true si es un campo de este documento; false si es un dato del sistema. */
  campo: boolean
}

export interface TipoGestion {
  id: number
  clave: string
  nombre: string
  formato: FormatoHoja
  cuerpo: string
  folio_prefijo: string
  firmante_cargo: string
  firmante_nombre: string
  activo: boolean
  lleva_pago: boolean
  acepta_planes_inactivos: boolean
  documentos: number
  campos: CampoGestion[]
  variables: VariablePlantilla[]
  /** Los documentos de fábrica no cambian de nombre. */
  de_fabrica: boolean
}

/** El texto de la hoja ya con datos de muestra, tal como lo calcula el servidor. */
export interface VistaPrevia {
  titulo: string
  texto: string
  firmante: { nombre: string; cargo: string }
}

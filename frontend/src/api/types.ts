export type EstadoPago = 'pagado' | 'pendiente' | 'beca' | 'gratis'

export interface Alumno {
  matricula: string
  nombre: string
  carrera: string
  plan: string
}

export type EstadoAlumno = 'activo' | 'egresado' | 'baja' | 'por_clasificar'

export const ETIQUETA_ESTADO: Record<EstadoAlumno, string> = {
  activo: 'Activo',
  egresado: 'Egresado',
  baja: 'Baja',
  por_clasificar: 'Inactivo, por clasificar',
}

/** Lo que dice el padrón de un alumno, para autocompletar el formulario de emisión. */
export interface AlumnoConsulta extends Alumno {
  estado: EstadoAlumno
  semestre: number | null
  situacion: 'regular' | 'irregular' | ''
  /** Sus documentos vigentes del último mes, los haya hecho quien los haya hecho. */
  recientes: { tipo: number; fecha: string; emitido_por: string }[]
  /** Cuotas internas que no pagó a tiempo: no se le puede hacer ninguno. */
  cuotas: string[]
  /** Todo lo que debe, venza cuando venza. */
  debe: string[]
  /** Ya se revisó si debía de ciclos anteriores. */
  cuenta_revisada: boolean
}

export interface Plan {
  id?: number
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
  | 'ciclo'
  | 'numero'
  | 'promedio'
  | 'anio'
  | 'eleccion'
  | 'semestre'
  | 'periodo'
  | 'vacaciones'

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
  /** `null`: su tipo no lleva folio (se identifica por `codigo`). */
  folio: string | null
  codigo: string
  tipo: string
  /** Número de tipo con dos dígitos: «01». */
  tipo_clave: string
  destinatario: string
  /** `null` en los documentos de empleados. */
  alumno: Alumno | null
  /** Matrícula o expediente. */
  identificador?: string
  /** false: la hoja salió sin código ni QR. */
  con_validacion?: boolean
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
  cancelado_por?: string | null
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
  /** A quién se le emite, según su estado en el padrón. */
  para: Exclude<EstadoAlumno, 'por_clasificar'>
  /** Dice que no debe nada: solo se emite si es así. */
  sin_adeudos: boolean
  campos: CampoTipo[]
  /** false: quien entró no tiene permiso para este documento. */
  puede_emitir?: boolean
  /** Se emite a un empleado (por expediente), no a un alumno. */
  para_empleados?: boolean
}

export interface Perfil {
  username: string
  es_admin: boolean
  /** Claves de los módulos encendidos a los que puede entrar. */
  modulos: string[]
  /** El servidor tiene configurado el envío de documentos por correo. */
  correo_configurado: boolean
  /** Dominio al que se puede enviar un documento (p. ej. «uadec.edu.mx»). */
  correo_dominio: string
  /** `https://…` de los alumnos y externos; vacía si usan esta misma. */
  direccion_alumnos?: string
  /** Lo que se le permite (el administrador puede todo). */
  permisos?: {
    emite: boolean
    cancela: boolean
    /** Caja: registra el pago de los documentos de otros. */
    registra_pagos?: boolean
    ve_reportes: boolean
    /** Tipos de documento, vacaciones, y puestos y firmas. */
    configura?: boolean
    /** Ver la lista de alumnos y cambiar su carrera y su estado. */
    lleva_alumnos?: boolean
    mantenimiento: boolean
    confirma_pagos?: boolean
    concilia_pagos?: boolean
    carga_adeudos?: boolean
    pone_plazo?: boolean
    pone_precios?: boolean
    ve_cuentas?: boolean
    maneja_compras?: boolean
    autoriza_compras?: boolean
    arma_horarios?: boolean
    ve_docentes?: boolean
    coordina_docentes?: boolean
    lleva_asistencia?: boolean
    maneja_laboratorios?: boolean
    publica_comunicacion?: boolean
    maneja_capacitacion?: boolean
    atiende_atencion?: boolean
    usa_tablero?: boolean
    coordina_extracurriculares?: boolean
    libera_extracurriculares?: boolean
    maneja_oficios?: boolean
    maneja_reservas?: boolean
    ve_evidencias?: boolean
    maneja_contabilidad?: boolean
    autoriza_contabilidad?: boolean
    maneja_badges?: boolean
    maneja_cursos?: boolean
  }
}

/** Lo que se le da a una persona o a un grupo; `usa_…` es entrar a ese módulo. */
export interface Permisos {
  usa_tramites: boolean
  usa_mantenimiento: boolean
  usa_pagos: boolean
  usa_solicitudes: boolean
  usa_compras: boolean
  usa_horarios: boolean
  usa_docentes: boolean
  usa_privacidad: boolean
  usa_laboratorios: boolean
  usa_comunicacion: boolean
  usa_capacitacion: boolean
  usa_atencion: boolean
  usa_tablero: boolean
  usa_extracurriculares: boolean
  usa_oficios: boolean
  usa_reservas: boolean
  usa_contabilidad: boolean
  usa_badges: boolean
  usa_cursos: boolean
  /** Emite todos, también los que se creen después. */
  todos_los_documentos: boolean
  documentos: number[]
  puede_cancelar: boolean
  /** false: solo ve lo que emite. */
  ve_todo: boolean
  /** Caja: ver los documentos de todos y registrar su pago. */
  registra_pagos: boolean
  ve_reportes: boolean
  /** Emitir y ver documentos de empleados. */
  empleados: boolean
  /** Tipos de documento, vacaciones, y puestos y firmas. */
  configura_tramites: boolean
  /** Ver la lista de alumnos y cambiar su carrera y su estado. */
  lleva_alumnos: boolean
  /** Ver y atender las fallas de todos. */
  mantenimiento: boolean
  /** Validar pagos, anularlos y ver el corte. */
  confirma_pagos: boolean
  /** Cotejar los pagos con el banco. */
  concilia_pagos: boolean
  /** Cargar y cancelar lo que deben los alumnos; verlo va con entrar. */
  carga_adeudos: boolean
  /** Poner cuántos días hay para pagar la cuota del ciclo. */
  pone_plazo: boolean
  /** Agregar conceptos y cambiar sus precios. */
  pone_precios: boolean
  /** Ver qué entró y salió de la cuenta y qué no cuadra, sin cambiar nada. */
  ve_cuentas: boolean
  /** Hacer las órdenes de compra; pedir lo que hace falta va con entrar. */
  maneja_compras: boolean
  /** Autorizar órdenes de compra, y cancelar las ya autorizadas. */
  autoriza_compras: boolean
  /** Materias, grupos, salones y horarios; verlos va con entrar. */
  arma_horarios: boolean
  /** Lo de todos los docentes: verlo y coordinarlo; lo suyo va con entrar. */
  ve_docentes: boolean
  coordina_docentes: boolean
  /** Ver la asistencia de todos los docentes, anotarla y justificarla. */
  lleva_asistencia: boolean
  /** Administrar catálogo de material y resolver adeudos de laboratorio. */
  maneja_laboratorios: boolean
  /** Publicar fechas del calendario interno y avisos oficiales. */
  publica_comunicacion: boolean
  /** Registrar capacitaciones, constancias PDF y descargar Excel. */
  maneja_capacitacion: boolean
  /** Asignar, responder y cerrar casos de atención a alumnos. */
  atiende_atencion: boolean
  /** Aprobar o rechazar actividades AE, áreas, avance y rezago. */
  coordina_extracurriculares: boolean
  /** También aprueba actividades, libera AE1-AE6 y emite constancias. */
  libera_extracurriculares: boolean
  /** Emitir oficios, acuses, series, minutas y acuerdos. */
  maneja_oficios: boolean
  /** Administrar catálogo, autorizar, entregar, recibir devoluciones y Excel. */
  maneja_reservas: boolean
  usa_evidencias: boolean
  ve_evidencias: boolean
  /** Operar catálogos, clasificar, gastos directos, comisiones, conciliar salidas y cerrar mes. */
  maneja_contabilidad: boolean
  /** Autorizar gastos directos, anular autorizados y reabrir meses cerrados. */
  autoriza_contabilidad: boolean
  /** Crear insignias, emitir individual o masivamente, revocar y exportar Excel. */
  maneja_badges: boolean
  /** Crear cursos, módulos, evaluaciones, revisar entregas y emitir constancias. */
  maneja_cursos: boolean
  /** Solo en una persona: lo que no puede aunque lo dé su grupo. */
  quitados?: Interruptor[]
  documentos_quitados?: number[]
}

/** Los permisos de sí o no. */
export type Interruptor = Exclude<keyof Permisos, 'documentos' | 'quitados' | 'documentos_quitados'>

/** Permisos que comparten varias personas (no confundir con un grupo de clases). */
export interface GrupoPermisos extends Permisos {
  id: number
  nombre: string
  personas: number
  miembros?: number[]
}

/** Puesto óptimo recomendado con explicación clara y control interno. */
export interface PlantillaGrupo {
  clave: string
  nombre: string
  quien: string
  resumen: string
  segregacion: string
  permisos: Record<Interruptor, boolean>
  grupo_id: number | null
  coincide: boolean
}

/** Un módulo del catálogo, con los permisos que reparte; el primero es entrar. */
export interface ModuloGestion {
  clave: string
  nombre: string
  descripcion: string
  activo: boolean
  permisos: { clave: Interruptor; etiqueta: string }[]
}

/** Lo que ve quien verifica: lo mismo que dice la hoja, sin datos de cobro. */
export interface DocumentoPublico {
  tipo: string
  folio: string | null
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

/** Lo que se capturó al emitir un documento, para hacer otro con los mismos datos. */
export interface Captura extends DatosPago {
  /** Vacío si no se sabe cuál es: lo elige la persona. */
  tipo: number | null
  /** Uno de los dos, según a quién se emitió. */
  alumno?: Alumno
  expediente?: string
  campos: Record<string, string>
  /** Como «data:image/jpeg;base64,…», o vacía. */
  foto: string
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
  /** true = administrador; false = personal. */
  es_admin: boolean
  /** Lo propio, sin contar sus grupos; `null` en los administradores (pueden todo). */
  permisos?: Permisos | null
  grupos: number[]
  grupos_nombres?: string[]
  is_active: boolean
  last_login: string | null
  documentos: number
  /** Ya configuró su app de códigos. */
  usa_codigo: boolean
}

/** Para configurar la app de códigos: la clave y el QR por filas (`1` = cuadro oscuro). */
export interface AppDeCodigos {
  clave: string
  qr: string[]
}

/** Un renglón de la bitácora. */
export interface Evento {
  id: number
  fecha: string
  usuario: string
  ip: string | null
  accion: string
  objeto: string
  detalle: string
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
  ciclo: 'Ciclo escolar (enero – junio o agosto – diciembre)',
  numero: 'Número',
  promedio: 'Promedio (de 0 a 100, hasta 2 decimales)',
  anio: 'Año (4 dígitos)',
  eleccion: 'Elegir de una lista',
  semestre: 'Semestre (1 hasta la duración de la carrera)',
  periodo: 'Periodo escolar (se calcula con la fecha de expedición)',
  vacaciones: 'Periodo vacacional (lo define el administrador)',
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
  /** Puesto elegido para firmar; `null` = el Director. */
  puesto_firmante: number | null
  /** Quién firma hoy (ya resuelto). */
  firmante: { nombre: string; cargo: string }
  activo: boolean
  lleva_pago: boolean
  acepta_planes_inactivos: boolean
  para_bajas: boolean
  sin_adeudos: boolean
  /** false: la hoja sale sin recuadro de validación. */
  lleva_validacion?: boolean
  /** Los alumnos lo pueden pedir en su página. */
  en_linea: boolean
  para_empleados?: boolean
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

// --- Alumnos y padrón de estudiantes (administración) -----------------------------------

export interface AlumnoGestion {
  id: number
  matricula: string
  nombre: string
  carrera: string
  plan: string
  correo: string
  semestre: number | null
  /** Código del padrón: AR, AI, NI… */
  estatus: string
  situacion: 'regular' | 'irregular' | ''
  estado: EstadoAlumno
  documentos: number
}

export interface Pagina<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export interface CargaPadron {
  id: number
  fecha: string
  usuario: string
  archivo: string
  ciclo: string
  fecha_del_padron: string
  nuevos: number
  actualizados: number
  sin_cambios: number
  reactivados: number
  desactivados: number
}

export interface ResumenAlumnos {
  total: number
  activos: number
  egresados: number
  bajas: number
  por_clasificar: number
  /** De los activos: el padrón no la trae. */
  sin_carrera: number
  ultima_carga: CargaPadron | null
}

/** Qué hacer con quien dejó de aparecer en el padrón (el archivo no dice por qué). */
export interface Empleado {
  id: number
  expediente: string
  nombre: string
  /** AAAA-MM-DD; `null` si no venía en el machote. */
  fecha_ingreso: string | null
  fecha_relacion_laboral: string | null
  puesto: string
}

export interface CargaEmpleados {
  nuevos: number
  actualizados: number
  sin_cambios: number
}

export interface Puesto {
  id: number
  cargo: string
  /** Vacío: en la hoja sale solo el puesto. */
  nombre: string
  es_director: boolean
}

export interface PeriodoVacacional {
  id: number
  inicio: string
  fin: string
  validado: boolean
  /** Como sale impreso: «del 20 de diciembre de 2026 al 4 de enero de 2027». */
  texto: string
}

export type EstrategiaBajas = 'despues' | 'semestre' | 'egresados' | 'bajas'

interface PersonaDelPadron {
  matricula: string
  nombre: string
}

/** Alumno inactivo que vuelve a aparecer en el padrón: se pregunta si se reactiva. */
export interface Reaparecido extends PersonaDelPadron {
  estado: string
  estado_etiqueta: string
}

export interface VistaPreviaPadron {
  archivo: string
  ciclo: string
  fecha: string
  total: number
  nuevos: number
  cambian: number
  sin_cambios: number
  reaparecen: number
  bajas: number
  activos_actuales: number
  sin_correo: number
  al_irse: Record<EstrategiaBajas, { egresados: number; bajas: number; por_clasificar: number }>
  por_estatus: { codigo: string; etiqueta: string; total: number }[]
  /** Todos los inactivos que reaparecen (no solo ejemplos): de aquí se elige a quién reactivar. */
  reaparecidos: Reaparecido[]
  ejemplos: {
    nuevos: PersonaDelPadron[]
    cambian: (PersonaDelPadron & { cambios: string[] })[]
    bajas: PersonaDelPadron[]
  }
  advertencias: string[]
  requiere_confirmar_bajas: boolean
}

export interface PadronEstado {
  cargado: boolean
  ciclo: string
  fecha: string
}

export type EstadoFalla = 'nueva' | 'en_proceso' | 'terminada' | 'descartada'

export const ESTADO_FALLA: Record<EstadoFalla, string> = {
  nueva: 'Nueva',
  en_proceso: 'En proceso',
  terminada: 'Terminada',
  descartada: 'Descartada',
}

export const CATEGORIA_FALLA = {
  electrico: 'Eléctrico e iluminación',
  clima: 'Clima',
  agua: 'Agua y drenaje',
  computo: 'Cómputo y red',
  laboratorio: 'Equipo de laboratorio',
  mobiliario: 'Mobiliario y edificio',
  limpieza: 'Limpieza',
  otro: 'Otro',
}

/** Falla de las instalaciones que alguien reportó, o la limpieza que pidió. */
export interface Falla {
  id: number
  folio: string
  titulo: string
  lugar: string
  categoria: keyof typeof CATEGORIA_FALLA
  urgente: boolean
  detalle: string
  responsable: string
  estado: EstadoFalla
  reportada_por: string
  alumno_matricula?: string
  fotos?: number[]
  fecha: string
  equipo: number | null
  equipo_nombre: string | null
}

export interface FallaDetalle extends Falla {
  avances: {
    id: number
    estado: EstadoFalla
    nota: string
    /** Solo se lo manda a quien atiende. */
    costo?: string | null
    usuario: string
    fecha: string
  }[]
}

/** Cada cuántos días. */
export const CADA = {
  1: 'Cada día',
  7: 'Cada semana',
  14: 'Cada dos semanas',
  30: 'Cada mes',
  91: 'Cada tres meses',
  182: 'Cada seis meses',
  365: 'Cada año',
}

/** Lo que se limpia y se revisa cada tanto (TPM). */
export interface Rutina {
  id: number
  titulo: string
  lugar: string
  equipo: number | null
  equipo_nombre: string | null
  categoria: keyof typeof CATEGORIA_FALLA
  /** Uno por renglón. */
  puntos: string
  cada: number
  cada_texto: string
  toca: string
  /** Nulo: quien atiende mantenimiento. */
  quien: number | null
  quien_nombre: string | null
  activa: boolean
}

export interface RutinaDetalle extends Rutina {
  /** Lo que ya se reportó de cada punto y sigue sin arreglarse. */
  fallas: { punto: string; folio: string }[]
  revisiones: {
    id: number
    tocaba: string
    fecha: string
    usuario: string
    mal: string
    nota: string
  }[]
}

export interface RutinasPorLugar {
  lugar: string
  total: number
  atrasadas: number
  /** Por ciento de los últimos 30 días; nulo si no ha tocado ninguna. */
  a_tiempo: number | null
}

/** Algo que se gasta; las cantidades llegan como texto. */
export interface Insumo {
  id: number
  nombre: string
  tipo: 'limpieza' | 'mantenimiento'
  unidad: string
  /** A dónde entra lo que se compra. */
  almacen: string
  /** Avisar cuando queden. */
  minimo: string
  /** Cuánto debe haber. */
  deseado: string
  activo: boolean
  hay: string
  por_llegar: string
  /** Lo que conviene pedir. */
  falta: string
}

export const TIPO_DE_MOVIMIENTO = {
  salida: 'Salió',
  entrada: 'Entró',
  traslado: 'Se cambió de almacén',
  conteo: 'Se contó',
}

export interface InsumoDetalle extends Insumo {
  almacenes: { almacen: string; hay: string }[]
  /** Lo que salió en los últimos 30 días. */
  usado: string
  movimientos: {
    id: number
    tipo: keyof typeof TIPO_DE_MOVIMIENTO
    /** Con signo. */
    cantidad: string
    almacen: string
    nota: string
    usuario: string
    fecha: string
  }[]
}

export interface ResumenInsumos {
  almacenes: string[]
  por_pedir: Insumo[]
}

export interface Equipo {
  id: number
  nombre: string
  lugar: string
  numero: string
  marca: string
  materias: string
  por_reparar: boolean
  /** Solo se lo manda a quien atiende. */
  gastado?: string | null
  baja: string | null
  motivo_baja: string
}

export interface EquipoDetalle extends Equipo {
  fallas: Falla[]
}

export interface TallerResumen {
  lugar: string
  total: number
  por_reparar: number
  gastado: string
}

/** Algo que se cobra. Los importes viajan como texto para no perder centavos. */
export interface Concepto {
  id: number
  clave: number
  nombre: string
  precio: string
  es_inscripcion: boolean
  /** A quién se le cobra. */
  para: TipoPersona[]
  /** Se anuncia en la página de alumnos y externos, a quien se le cobra. */
  en_linea: boolean
  /** Se le carga al alumno por ciclo, en Adeudos, y solo se paga desde ahí. */
  en_cuenta: boolean
  /** La cuota interna: se carga sola a los activos y, vencido su plazo, no hay otro servicio. */
  cada_ciclo: boolean
  /** Lo que se debe se puede pagar en partes; la cuota interna, nunca. */
  en_parcialidades: boolean
  /** Ya pagado, alguien tiene que hacerlo y darlo: una constancia, una credencial. */
  se_entrega: boolean
  activo: boolean
}

/** Un alumno en la lista de adeudos. */
export interface Cuenta {
  matricula: string
  nombre: string
  carrera: string
  semestre: number | null
  /** `null` si no debe nada. */
  debe: string | null
  /** Ya se cargó lo que debía de antes. */
  revisado: boolean
  /** Qué debe, cada cosa en una línea. */
  adeudos: string[]
}

/** Algo que se debe y se puede pagar hoy, todo o, si acepta parcialidades, una parte. */
export interface PorPagar {
  id: number
  monto: string
  /** Lo que falta: baja con cada pago que se valida. */
  saldo: string
  parcialidades: boolean
}

export interface Adeudo extends PorPagar {
  concepto: string
  semestre: string
  /** La materia del examen, por ejemplo. */
  detalle: string
  situacion: 'por_cobrar' | 'en_ficha' | 'pagado' | 'cancelado' | 'condonado'
  ficha: number | null
  /** El día que lo pagó. */
  pagado: string | null
  /** El último día para pagar la cuota de este ciclo, si ya se dijo cuántos hay. */
  limite: string | null
  /** Los pagos ya validados, del más viejo al más nuevo. */
  abonos: { ficha: number; fecha: string; monto: string }[]
  cargado: string
  /** `null`: lo cargó el sistema, al empezar el ciclo. */
  cargado_por: string | null
  cancelado: string | null
  cancelado_por: string | null
  motivo: string
}

export interface CuentaDetalle extends Omit<Cuenta, 'adeudos'> {
  adeudos: Adeudo[]
  revisada: { fecha: string; por: string } | null
}

export interface ResumenAdeudos {
  por_cobrar: string
  deben: number
  al_corriente: number
  sin_revisar: number
  /** Cuántos tienen cargada la cuota de un ciclo que ya no van a cursar. */
  ya_no_son_alumnos: number
  /** Quienes causaron baja o reingresaron, según el padrón, y no se les ha cobrado. */
  sin_su_cobro: Record<'baja' | 'reingreso', { matricula: string; nombre: string }[]>
  /** La cuota interna, si ya se marcó cuál es; sin días, nadie ha puesto el plazo. */
  cuota: { nombre: string; dias_para_pagar: number | null } | null
  /** Cómo va cada cobro: la cuota de un ciclo, los exámenes especiales de otro. */
  cobros: {
    cobro: string
    nombre: string
    cargados: number
    pagados: number
    pagado: string
    falta: string
  }[]
  /** Lo cargado a varios en la última semana que quien pregunta puede deshacer. */
  cargas: { cargado: string; por: string; nombre: string; alumnos: number; total: string }[]
  semestres: { clave: string; texto: string }[]
  /** El ciclo que toca cobrar. */
  por_cargar: string
}

/** Todo el catálogo: lo que solo se compra no lleva clave ni precio. */
export interface Producto extends Omit<Concepto, 'clave' | 'precio'> {
  clave: number | null
  precio: string | null
  /** Nuestro número de parte. */
  numero: string
  /** Pieza, caja, hora… */
  unidad: string
  se_compra: boolean
}

export interface Proveedor {
  id: number
  nombre: string
  rfc: string
  telefono: string
  correo: string
}

/** Cómo se le compró algo a un proveedor la última vez. */
export interface Comprado {
  producto: number
  proveedor: string
  fecha: string
  numero_proveedor: string
  costo: string
}

export const SITUACION_ORDEN = {
  por_autorizar: 'Por autorizar',
  autorizada: 'Autorizada',
  pedida: 'Pedida',
  parcial: 'Llegó una parte',
  recibida: 'Recibida',
  cancelada: 'Cancelada',
} as const
export type SituacionOrden = keyof typeof SITUACION_ORDEN

/** Cómo se le hizo llegar al proveedor. */
export const MEDIO_PEDIDO = {
  correo: 'Por correo',
  whatsapp: 'Por WhatsApp',
  telefono: 'Por teléfono',
  en_persona: 'En persona',
  en_linea: 'En su página',
} as const
export type MedioPedido = keyof typeof MEDIO_PEDIDO

export interface RenglonDeOrden {
  id: number
  nombre: string
  /** Número de parte: el nuestro y el del proveedor. */
  numero: string
  numero_proveedor: string
  unidad: string
  cantidad: string
  costo: string
  importe: string
  /** Lo que alguien pidió y aquí se compra. */
  requerido: number | null
  pedido?: Pick<Requisicion, 'id' | 'folio' | 'motivo'> & { pidio: string }
  /** Cuánto ha llegado, en todas sus entregas. */
  recibido: string
}

/** Una de las cosas que alguien necesita, y en qué va. */
export interface Requerido {
  id: number
  nombre: string
  unidad: string
  cantidad: string
  situacion: Exclude<SituacionOrden, 'cancelada'> | 'por_atender' | 'descartada'
  /** Cómo se está comprando, sin costos. */
  comprado:
    | (Pick<RenglonDeOrden, 'id' | 'nombre' | 'unidad' | 'cantidad' | 'recibido'> & {
        orden: number
        folio: string
        proveedor: string
      })
    | null
  /** Por qué no se va a comprar. */
  motivo: string
  descarto: string | null
  descartado: string | null
}

/** Una solicitud de compra: qué se necesita y para qué. */
export interface Requisicion {
  id: number
  /** «SC-0001». */
  folio: string
  motivo: string
  renglones: Requerido[]
  situacion: 'por_atender' | 'en_compra' | 'terminada' | 'descartada'
  creada: string
  creada_por: string
}

export interface Recepcion {
  id: number
  fecha: string
  /** El papel con que llegó: remisión o factura. */
  remision: string
  notas: string
  recibio: string
  creada: string
  /** La evidencia; cada una se abre aparte. */
  fotos: number[]
  recibidos: { nombre: string; unidad: string; cantidad: string }[]
}

export const MEDIO_PAGO = {
  transferencia: 'Transferencia',
  cheque: 'Cheque',
  tarjeta: 'Tarjeta',
} as const
export type MedioPago = keyof typeof MEDIO_PAGO

/** Cómo se paga la factura, según su XML. */
export const METODO_PAGO = {
  PUE: 'De contado (PUE)',
  PPD: 'Se paga después o en parcialidades (PPD)',
} as const

/** No se borra: se anula y dice por qué. */
interface Evidencia {
  id: number
  fecha: string
  motivo_anulacion: string
  anulado_por: string | null
  anulado: string | null
}

export interface PagoAProveedor extends Evidencia {
  monto: string
  medio: MedioPago
  /** Clave de rastreo o número de cheque. */
  clave: string
  /** Por qué se pagó antes de que llegara. */
  motivo: string
  pagado_por: string
  registrado: string
  /** El día que salió de la cuenta, si ya se concilió. */
  en_banco: string | null
  /** El que manda el proveedor por cada pago de una factura que no es de contado. */
  complemento: number | null
  espera_complemento: boolean
}

export interface FacturaDeCompra extends Evidencia {
  folio: string
  /** Vacío en las que se guardaron sin su XML. */
  folio_fiscal: string
  metodo: keyof typeof METODO_PAGO | ''
  total: string
  saldo: string
  guardada_por: string
  guardada: string
  /** La página del SAT, ya con los datos de esta factura. */
  enlace_sat: string
  /** Cuándo se guardó lo que contestó el SAT; nulo si falta. */
  verificada: string | null
  verificada_por: string | null
  pagos: PagoAProveedor[]
}

export const CUENTA_ORDEN = {
  sin_factura: 'Sin factura',
  por_pagar: 'Por pagar',
  pagada: 'Pagada',
} as const

export interface OrdenDeCompra {
  id: number
  /** «OC-0001». */
  folio: string
  proveedor: Proveedor
  renglones: RenglonDeOrden[]
  /** Por ciento, sobre todo lo de la orden. */
  iva: number
  subtotal: string
  monto_iva: string
  total: string
  notas: string
  situacion: SituacionOrden
  /** Se regresa al autorizar, para no autorizar algo que cambió mientras se veía. */
  cambiada: string
  cambiada_por: string | null
  creada: string
  creada_por: string
  autorizada: string | null
  autorizada_por: string | null
  pedida: string | null
  pedida_por: string | null
  medio: MedioPedido | ''
  /** El número que le puso el proveedor a este pedido. */
  pedido_proveedor: string
  /** Cuando ya no se espera nada más. */
  recibida: string | null
  recepciones: Recepcion[]
  cancelada: string | null
  cancelada_por: string | null
  motivo: string
  facturas: FacturaDeCompra[]
  /** Se pagaron antes de que llegara; al guardarla, se ligan. */
  pagos_sin_factura: PagoAProveedor[]
  /** Lo autorizado que no tiene factura ni se ha pagado sin ella. */
  por_facturar: string
  /** En qué va su pago, que no siempre espera a que llegue todo. */
  cuenta: keyof typeof CUENTA_ORDEN
  /** Con IVA, sin contar lo anulado. */
  valor_recibido: string
  facturado: string
  pagado: string
}

/** Lo que se anuncia de un concepto. */
export type Servicio = Pick<Concepto, 'id' | 'nombre' | 'precio'>

/** Lo que ve quien no es alumno, sin cuenta. */
export interface ServiciosPublicos {
  servicios: Record<'externo' | 'exalumno', Servicio[]>
  /** Domicilio y teléfono, en renglones. */
  direccion: string[]
}

/** Quién paga: hay cosas que solo se le cobran a unos. */
export type TipoPersona = 'alumno' | 'exalumno' | 'externo'

export const TIPO_PERSONA: Record<TipoPersona, string> = {
  alumno: 'Alumno',
  exalumno: 'Exalumno',
  externo: 'Externo',
}

export type SituacionFicha = 'por_pagar' | 'por_rastrear' | 'vencida' | 'pagada'

export const SITUACION_FICHA: Record<SituacionFicha, string> = {
  por_pagar: 'Por pagar',
  por_rastrear: 'Por validar',
  vencida: 'Vencida',
  pagada: 'Validada',
}

/** Lo que se validó que se pagó de una ficha; con `anulado`, ya no cuenta. */
export interface PagoDeFicha {
  id: number
  fecha: string
  monto: string
  clave: string
  motivo: string
  confirmado_por: string
  confirmado: string
  motivo_anulacion: string
  anulado_por: string | null
  anulado: string | null
  /** El renglón del banco: con él está conciliado; sin él, solo validado. */
  deposito: {
    fecha: string
    descripcion: string
    archivo: string
    subido: string
    subido_por: string
    /** Vacío si se ligó solo, por su folio. */
    conciliado_por: string | null
  } | null
  recibo: ReciboDePago | null
}

/** El recibo oficial, que se hace en el sistema de la Universidad. */
export interface ReciboDePago {
  folio: string
  /** Si ya se subió su PDF, que se pide aparte. */
  con_pdf: boolean
  guardado_por: string
  guardado: string
}

/** La hoja con la que el alumno paga en el banco. */
export interface FichaDePago {
  id: number
  referencia: string
  /** Va en su enlace y en su QR: con él, quien paga la revisa y avisa. */
  codigo: string
  tipo: TipoPersona
  /** Quién paga; sin matrícula si es un cliente registrado por su nombre. */
  alumno: { matricula: string; nombre: string }
  /** El número de ese cliente. */
  tercero: number | null
  /** Todo lo que cobra, en una línea. */
  concepto: string
  renglones: {
    concepto: string
    cantidad: number
    precio: string
    importe: string
    /** Es algo que debe y se puede pagar en partes. */
    en_parcialidades: boolean
  }[]
  monto: string
  creada: string
  vence: string
  /** Cuándo avisó el alumno que ya pagó, o se subió la foto de su ticket. */
  avisada: string | null
  /** El del ticket o la clave de rastreo que dio el alumno. */
  folio_ticket: string
  /** El día que pagó, como lo puso él al avisar. */
  fecha_ticket: string | null
  /** Por qué no se aceptó su último aviso. */
  rechazo: string
  /** Cuándo dijo quien paga si está bien lo que se le cargó. */
  revisada: string | null
  /** Lo que dice que está mal; vacío si está bien. */
  objecion: string
  documento: DocumentoDeFicha | null
  /** Lo que ya pagó y falta darle; uno por cada pieza. */
  por_entregar: string[]
  /** Cuándo se anotó a mano que ya se le dio, quién y qué. */
  entregada: string | null
  entregada_por: string | null
  nota_de_entrega: string
  situacion: SituacionFicha
  /** `null` si se la hizo el alumno en su página. */
  creada_por: string | null
  /** Del más reciente al más antiguo. */
  pagos: PagoDeFicha[]
  /** Las fotos de su ticket; cada una se pide aparte. */
  fotos: number[]
}

/** El que hizo la secretaria y se libera con el pago. */
export interface DocumentoDeFicha {
  codigo: string
  folio: string | null
  nombre: string
  fecha: string
  cancelado: boolean
  recibo: string
}

/** Lo que ha pagado un alumno u otro cliente, sin lo anulado. */
export interface HistorialDePagos {
  alumno: FichaDePago['alumno']
  /** Todo lo validado; de eso, `conciliado` ya está en el banco. */
  total: string
  conciliado: string
  pagos: {
    ficha: number
    referencia: string
    concepto: string
    fecha: string
    monto: string
    clave: string
    conciliado: boolean
    /** Número del recibo oficial, si ya se guardó. */
    recibo: string
  }[]
  /** Marcado «Pagado» en Trámites, sin ficha: no se sabe el monto. */
  a_mano: DocumentoDeFicha[]
}

export interface Cobrado {
  pagos: number
  total: string
}

/** Lo que ya está en el banco y lo que solo se validó: nunca se suman juntos. */
export interface Separado {
  conciliado: Cobrado
  validado: Cobrado
}

/** Lo cobrado en un periodo, por la fecha del depósito y sin lo anulado. */
export interface CorteDePagos extends Separado {
  por_concepto: (Separado & { id: number; nombre: string })[]
  /** Alumnos, exalumnos y externos. */
  por_tipo: (Separado & { id: TipoPersona; nombre: string })[]
  por_mes: (Separado & { mes: string; dias: (Separado & { fecha: string })[] })[]
}

/** Los movimientos del banco de un periodo, repartidos en lo que ya se sabe y lo que falta. */
export interface LadoDeLaCuenta extends Cobrado {
  por_conciliar: Cobrado
  /** Por concepto, si entró; por proveedor, si salió. */
  de_que: { nombre: string; total: string }[]
}

type Pendiente = Cobrado & { desde: string | null }
/** De las órdenes solo se sabe cuántas son. */
type PendienteDeOrden = { pagos: number; total?: undefined; desde?: undefined }

/** Lo que ve el secretario administrativo; sin el módulo de Compras, solo lo que entró. */
export interface EntradasYSalidas {
  /** El último día que se ha subido del banco. */
  ultimo: string | null
  entro: LadoDeLaCuenta
  salio: LadoDeLaCuenta | null
  /** De cualquier fecha. */
  no_cuadra: {
    depositos: Pendiente
    por_devolver: Pendiente
    validados: Pendiente
    sin_recibo: Pendiente
    salidas?: Pendiente
    pagados?: Pendiente
    sin_factura?: PendienteDeOrden
    sin_vigencia?: PendienteDeOrden
    sin_complemento?: PendienteDeOrden
  }
}

/** Lo que se elige al decir de quién es un depósito. */
export interface FichaCorta {
  id: number
  alumno: string
  matricula: string
  concepto: string
  monto: string
  /** El día del pago, si ya se validó. */
  validado: string | null
  clave: string
}

/** Un movimiento de la cuenta, como lo escribió el banco. */
export interface RenglonDelBanco {
  id: number
  fecha: string
  monto: string
  descripcion: string
  /** True si se registró o concilió manualmente sin archivo del banco. */
  manual?: boolean
}

/** Un ingreso del banco que falta conciliar. */
export interface DepositoLibre extends RenglonDelBanco {
  /** La ficha que parece ser la suya. */
  propuesta: number | null
  porque: 'folio' | 'referencia' | 'matricula' | 'nombre' | 'validado' | 'monto' | 'varias' | ''
  /** El de la matrícula que trae el depósito, si no hay ficha que proponer. */
  alumno: { matricula: string; nombre: string } | null
  apartado: Apartado | ''
  nota: string
}

/** Ya se buscó y no se sabe de quién es, o hay que regresarlo. */
export type Apartado = 'sin_identificar' | 'por_devolver'

/** Con qué salidas del banco pudo regresarse. */
export interface DepositoPorDevolver extends DepositoLibre {
  salidas: { id: number; fecha: string; descripcion: string }[]
}

/** Un ingreso ya conciliado: de qué ficha es o, si no tiene, qué fue. */
export interface DepositoConciliado extends RenglonDelBanco {
  ficha: number | null
  alumno: string
  concepto: string
  /** Si se devolvió, a quién y por qué. */
  apartado: Apartado | ''
  nota: string
  conciliado_por: string | null
}

/** Los ingresos de la cuenta en un periodo y los pagos que faltan en ella. */
export interface Conciliacion {
  /** El día del depósito más nuevo que se ha subido. */
  ultimo: string | null
  banco: Cobrado
  conciliado: Cobrado
  falta: Cobrado
  /** Lo apartado de esas fechas. */
  apartado: Cobrado
  /** Lo que solo se validó: su depósito no está en el banco. */
  validado: Cobrado
  por_conciliar: DepositoLibre[]
  /** Los apartados, de cualquier fecha. */
  sin_identificar: DepositoLibre[]
  por_devolver: DepositoPorDevolver[]
  /** De dónde se elige: lo que falta validar y lo validado que falta conciliar. */
  fichas: FichaCorta[]
  sin_conciliar: FichaCorta[]
}

/** Un pago a un proveedor como lo ve el banco: con uno se pueden pagar varias facturas. */
export interface PagoEnBanco {
  id: number
  orden: number
  proveedor: string
  facturas: string
  fecha: string
  monto: string
  clave: string
}

/** Lo que salió de la cuenta y falta conciliar. */
export interface SalidaLibre extends RenglonDelBanco {
  /** El pago que parece ser. */
  propuesta: number | null
  porque: 'clave' | 'proveedor' | 'monto' | 'varias' | ''
  /** Hay un depósito por devolver de ese monto. */
  es_devolucion: boolean
}

export interface SalidaConciliada extends RenglonDelBanco {
  /** Vacío si con ella se devolvió un depósito o pagó un gasto directo. */
  pago: PagoEnBanco | null
  /** A quién y por qué se le devolvió. */
  devuelve: string
  /** Gasto directo ligado a la salida, si aplica. */
  gasto?: string
  conciliado_por: string | null
}

/** Lo que salió de la cuenta en un periodo y los pagos que no han salido. */
export interface SalidasDelBanco {
  ultimo: string | null
  banco: Cobrado
  conciliado: Cobrado
  falta: Cobrado
  por_conciliar: SalidaLibre[]
  /** De dónde se elige: lo registrado que falta conciliar. */
  pagos: PagoEnBanco[]
  sin_banco: PagoEnBanco[]
}

/** Qué pasó al subir los movimientos del banco. */
export interface CargaDelBanco {
  /** Depósitos. */
  nuevos: number
  salidas: number
  repetidos: number
  desde: string
  hasta: string
  /** Renglones con monto cuya fecha no se entendió. */
  sin_fecha: number[]
}

/** Lo que ve el alumno de su ficha, sin cuenta. */
export interface AvisoDePago extends Pick<
  FichaDePago,
  | 'referencia'
  | 'concepto'
  | 'monto'
  | 'vence'
  | 'avisada'
  | 'situacion'
  | 'rechazo'
  | 'revisada'
  | 'objecion'
  | 'por_entregar'
> {
  documento: { nombre: string; listo: boolean } | null
  /** Si ya puede descargar su recibo oficial. */
  recibo: boolean
  /** Datos bancarios para transferir mientras la ficha siga por pagar. */
  cuenta?: { beneficiario: string; numero: string; clabe: string } | null
}

/** En qué va lo que pidió un alumno en su página. */
export type SituacionSolicitud = 'pedida' | 'por_pagar' | 'lista' | 'rechazada'

/** Lo que ve quien atiende. */
export interface SolicitudEnLinea {
  id: number
  alumno: { matricula: string; nombre: string }
  tipo: string
  creada: string
  situacion: SituacionSolicitud
  detalles: { etiqueta: string; valor: string }[]
  /** El folio o el código del que se le hizo. */
  documento: string | null
  rechazo: string
  atendida: string | null
  atendida_por: string | null
}

export type FichaDeAlumno = AvisoDePago & { codigo: string }

/** Lo que ve el alumno en su página. */
export interface SolicitudDeAlumno {
  id: number
  tipo: string
  lleva_pago: boolean
  creada: string
  situacion: SituacionSolicitud
  rechazo: string
  /** Su código, solo si ya lo puede descargar. */
  documento: string | null
  ficha: FichaDeAlumno | null
}

/** Una versión del aviso de privacidad. */
export interface AvisoDePrivacidad {
  texto: string
  /** El integral, el de la Universidad. */
  enlace: string
  publicado: string
}

export type Derecho = 'acceso' | 'rectificacion' | 'cancelacion' | 'oposicion'

/** Lo que pidió el alumno sobre sus datos. */
export interface MiPeticion {
  id: number
  folio: string
  derecho: string
  detalle: string
  creada: string
  /** Hasta cuándo hay para contestarla. */
  limite: string
  /** Vacío: falta contestarla. */
  resultado: string
  respuesta: string
}

/** Lo mismo, para quien la atiende. */
export interface PeticionDeDatos extends MiPeticion {
  /** Vacía: no es alumno. */
  matricula: string
  nombre: string
  contacto: string
  /** Vacío: la pidió en su página. */
  registrada_por: string
  atendida: string | null
  atendida_por: string
}

export interface PaginaDeAlumno {
  alumno: { matricula: string; nombre: string; estado: EstadoAlumno }
  /** Sin él, el módulo está apagado. */
  privacidad: {
    /** El que le falta leer. */
    aviso: AvisoDePrivacidad | null
    correo: string
    carrera: string
    peticiones: MiPeticion[]
  } | null
  /** Semestres de su plan; 0 si no se sabe. */
  duracion: number
  /** Lo que puede pedir, solo con los campos que el sistema no sabe. */
  tipos: Pick<TipoDocumento, 'id' | 'nombre' | 'lleva_pago' | 'campos'>[]
  solicitudes: SolicitudDeAlumno[]
  /** Lo que debe y todavía no tiene ficha. */
  debe: (PorPagar & { concepto: string; limite: string | null })[]
  /** Ya se revisó y no debe nada. */
  al_corriente: boolean
  /** Puede descargarlo: Pagos está encendido. */
  estado_de_cuenta: boolean
  /** Cuotas internas que no pagó a tiempo: mientras, no puede pedir nada. */
  cuotas: string[]
  /** Lo que le cargó la Facultad sin que lo pidiera aquí. */
  fichas: FichaDeAlumno[]
  /** Lo demás que se le ofrece, según sea alumno o exalumno. */
  servicios: Servicio[]
  /** Préstamos de laboratorios cuando el módulo está encendido. */
  prestamos?: {
    id: number
    material: string
    taller: string
    cantidad: number
    fecha_limite: string
    estado: string
  }[]
  /** Avisos vigentes segmentados cuando Calendario y avisos está encendido. */
  avisos?: {
    id: number
    titulo: string
    cuerpo: string
    prioridad: 'normal' | 'importante'
    hasta: string
  }[]
  /** Próximas fechas (30 días) cuando Calendario y avisos está encendido. */
  eventos?: {
    id: number
    titulo: string
    categoria: string
    inicio: string
    fin: string
  }[]
  /** Mantenimiento encendido: permite reportar fallas y ver los propios reportes. */
  mantenimiento_activo?: boolean
  reportes?: {
    id: number
    folio: string
    titulo: string
    lugar: string
    equipo_nombre: string
    estado: EstadoFalla
    fecha: string
    ultimo_avance: string
  }[]
  /** Buzón de dudas, quejas y sugerencias cuando Atención está encendido. */
  atencion?: {
    casos: MiCasoAtencion[]
  } | null
  /** Las intrasemestrales y las intersemestrales, si hay algo que decirle. */
  encuestas?: EncuestaDeAlumno[]
  /** Actividades extracurriculares y progreso AE1-AE6 cuando el módulo está encendido. */
  extracurriculares?: PortalExtracurriculares | null
  /** Insignias digitales Open Badges 3.0 cuando el módulo está encendido. */
  badges?: CredencialPortal[] | null
  /** Cursos y diplomados (LMS) cuando el módulo está encendido. */
  cursos?: PortalCursos | null
  /** Aviso devuelto al inscribirse en un área ya cubierta o por cubrirse. */
  aviso_ae?: string
}

/** Cómo va su lugar en una materia con costo; vacío, no se ha apuntado. */
export type LugarEnMateria = '' | 'por_pagar' | 'en_ficha' | 'en_revision' | 'pagada'

export interface EncuestaDeAlumno {
  id: number
  titulo: string
  /** El último día para contestar. */
  hasta: string
  abierta: boolean
  /** De cada materia; `null`, todavía no se sabe. */
  precio: string | null
  /** Ya hay precio y no se ha pasado el día. */
  puede_apuntarse: boolean
  apuntarse_hasta: string | null
  /** El primer día de clases, si ya se sabe. */
  empiezan: string | null
  /** Las de su plan; ya cerrada, solo las que se abren. */
  materias: {
    id: number
    nombre: string
    semestre: number
    optativa: boolean
    se_abre: boolean
    /** Dijo que la llevaría. */
    marcada: boolean
    situacion: LugarEnMateria
    /** Vacíos, mientras no se ponen. */
    docente: string
    horario: string[]
  }[]
}

/** Lo mismo, visto por quien arma los horarios. */
export interface EncuestaDeMaterias {
  conceptos: { id: number; nombre: string; precio: string }[]
  /** `null`, todavía no se abre. */
  encuesta: {
    nombre: string
    hasta: string
    apuntarse_hasta: string | null
    empiezan: string | null
    concepto: number | null
    contestaron: number
  } | null
  materias: MateriaDeEncuesta[]
}

export interface MateriaDeEncuesta {
  id: number
  nombre: string
  /** En qué planes se da: las equivalentes van juntas. */
  planes: string[]
  alumnos: number
  apuntados: number
  pagados: number
  se_abre: boolean
  /** El suyo, si ya es seguro que se abre: quién la da y cuándo. */
  grupo: { id: number; periodo: string; docente: string; horario: string[] } | null
}

export interface Interesado {
  matricula: string
  nombre: string
  carrera: string
  semestre: number | null
  situacion: LugarEnMateria
}

/** Su página antes de entrar. */
export interface SinEntrar {
  alumno: null
  /** El sistema puede mandarle su código por correo. */
  correo: boolean
}

export interface Materia {
  id: number
  plan: number
  clave: string
  nombre: string
  semestre: number
  horas_teoria: number
  horas_practica: number
  /** A la semana, de teoría y de práctica. */
  horas: number
  optativa: boolean
  /** Lo más que puede ir de corrido un día; vacío, lo decide el sistema por sus horas. */
  seguidas: number | null
  /** Los salones donde se da su práctica. */
  laboratorios: number[]
}

/** Una materia junto a las de otros planes. */
export interface Equivalente extends Omit<Materia, 'seguidas' | 'laboratorios'> {
  plan_texto: string
}

export interface Equivalentes {
  /** Las que se llaman igual en otro plan. */
  por_revisar: {
    nombre: string
    materias: Equivalente[]
    /** Las que salen marcadas. */
    propuestas: number[]
    /** Las que ya se había dicho que son la misma que otra. */
    confirmadas: number[]
  }[]
  /** Las que ya se dijo que son la misma, por conjunto. */
  juntas: Equivalente[][]
}

/** Cómo va la carta descriptiva y la planeación de una materia que da un docente. */
export interface AvanceDePlaneacion {
  materia: number
  nombre: string
  /** Vacío: ya no la da, pero ahí queda lo que planeó. */
  grupos: string[]
  /** Nulo si todavía no la empieza. */
  planeacion: number | null
  carta: boolean
  hechas: number
  total: number
  completa: boolean
}

export interface PlaneacionesDeDocente {
  id: number
  nombre: string
  /** Cero también si ese semestre no se piden. */
  faltan: number
  atrasada: boolean
  materias: AvanceDePlaneacion[]
}

export type MisPlaneaciones =
  | { id: null }
  | (PlaneacionesDeDocente & {
      periodo: string
      periodos: { clave: string; texto: string }[]
      hasta: string | null
    })

/** Una hora de clase del semestre, contadas desde la primera. */
export interface HoraPlaneada {
  numero: number
  tema: string
  objetivo: string
  metodologia: string
  evaluacion: string
  recursos: string
}

export interface Planeacion {
  id: number
  nombre: string
  docente: string
  periodo: string
  periodo_texto: string
  programas: string[]
  a_la_semana: number
  objetivo: string
  metodologia: string
  evaluacion: { que: string; porciento: number }[]
  recursos: string
  horas: HoraPlaneada[]
  carta: boolean
  hechas: number
  total: number
  completa: boolean
}

/** Una reunión de academia o una junta que viene, para decir si va. */
export interface JuntaPorVenir {
  id: number
  /** El nombre de la academia o el título de la junta. */
  academia: string
  fecha: string
  desde: string
  hasta: string
  lugar: string
  asunto: string
  cancelada: boolean
  /** El de su minuta; vacío, todavía no se pasa lista. */
  folio: string
  /** Nulo: no ha contestado. */
  voy: boolean | null
}

/** Una reunión de academia, como la ve quien pregunta. */
export interface ReunionDeAcademia extends JuntaPorVenir {
  acuerdos: string
  personas: { id: number; nombre: string; va: boolean | null; fue: boolean }[]
  /** Quién da clase a esa hora o si es inhábil; solo para quien convoca. */
  avisos: string[]
}

/** Las academias de un semestre: cada uno tiene sus miembros. */
export interface AcademiasDeSemestre {
  /** Vacío: quien pregunta no está en ninguna. */
  periodo: string
  periodos: { clave: string; texto: string }[]
  /** Ese semestre ya terminó: no se convoca. */
  termino: boolean
  /** Las del semestre anterior que aquí todavía no están. */
  por_traer: { de: string; nombres: string[] }
  academias: Academia[]
}

export interface Academia {
  id: number
  nombre: string
  coordina: number | null
  coordina_nombre: string
  miembros: { id: number; nombre: string }[]
  /** Quien pregunta puede convocar. */
  convoca: boolean
  reuniones: ReunionDeAcademia[]
}

/** Algo que guarda un PTC. */
export interface EvidenciaDePtc {
  /** Nulo: no la subió, salió de otra parte del sistema (`de`). */
  id: number | null
  tipo: string
  nombre: string
  fecha: string
  /** De lo que dura: nulo, sigue. */
  termino: string | null
  de: string
}

export interface RequisitoDePtc {
  que: string
  nota: string
  /** Lo que sirve para juntarlo. */
  tipos: string[]
  cuantas: number
  lleva: number
  /** «suma»: no es indispensable. «espera»: es de un año que no ha empezado. */
  estado: 'listo' | 'falta' | 'suma' | 'espera'
}

export interface ConvocatoriaDePtc {
  clave: string
  nombre: string
  anio: number
  cuando: string
  pagina: string
  ademas: string
  requisitos: RequisitoDePtc[]
  faltan: number
}

export interface ExpedienteDePtc {
  id: number
  nombre: string
  evidencias: EvidenciaDePtc[]
  convocatorias: ConvocatoriaDePtc[]
  areas: { nombre: string; tipos: { clave: string; texto: string; dura: boolean }[] }[]
}

/** Para Vinculación: de cada requisito, a quiénes les falta. */
export interface EvidenciasDeTodos {
  convocatorias: {
    clave: string
    nombre: string
    anio: number
    cuando: string
    requisitos: {
      que: string
      nota: string
      suma: boolean
      sin_el: { id: number; nombre: string; lleva: number; cuantas: number }[]
    }[]
  }[]
  ptc: { id: number; nombre: string; evidencias: number; faltan: Record<string, number> }[]
}

export interface EmpleadoPtc {
  id: number
  nombre: string
  puesto: string
  ptc: boolean
}

/** Un semestre escolar: «2027-1» es «Enero – junio 2027» y «2027-1V», «Verano 2027». */
export interface Semestre {
  clave: string
  texto: string
  grupos: number
}

export interface GrupoEscolar {
  id: number
  periodo: string
  plan: number
  semestre: number
  nombre: string
  texto: string
  materias: number
  con_docente: number
  /** Las que lleva a la semana y las que ya tienen día y hora. */
  horas: number
  puestas: number
  /** Los que se esperan. */
  alumnos: number | null
  /** Vacío: lo decide el sistema al armar el horario. */
  turno: number | null
  /** El de una sola materia con costo; vacío, uno del semestre. */
  tipo: '' | 'intrasemestral' | 'intersemestral'
}

export interface GrupoDetalle extends GrupoEscolar {
  clases: {
    materia: Materia
    docente: number | null
    docente_nombre: string
    /** Los grupos de otra carrera que llevan la misma ese semestre. */
    /** Otros grupos que la llevan; `se_empalma` es nulo si aún no hay horario. */
    tambien: { grupo: number; texto: string; docente: string; se_empalma: boolean | null }[]
  }[]
}

export interface Salon {
  id: number
  nombre: string
  tipo: 'aula' | 'laboratorio' | 'computo'
  lugares: number | null
  activo: boolean
}

/** Una hora de clase (50 minutos) en la semana. */
export interface HoraDeClase {
  /** 1 es lunes. */
  dia: number
  /** Qué clase del día es: la 1 es la primera. */
  numero: number
  grupo: number
  grupo_texto: string
  materia: number
  materia_nombre: string
  docente: number | null
  docente_nombre: string
  salon: number | null
  salon_nombre: string
  /** Los otros grupos que toman ahí la misma clase. */
  junto: string[]
}

export interface Horario {
  /** De qué hora a qué hora es cada clase del día. */
  tramos: string[]
  horas: HoraDeClase[]
}

/** Lo que ya hay a esa hora; `cabe` si aun así se puede poner ahí la materia. */
export interface HoraOcupada {
  dia: number
  numero: number
  cabe: boolean
  que: string
}

export interface Docente {
  id: number
  nombre: string
  /** A la semana, en el semestre que se pide. */
  horas: number
  clases: { grupo: number; grupo_texto: string; materia: string; horas: number }[]
  /** Cuántas materias se le anotaron de las que da. */
  anotadas: number
}

export interface Turno {
  id: number
  nombre: string
  /** De qué clase del día a cuál. */
  desde: number
  hasta: number
  /** «7:00 a 12:50». */
  horas: string
}

/** Una de las que da un docente y cómo la quiere. */
export interface MateriaQueDa {
  materia: number
  nombre: string
  de: string
  /** De cuántas horas seguidas; vacío, como mejor acomode. */
  de_a: number | null
  /** En qué grupos la da. */
  grupos: string[]
}

/** Lo que hace falta de un docente; cada hora de la semana es `dia * 100 + numero`. */
export interface Docencia {
  id: number
  nombre: string
  horas_maximas: number | null
  no_puede: number[]
  prefiere: number[]
  materias: MateriaQueDa[]
  tramos: string[]
}

export interface DocenciaConOpciones extends Docencia {
  opciones: { materia: number; nombre: string; de: string; ids: number[] }[]
}

/** Sin `id`, la cuenta no es de un empleado. */
export interface MiHorario extends Omit<Docencia, 'id'> {
  id: number | null
  periodos: { clave: string; texto: string }[]
  periodo: string
  horas: HoraDeClase[]
}

interface DeUnaMateria {
  grupo: number
  grupo_texto: string
  materia: string
  por: string
}

/** Cómo quedó el horario que armó el sistema. */
export interface ResultadoArmado {
  error?: string
  horas: number
  puestas: number
  faltan: (DeUnaMateria & { horas: number })[]
  sin_docente: DeUnaMateria[]
  /** Equivalentes que toman juntos grupos de varias carreras. */
  juntas: { materia: string; grupos: string[]; practica_aparte: boolean }[]
  fuera_de_turno: { grupo: number; grupo_texto: string; turno: string; horas: string }[]
  /** Cuántas materias se pueden llevar con otro docente sin que se empalmen. */
  opciones: { con: number; de: number }
  preferidas: number
  no_preferidas: { docente: string; horas: number }[]
  /** Por turno, cuántos grupos y qué porcentaje de las horas de aula se usa. */
  uso: { turno: string; grupos: number; aulas: number }[]
  no_caben: {
    grupo: number
    grupo_texto: string
    salon: string
    alumnos: number
    lugares: number
  }[]
}

export interface Armado {
  sabado: boolean
  armandose: boolean
  termino: string | null
  publicado: string | null
  /** Las horas de clase del día: «7:00 a 7:50». */
  tramos: string[]
  resultado: ResultadoArmado | null
  por_revisar: { que: string; texto: string; quienes: string[] }[]
  /** Las materias a las que les falta docente u horas. */
  sin_completar: string[]
}

/** Cuántos alumnos se esperan en cada semestre de un plan. */
export interface Proyeccion {
  semestres: Partial<Record<string, number>>
  sin_carrera: number
}

export interface MaterialLab {
  id: number
  nombre: string
  taller: string
  codigo: string
  equipo: number | null
  equipo_nombre: string
  total: number
  prestados: number
  disponibles: number
  notas: string
  activo: boolean
}

export interface PrestamoLab {
  id: number
  material: number
  material_nombre: string
  taller: string
  cantidad: number
  persona_tipo: 'alumno' | 'empleado'
  persona_clave: string
  persona_nombre: string
  fecha_prestamo: string
  fecha_limite: string
  estado: 'prestado' | 'devuelto' | 'danado' | 'extraviado' | 'resuelto'
  vencido: boolean
  prestado_por: string
  recibido_por: string | null
  fecha_devolucion: string | null
  notas: string
  nota_devolucion: string
}

export interface ResumenLaboratorios {
  talleres: string[]
  en_prestamo: number
  vencidos: number
  incidencias: number
}

export type CategoriaEvento =
  'inhabil' | 'vacaciones' | 'cuota' | 'examen' | 'academia' | 'acreditacion' | 'evento'

export const ETIQUETA_EVENTO: Record<CategoriaEvento, string> = {
  inhabil: 'Día inhábil',
  vacaciones: 'Vacaciones',
  cuota: 'Plazo de cuota',
  examen: 'Exámenes',
  academia: 'Academia',
  acreditacion: 'Acreditación',
  evento: 'Evento',
}

export type PublicoComunicacion = 'todos' | 'alumnos' | 'personal' | 'docentes'

export const ETIQUETA_PUBLICO: Record<PublicoComunicacion, string> = {
  todos: 'Todos',
  alumnos: 'Alumnos',
  personal: 'Personal',
  docentes: 'Docentes',
}

export interface EventoCalendario {
  id: number
  titulo: string
  categoria: CategoriaEvento
  inicio: string
  fin: string
  descripcion: string
  publico: PublicoComunicacion
  creado_por: string
  creado: string
}

export interface AvisoOficial {
  id: number
  titulo: string
  cuerpo: string
  prioridad: 'normal' | 'importante'
  desde: string
  hasta: string
  publico: PublicoComunicacion
  carrera: number | null
  carrera_nombre: string
  semestre: number | null
  activo: boolean
  creado_por: string
  creado: string
}

export interface PortadaComunicacion {
  avisos: AvisoOficial[]
  eventos: EventoCalendario[]
}

export type TipoCapacitacion =
  'curso' | 'certificacion' | 'prodep' | 'sni' | 'diplomado' | 'seguridad' | 'otro'

export const ETIQUETA_CAPACITACION: Record<TipoCapacitacion, string> = {
  curso: 'Curso',
  certificacion: 'Certificación',
  prodep: 'Perfil PRODEP',
  sni: 'SNI',
  diplomado: 'Diplomado',
  seguridad: 'Seguridad en talleres',
  otro: 'Otro',
}

export interface RegistroCapacitacion {
  id: number
  empleado: number
  empleado_nombre: string
  empleado_expediente: string
  tipo: TipoCapacitacion
  nombre: string
  institucion: string
  horas: number
  fecha: string
  vence: string | null
  vigencia: 'sin_vencer' | 'vigente' | 'por_vencer' | 'vencida'
  notas: string
  con_constancia: boolean
  constancia_nombre: string
  registrado_por: string
  creado: string
}

export interface ResumenCapacitacion {
  total: number
  vencidas: number
  por_vencer: number
  horas_anio: number
  empleados_anio: number
  por_tipo: Record<string, number>
}

export type TipoAtencion = 'duda' | 'queja' | 'sugerencia'

export const ETIQUETA_TIPO_ATENCION: Record<TipoAtencion, string> = {
  duda: 'Duda',
  queja: 'Queja',
  sugerencia: 'Sugerencia',
}

export type CategoriaAtencion =
  'tramites' | 'pagos' | 'horarios' | 'infraestructura' | 'becas' | 'otro'

export const ETIQUETA_CATEGORIA_ATENCION: Record<CategoriaAtencion, string> = {
  tramites: 'Trámites y constancias',
  pagos: 'Pagos y adeudos',
  horarios: 'Materias y horarios',
  infraestructura: 'Salones y talleres',
  becas: 'Becas',
  otro: 'Otro',
}

export type EstadoAtencion = 'abierta' | 'en_atencion' | 'respondida' | 'cerrada'

export const ETIQUETA_ESTADO_ATENCION: Record<EstadoAtencion, string> = {
  abierta: 'Abierta',
  en_atencion: 'En atención',
  respondida: 'Respondida',
  cerrada: 'Cerrada',
}

export interface RespuestaAtencion {
  id: number
  de_alumno: boolean
  autor: string
  mensaje: string
  creado: string
}

export interface MiCasoAtencion {
  id: number
  folio: string
  tipo: TipoAtencion
  categoria: CategoriaAtencion
  asunto: string
  mensaje: string
  estado: EstadoAtencion
  limite: string
  creado: string
  respuestas: RespuestaAtencion[]
}

export interface CasoAtencion {
  id: number
  folio: string
  alumno_matricula: string
  alumno_nombre: string
  tipo: TipoAtencion
  categoria: CategoriaAtencion
  asunto: string
  mensaje: string
  estado: EstadoAtencion
  asignado_a: number | null
  asignado_nombre: string
  limite: string
  vencido: boolean
  creado: string
  respondido: string | null
  cerrado: string | null
}

export interface CasoAtencionDetalle extends CasoAtencion {
  respuestas: RespuestaAtencion[]
}

export interface ResumenAtencion {
  abiertos: number
  vencidos: number
  respondidos: number
  dias_promedio: number | null
  por_categoria: Record<string, number>
}

export interface TableroResumen {
  desde: string
  hasta: string
  anterior_desde: string
  anterior_hasta: string
  secciones: {
    tramites?: {
      emitidos: number
      emitidos_anterior: number
      pendientes_pago: number
      solicitudes_atendidas: number
      dias_promedio_solicitud: number | null
    }
    pagos?: {
      cobrado_validado: string
      cobrado_anterior: string
      conciliado: string
      adeudos_pendientes_monto: string
      alumnos_con_adeudo: number
    }
    mantenimiento?: {
      reportadas: number
      reportadas_anterior: number
      terminadas: number
      dias_promedio_resolucion: number | null
      gastado_periodo: string
      por_taller: { lugar: string; fallas: number; gastado: string }[]
      cumplimiento_tpm_pct: number | null
    }
    compras?: {
      ordenes_autorizadas: number
      ejercido: string
      ejercido_anterior: string
    }
    laboratorios?: {
      prestamos_periodo: number
      en_prestamo: number
      vencidos: number
      incidencias: number
    }
    atencion?: {
      recibidos: number
      atendidos: number
      abiertos: number
      dias_promedio_respuesta: number | null
    }
    capacitacion?: {
      registros_periodo: number
      horas_periodo: number
      vencidas: number
      por_vencer: number
    }
    extracurriculares?: {
      actividades_aprobadas: number
      actividades_pendientes: number
      inscripciones_periodo: number
      horas_periodo: number
      liberaciones_periodo: number
      liberaciones_anterior: number
    }
    oficios?: {
      oficios_periodo: number
      minutas_periodo: number
      acuerdos_abiertos: number
      acuerdos_vencidos: number
    }
    reservas?: {
      reservas_periodo: number
      pendientes: number
      en_uso: number
      retrasadas: number
    }
    contabilidad?: {
      ingresos_periodo: string
      egresos_periodo: string
      resultado_neto: string
      gastos_por_autorizar: number
      sin_clasificar: number
    }
    badges?: {
      insignias_activas: number
      emitidas_periodo: number
      emitidas_anterior: number
      vigentes_total: number
      revocadas_periodo: number
    }
    cursos?: {
      cursos_publicados: number
      inscripciones_periodo: number
      inscripciones_anterior: number
      completadas_periodo: number
      entregas_por_revisar: number
    }
  }
}

export type ModalidadAE = 'presencial' | 'virtual' | 'hibrida'
export type EstadoActividadAE = 'pendiente' | 'aprobada' | 'rechazada' | 'cancelada'

export interface AreaAE {
  id: number
  clave: string
  nombre: string
  descripcion: string
  tope_horas: number
  orden: number
  activa: boolean
}

export interface SesionAE {
  id: number
  actividad: number
  titulo: string
  fecha: string
  hora_inicio: string | null
  hora_fin: string | null
  horas_valor: string
  ubicacion: string
  orden: number
}

export interface InscripcionAE {
  id: number
  alumno_id: number
  matricula: string
  alumno_nombre: string
  carrera: string
  estado: 'activa' | 'cancelada'
  aviso_emitido: string
  horas_acreditadas: number
  sesiones_asistidas: number
  inscrita_en: string
  cancelada_en: string | null
}

export interface ActividadAE {
  id: number
  area: number
  area_clave: string
  area_nombre: string
  nombre: string
  descripcion: string
  periodo: string
  horas_valor: string
  modalidad: ModalidadAE
  ubicacion: string
  link_virtual: string
  fecha_inicio: string
  fecha_fin: string
  fecha_limite_inscripcion: string | null
  cupo_maximo: number | null
  requisitos: string
  costo: string
  carreras: number[]
  carreras_info: { id: number; nombre: string; siglas: string }[]
  encargados: number[]
  encargados_info: { id: number; username: string; nombre: string }[]
  con_programa: boolean
  programa_nombre: string
  estado: EstadoActividadAE
  motivo_rechazo: string
  inscritos_activos: number
  creada_por: number | null
  creada_por_nombre: string
  revisada_por: number | null
  revisada_por_nombre: string
  revisada_en: string | null
  puede_editar: boolean
  puede_operar: boolean
  creada: string
  actualizada: string
}

export interface ActividadAEDetalle extends ActividadAE {
  sesiones: SesionAE[]
  inscripciones: InscripcionAE[]
}

export interface AsistenciaRegistroAE {
  inscripcion: number
  matricula: string
  alumno_nombre: string
  carrera: string
  asistio: boolean
  horas_acreditadas: number
  observacion: string
}

export interface ProgresoAreaAE {
  area_id: number
  clave: string
  nombre: string
  orden: number
  tope_horas: number
  horas_asistidas: number
  horas_validas: number
  horas_perdidas: number
  horas_restantes: number
  cubierta: boolean
}

export interface LiberacionResumenAE {
  id: number
  folio: string
  nivel: number
  clave: string
  periodo: string
  horas_acumuladas: number
  liberada_en: string
}

export interface ProgresoAE {
  periodo: string
  horas_por_ae: number
  total_niveles: number
  max_horas_total: number
  max_liberaciones_por_semestre: number
  horas_asistidas_totales: number
  horas_validas_totales: number
  horas_perdidas_totales: number
  niveles_acreditables: number
  niveles_liberados: number
  liberadas_en_periodo: number
  cupo_semestre_restante: number
  pendientes_por_liberar: number
  liberables_ahora: number
  siguiente_nivel: number | null
  siguiente_clave: string
  horas_para_siguiente: number
  areas: ProgresoAreaAE[]
  liberadas: LiberacionResumenAE[]
}

export interface CandidatoLiberacionAE {
  alumno_id: number
  matricula: string
  nombre: string
  carrera: string
  semestre: number | null
  horas_validas_totales: number
  horas_perdidas_totales: number
  niveles_liberados: number
  liberadas_en_periodo: number
  cupo_semestre_restante: number
  liberables_ahora: number
  siguiente_clave: string
  siguientes_claves: string[]
  areas: ProgresoAreaAE[]
}

export interface CandidatosRespuestaAE {
  periodo: string
  max_por_semestre: number
  total: number
  candidatos: CandidatoLiberacionAE[]
}

export interface LiberacionAE {
  id: number
  folio: string
  clave: string
  nivel: number
  periodo: string
  alumno: number
  matricula: string
  alumno_nombre: string
  carrera: string
  horas_acumuladas: number
  desglose_areas: ProgresoAreaAE[]
  liberada_por_nombre: string
  liberada_en: string
  observaciones: string
}

export interface AvanceAE {
  periodo: string
  total_alumnos: number
  resumen_por_carrera: {
    carrera: string
    alumnos: number
    con_horas: number
    horas_validas: number
    horas_perdidas: number
    promedio_horas: number
    liberaciones: number
    completos: number
    listos_liberar: number
  }[]
  resumen_por_area: {
    area_id: number
    clave: string
    nombre: string
    tope_horas: number
    horas_validas: number
    horas_perdidas: number
    alumnos_cubiertos: number
  }[]
  alumnos: {
    alumno_id: number
    matricula: string
    nombre: string
    carrera: string
    semestre: number | null
    estado: EstadoAlumno
    horas_validas_totales: number
    horas_perdidas_totales: number
    niveles_liberados: number
    liberables_ahora: number
    areas: ProgresoAreaAE[]
  }[]
}

export interface RezagoAE {
  periodo: string
  dias_umbral: number
  total: number
  por_carrera: { carrera: string; total: number }[]
  alumnos: {
    alumno_id: number
    matricula: string
    nombre: string
    carrera: string
    semestre: number | null
    horas_validas_totales: number
    niveles_liberados: number
    ultima_actividad: string | null
    dias_inactivo: number | null
    motivo: string
  }[]
}

export interface ResumenAE {
  periodo: string
  actividades_pendientes: number
  actividades_aprobadas: number
  inscripciones_activas: number
  liberaciones_periodo: number
  candidatos_liberacion: number
  en_rezago: number
  areas: {
    id: number
    clave: string
    nombre: string
    tope_horas: number
    activa: boolean
    actividades_aprobadas: number
  }[]
}

export interface PortalExtracurriculares {
  progreso: ProgresoAE
  inscripciones: {
    id: number
    actividad_id: number
    actividad_nombre: string
    area_nombre: string
    periodo: string
    modalidad: ModalidadAE
    fecha_inicio: string
    fecha_fin: string
    horas_valor: number
    horas_acreditadas: number
    sesiones_asistidas: number
    sesiones_totales: number
    puede_cancelar: boolean
    aviso_emitido: string
  }[]
  disponibles: {
    id: number
    area_id: number
    area_nombre: string
    nombre: string
    descripcion: string
    periodo: string
    horas_valor: number
    modalidad: ModalidadAE
    ubicacion: string
    link_virtual: string
    fecha_inicio: string
    fecha_fin: string
    fecha_limite_inscripcion: string | null
    cupo_maximo: number | null
    cupo_disponible: number | null
    requisitos: string
    costo: string
    con_programa: boolean
    inscrito: boolean
    inscripcion_abierta: boolean
    aviso_tope: string
  }[]
}

export type TipoOficio = 'emitido' | 'recibido'
export type EstadoOficio = 'borrador' | 'emitido' | 'enviado' | 'respondido' | 'cancelado'
export type TipoMinuta = 'direccion' | 'academia' | 'consejo' | 'administrativa' | 'otra'
export type EstadoMinuta = 'convocada' | 'borrador' | 'aprobada' | 'cancelada'
export type EstadoAcuerdo = 'pendiente' | 'en_proceso' | 'cumplido' | 'cancelado'

export interface SerieOficio {
  id: number
  prefijo: string
  nombre: string
  orden: number
  activa: boolean
}

export interface OficioFirmante {
  id?: number
  orden?: number
  encabezado: string
  puesto: number | null
  puesto_cargo?: string
  nombre: string
  cargo: string
  usar_firma_digital: boolean
  con_firma_imagen?: boolean
}

export interface PlantillaOficio {
  id: number
  nombre: string
  descripcion: string
  serie: number | null
  serie_prefijo?: string | null
  asunto: string
  destinatario: string
  cargo_destinatario: string
  dependencia: string
  cuerpo: string
  con_copia: string
  incluir_lema: boolean
  con_validacion: boolean
  firmantes_base: OficioFirmante[]
  activa: boolean
  orden: number
  creado: string
  actualizado: string
}

export interface DestinatarioSugerido {
  destinatario: string
  cargo_destinatario: string
  dependencia: string
}

export interface ConfigHojaOficio {
  institucion: string
  dependencia: string
  unidad: string
  ciudad: string
  lema: string
  pie_direccion: string
}

export interface Oficio {
  id: number
  serie: number
  serie_prefijo: string
  serie_nombre: string
  tipo: TipoOficio
  anio: number
  consecutivo: number | null
  folio: string | null
  folio_externo: string
  fecha: string
  lugar: string
  destinatario: string
  cargo_destinatario: string
  dependencia: string
  asunto: string
  cuerpo: string
  con_copia: string
  incluir_lema: boolean
  con_validacion: boolean
  codigo_visible: string
  emitido_en: string | null
  firmante: number | null
  firmante_cargo: string
  firmante_nombre: string
  firmantes: OficioFirmante[]
  turnado_a: number | null
  turnado_a_nombre: string
  fecha_limite: string | null
  estado: EstadoOficio
  motivo_cancelacion: string
  fecha_envio: string | null
  con_acuse: boolean
  acuse_nombre: string
  editable: boolean
  creado_por_nombre: string
  creado: string
  actualizado: string
}

export interface Acuerdo {
  id: number
  minuta: number
  punto: number | null
  minuta_folio: string
  minuta_titulo: string
  descripcion: string
  responsable: number | null
  responsable_nombre: string
  responsable_etiqueta: string
  fecha_limite: string | null
  estado: EstadoAcuerdo
  vencido: boolean
  nota_avance: string
  cumplido_en: string | null
  creado: string
  actualizado: string
}

export interface Minuta {
  id: number
  anio: number
  consecutivo: number
  folio: string
  titulo: string
  tipo: TipoMinuta
  fecha: string
  hora_inicio: string | null
  hora_fin: string | null
  lugar: string
  convoco: string
  estado: EstadoMinuta
  acuerdos_total: number
  acuerdos_pendientes: number
  creada_por_nombre: string
  aprobada_por_nombre: string
  aprobada_en: string | null
  creada: string
  actualizada: string
}

export interface AsistenteMinuta {
  /** Nulo: es un invitado. */
  empleado: number | null
  nombre: string
  va: boolean | null
  fue: boolean
}

export interface PuntoMinuta {
  id: number
  titulo: string
  desarrollo: string
}

export interface MinutaDetalle extends Minuta {
  asunto: string
  /** Qué llevar o preparar. */
  comentarios: string
  continua_de: number | null
  continua_de_texto: string
  resumen: string
  asistentes: AsistenteMinuta[]
  puntos: PuntoMinuta[]
  /** Lo abierto de juntas anteriores, mientras no se aprueba. */
  pendientes: Acuerdo[]
  /** Su lista y su hora se cambian en Academias. */
  de_academia: boolean
  acuerdos: Acuerdo[]
}

export interface ResumenOficios {
  anio: number
  borradores: number
  oficios_anio: number
  oficios_pendientes_respuesta: number
  minutas_anio: number
  acuerdos_pendientes: number
  acuerdos_vencidos: number
  mis_acuerdos_pendientes: number
  mis_acuerdos_vencidos: number
}

export interface OpcionesOficios {
  series: SerieOficio[]
  puestos: { id: number; cargo: string; nombre: string; con_firma: boolean }[]
  personas: { id: number; username: string; nombre: string }[]
  /** Para la lista de asistentes; vacío a quien no gestiona. */
  empleados: { id: number; nombre: string }[]
  /** Las últimas que ya se hicieron, para decir de cuál es continuación. */
  juntas: { id: number; nombre: string }[]
  destinatarios_recientes: DestinatarioSugerido[]
  config_hoja: ConfigHojaOficio
}

export type TipoRecurso = 'espacio' | 'equipo'
export type EstadoReserva =
  'pendiente' | 'aprobada' | 'en_uso' | 'devuelta' | 'rechazada' | 'cancelada'

export interface RecursoReserva {
  id: number
  nombre: string
  tipo: TipoRecurso
  ubicacion: string
  capacidad: number | null
  salon: number | null
  salon_nombre: string | null
  equipo: number | null
  equipo_nombre: string | null
  requiere_autorizacion: boolean
  responsable: number | null
  responsable_nombre: string
  notas: string
  activo: boolean
  en_uso_ahora: {
    id: number
    folio: string
    quien: string
    fecha: string
    hora_fin: string
    retrasada: boolean
  } | null
}

export interface Reserva {
  id: number
  folio: string
  recurso: number
  recurso_nombre: string
  recurso_tipo: TipoRecurso
  recurso_ubicacion: string
  fecha: string
  hora_inicio: string
  hora_fin: string
  motivo: string
  solicitante: number
  solicitante_username: string
  solicitante_nombre: string
  quien: string
  area: string
  asistentes: number | null
  estado: EstadoReserva
  estado_texto: string
  retrasada: boolean
  notas: string
  autorizada_por: number | null
  autorizada_por_nombre: string
  autorizada_en: string | null
  motivo_rechazo: string
  entregada_por: number | null
  entregada_por_nombre: string
  entregada_en: string | null
  devuelta_a: number | null
  devuelta_a_nombre: string
  devuelta_en: string | null
  nota_devolucion: string
  creada: string
  actualizada: string
}

export interface BloqueOcupado {
  tipo: 'clase' | 'reserva'
  id?: number
  folio?: string
  inicio: string
  fin: string
  estado?: EstadoReserva
  estado_texto?: string
  detalle: string
  docente?: string
  quien?: string
}

export interface DisponibilidadRecurso {
  recurso: number
  recurso_nombre: string
  fecha: string
  es_inhabil: boolean
  ocupados: BloqueOcupado[]
}

export interface ResumenReservas {
  recursos_activos: number
  pendientes: number
  hoy_aprobadas: number
  en_uso: number
  retrasadas: number
  mis_activas: number
}

export interface OpcionesReservas {
  salones: { id: number; nombre: string; tipo: string; lugares: number | null }[]
  equipos: { id: number; nombre: string; lugar: string; numero: string }[]
  usuarios: { id: number; username: string; nombre: string }[]
}

export type TipoRubro = 'ingreso' | 'egreso'
export type TipoGasto = 'comision' | 'servicio' | 'viaticos' | 'otro'
export type MedioGasto = 'transferencia' | 'cargo_banco' | 'cheque' | 'tarjeta'
export type EstadoGasto = 'pendiente' | 'autorizado' | 'anulado'

export interface RubroContable {
  id: number
  codigo: string
  nombre: string
  tipo: TipoRubro
  tipo_texto: string
  descripcion: string
  orden: number
  activo: boolean
}

export interface CentroCosto {
  id: number
  clave: string
  nombre: string
  orden: number
  activo: boolean
}

export interface GastoDirecto {
  id: number
  folio: string
  tipo: TipoGasto
  tipo_texto: string
  rubro: number
  rubro_codigo: string
  rubro_nombre: string
  centro: number | null
  centro_clave: string | null
  centro_nombre: string | null
  fecha: string
  monto: string
  medio: MedioGasto
  medio_texto: string
  descripcion: string
  beneficiario: string
  rfc: string
  folio_fiscal: string
  folio_factura: string
  clave: string
  notas: string
  estado: EstadoGasto
  estado_texto: string
  con_comprobante: boolean
  comprobante_nombre: string
  salida: number | null
  conciliado: boolean
  salida_info: { id: number; fecha: string; monto: string; descripcion: string } | null
  creado_por: number
  creado_por_username: string
  creado_por_nombre: string
  autorizado_por: number | null
  autorizado_por_nombre: string
  autorizado_en: string | null
  motivo_anulacion: string
  anulado_por: number | null
  anulado_por_nombre: string
  anulado_en: string | null
  creado: string
  actualizado: string
}

export interface SalidaLibreContable {
  id: number
  fecha: string
  monto: string
  descripcion: string
}

export interface ClasificacionData {
  conceptos: {
    id: number
    nombre: string
    clave: number | null
    rubro: number | null
    rubro_codigo: string
    rubro_nombre: string
  }[]
  ordenes: {
    id: number
    folio: string
    proveedor: string
    total: string
    creada: string
    rubro: number | null
    rubro_codigo: string
    centro: number | null
    centro_clave: string
  }[]
}

export interface EstadoFinanciero {
  desde: string
  hasta: string
  ingresos_total: string
  egresos_compras: string
  egresos_directos: string
  egresos_total: string
  resultado_neto: string
  ingresos_banco: string
  egresos_banco: string
  depositos_por_conciliar: number
  salidas_por_conciliar: number
  por_rubro_ingreso: { codigo: string; nombre: string; total: string }[]
  por_rubro_egreso: { codigo: string; nombre: string; total: string }[]
  por_centro: { clave: string; nombre: string; total: string }[]
  por_mes: { mes: string; ingresos: string; egresos: string; neto: string }[]
  gastos_por_autorizar: number
  conceptos_sin_rubro: number
  ordenes_sin_rubro: number
}

export interface CierreMensual {
  id: number
  anio: number
  mes: number
  estado: 'cerrado' | 'reabierto'
  estado_texto: string
  ingresos_registrados: string
  egresos_compras: string
  egresos_directos: string
  resultado_neto: string
  ingresos_banco: string
  egresos_banco: string
  pendientes_conciliar: number
  notas: string
  cerrado_por: number
  cerrado_por_nombre: string
  cerrado_en: string
  reabierto_por: number | null
  reabierto_por_nombre: string
  reabierto_en: string | null
  motivo_reapertura: string
}

export interface ResumenContabilidad {
  mes: string
  ingresos_mes: string
  egresos_mes: string
  resultado_mes: string
  gastos_por_autorizar: number
  sin_clasificar: number
  salidas_por_conciliar: number
}

export type EstadoDeAsistencia = 'a_tiempo' | 'tarde' | 'sin_registro' | 'justificada' | 'por_dar'

/** Una clase que tocaba ese día y cómo quedó. */
export interface ClaseConAsistencia {
  docente: number
  docente_nombre: string
  fecha: string
  inicio: string
  fin: string
  materia: string
  grupos: string
  salon: string
  estado: EstadoDeAsistencia
  minutos: number
  registro: { id: number; hora: string; origen: string; origen_texto: string } | null
  justificacion: string
  /** Ya la justificó y falta que la revisen. */
  por_revisar: boolean
}

export interface CuentaDeAsistencia {
  clases: number
  a_tiempo: number
  tarde: number
  sin_registro: number
  justificada: number
}

export interface Justificacion {
  id: number
  docente: number
  docente_nombre: string
  desde: string
  hasta: string
  motivo: string
  motivo_texto: string
  nota: string
  estado: 'pendiente' | 'aceptada' | 'rechazada'
  respuesta: string
}

export interface MiAsistencia {
  /** `null` si la cuenta no es de un docente; entonces no viene lo demás. */
  id: number | null
  /** Si algún checador es una tableta, que se escanea con el celular. */
  con_celular: boolean
  /** Ya tiene un celular enlazado, y si es con el que está viendo esto. */
  celular: boolean
  es_este: boolean
  periodo: string
  periodos: { clave: string; texto: string }[]
  cuenta: CuentaDeAsistencia
  hoy: ClaseConAsistencia[]
  por_justificar: ClaseConAsistencia[]
  justificaciones: Justificacion[]
}

export type TipoInsignia = 'Badge' | 'MicroCredential' | 'Certificate' | 'Competency' | 'License'
export type EstadoCredencial = 'vigente' | 'vencida' | 'revocada'

export interface Insignia {
  id: number
  clave: string
  nombre: string
  tipo: TipoInsignia
  tipo_texto: string
  descripcion: string
  criterios: string
  etiquetas: string
  lista_etiquetas: string[]
  vigencia_dias: number | null
  color_acento: string
  con_imagen: boolean
  imagen_nombre: string
  actividad_ae: number | null
  actividad_ae_nombre: string | null
  activa: boolean
  total_emitidas: number
  vigentes: number
  creada: string
  actualizada: string
}

export interface Credencial {
  id: number
  folio: string
  codigo: string
  codigo_formateado: string
  insignia: number
  insignia_nombre: string
  insignia_clave: string
  insignia_tipo: TipoInsignia
  insignia_tipo_texto: string
  insignia_descripcion: string
  insignia_criterios: string
  etiquetas: string[]
  estado: EstadoCredencial
  tipo_receptor: 'alumno' | 'empleado' | 'externo'
  alumno: number | null
  alumno_matricula: string | null
  empleado: number | null
  empleado_expediente: string | null
  receptor_nombre: string
  receptor_correo: string
  evidencia_url: string
  evidencia_nota: string
  emitida_en: string
  vence_en: string | null
  revocada_en: string | null
  motivo_revocacion: string
  emitida_por_nombre: string
  revocada_por_nombre: string
  url_verificacion: string
  url_linkedin: string
  credencial_json?: Record<string, unknown>
  jwt_firmado?: string
}

export interface CredencialPortal {
  id: number
  folio: string
  codigo: string
  codigo_formateado: string
  insignia_nombre: string
  insignia_clave: string
  insignia_tipo: TipoInsignia
  insignia_tipo_texto: string
  descripcion: string
  criterios: string
  etiquetas: string[]
  estado: EstadoCredencial
  emitida_en: string
  vence_en: string | null
  revocada_en: string | null
  motivo_revocacion: string
  evidencia_url: string
  evidencia_nota: string
  url_linkedin: string
}

export interface ResumenBadges {
  insignias_activas: number
  insignias_totales: number
  emitidas_vigentes: number
  emitidas_mes: number
  vencidas: number
  revocadas: number
  did: string
  url_did: string
  url_emisor: string
  url_revocaciones: string
  llave_propia: boolean
  public_key_jwk: { kty: string; crv: string; x: string }
}

export interface OpcionesBadges {
  tipos: { valor: TipoInsignia; etiqueta: string }[]
  actividades_ae: { id: number; nombre: string; periodo: string }[]
}

export interface ResultadoEmisionMasiva {
  emitidas_count: number
  emitidas: Credencial[]
  omitidas: { referencia: string; nombre: string; motivo: string }[]
  errores: { referencia: string; motivo: string }[]
}

export interface VerificacionInsignia {
  valido: boolean
  estado: 'vigente' | 'vencida' | 'revocada' | 'alterada' | 'no_encontrado'
  verificacion_criptografica: {
    json_ld_valida: boolean
    vc_jwt_valida: boolean
    algoritmo: string
    did: string
  } | null
  credencial: {
    folio: string
    codigo: string
    codigo_formateado: string
    insignia_nombre: string
    insignia_clave: string
    insignia_tipo: TipoInsignia
    insignia_tipo_texto: string
    descripcion: string
    criterios: string
    etiquetas: string[]
    receptor_nombre: string
    emitida_en: string
    vence_en: string | null
    revocada_en: string | null
    motivo_revocacion: string
    evidencia_url: string
    evidencia_nota: string
    emisor: string
    url_verificacion: string
    url_linkedin: string
    url_imagen: string
    url_pdf: string
    url_json: string
    url_jwt: string
  } | null
}

export interface VerificacionArchivoInsignia {
  valido: boolean
  estado: 'vigente' | 'vencida' | 'revocada' | 'alterada' | 'sin_credencial'
  origen: 'png' | 'jwt' | 'json'
  detalle: string
  motivo_revocacion?: string
  codigo?: string
  insignia_nombre?: string
  receptor_nombre?: string
  emitida_en?: string
  vence_en?: string | null
}

// --- Cursos y diplomados (LMS ligero) ---------------------------------------

export type TipoCurso = 'curso' | 'taller' | 'diplomado'
export type ModalidadCurso = 'en_linea' | 'presencial' | 'hibrido'
export type EstadoInscripcionCurso = 'pendiente_pago' | 'activa' | 'completada' | 'cancelada'
export type EstadoEntregaCurso = 'enviada' | 'aprobada' | 'observaciones'

export interface ResumenCursos {
  cursos_total: number
  cursos_publicados: number
  inscripciones_activas: number
  pendientes_pago: number
  completadas: number
  entregas_por_revisar: number
}

export interface OpcionesCursos {
  conceptos: { id: number; clave: number; nombre: string; precio: string }[]
  insignias: { id: number; clave: string; nombre: string; tipo: string }[]
  instructores: { id: number; nombre: string }[]
}

export interface PreguntaAdmin {
  id: number
  evaluacion: number
  enunciado: string
  opciones: string[]
  correcta: number
  explicacion?: string
  orden: number
}

export type TipoMaterialCurso = 'pdf' | 'imagen' | 'presentacion' | 'documento' | 'hoja' | 'archivo'

export interface MaterialLeccion {
  id: number
  leccion: number
  titulo: string
  nombre_archivo: string
  tipo: TipoMaterialCurso
  tipo_texto: string
  mime: string
  tamano: number
  orden: number
  subido_en: string
}

export interface LeccionAdmin {
  id: number
  modulo: number
  titulo: string
  contenido: string
  video_url: string
  enlace_url: string
  archivo_nombre: string
  con_pdf: boolean
  materiales?: MaterialLeccion[]
  duracion_min: number
  orden: number
  obligatoria: boolean
}

export interface ModuloCursoAdmin {
  id: number
  curso: number
  titulo: string
  descripcion: string
  orden: number
  lecciones: LeccionAdmin[]
}

export interface EvaluacionAdmin {
  id: number
  curso: number
  modulo: number | null
  titulo: string
  instrucciones: string
  calificacion_minima: number
  intentos_maximos: number
  activa: boolean
  orden: number
  preguntas: PreguntaAdmin[]
}

export interface CursoAdmin {
  id: number
  clave: string
  titulo: string
  tipo: TipoCurso
  tipo_texto: string
  modalidad: ModalidadCurso
  modalidad_texto: string
  descripcion: string
  objetivos: string
  instructor_nombre: string
  instructor_usuario: number | null
  duracion_horas: number
  fecha_inicio: string | null
  fecha_fin: string | null
  cupo: number | null
  inscritos: number
  concepto: number | null
  concepto_nombre: string
  concepto_externo: number | null
  concepto_externo_nombre: string
  es_gratuito: boolean
  precio: string | null
  precio_alumno: string | null
  precio_externo: string | null
  insignia: number | null
  insignia_nombre: string
  requiere_proyecto: boolean
  instrucciones_proyecto: string
  requiere_asistencia: boolean
  asistencia_minima_pct: number
  publicado: boolean
  activo: boolean
  modulos_total: number
  evaluaciones_total: number
  puede_editar?: boolean
  creado: string
  actualizado: string
  modulos?: ModuloCursoAdmin[]
  evaluaciones?: EvaluacionAdmin[]
}

export interface ProgresoCurso {
  pago_cubierto: boolean
  lecciones_completadas: number
  lecciones_totales: number
  porcentaje_lecciones: number
  evaluaciones_aprobadas: number
  evaluaciones_totales: number
  calificacion_promedio: number | null
  proyecto_requerido: boolean
  proyecto_estado: EstadoEntregaCurso | null
  proyecto_ok: boolean
  asistencia_requerida: boolean
  asistencia_minima_pct: number
  asistencia_pct: number
  asistencia_ok: boolean
  requisitos_cumplidos: boolean
  lecciones_completadas_ids: number[]
}

export interface EntregaCursoItem {
  id: number
  url_entrega: string
  archivo_nombre: string
  con_pdf: boolean
  nota: string
  estado: EstadoEntregaCurso
  estado_texto: string
  retroalimentacion: string
  enviada_en: string
  revisada_en: string | null
}

export interface InscripcionCursoAdmin {
  id: number
  folio: string
  codigo: string
  codigo_formateado: string
  curso: number
  curso_clave: string
  curso_titulo: string
  curso_tipo_texto: string
  curso_tiene_insignia: boolean
  puede_editar?: boolean
  participante_nombre: string
  participante_correo: string
  tipo_participante: 'alumno' | 'externo'
  matricula: string
  estado: EstadoInscripcionCurso
  estado_texto: string
  pago_cubierto: boolean
  ficha_referencia: string
  ficha_codigo: string
  ficha_vencida?: boolean
  ficha_vence?: string | null
  asistencia_pct: number
  calificacion_final: string | null
  badge_codigo: string
  inscrita_en: string
  completada_en: string | null
  cancelada_en: string | null
  motivo_cancelacion: string
  progreso: ProgresoCurso
  entrega: EntregaCursoItem | null
}

export interface CursoPublico {
  id: number
  clave: string
  titulo: string
  tipo: TipoCurso
  tipo_texto: string
  modalidad: ModalidadCurso
  modalidad_texto: string
  descripcion: string
  objetivos: string
  instructor_nombre: string
  duracion_horas: number
  fecha_inicio: string | null
  fecha_fin: string | null
  cupo: number | null
  inscritos: number
  cupo_disponible: number | null
  es_gratuito: boolean
  precio: string | null
  precio_alumno?: string | null
  precio_externo?: string | null
  requiere_proyecto: boolean
  requiere_asistencia: boolean
  asistencia_minima_pct: number
  insignia_nombre: string
  temario: {
    id: number
    titulo: string
    orden: number
    lecciones: { id: number; titulo: string; duracion_min: number; obligatoria: boolean }[]
  }[]
}

export interface AulaInscripcionResumen {
  id: number
  folio: string
  curso_clave: string
  curso_titulo: string
  curso_tipo: string
  modalidad: string
  estado: EstadoInscripcionCurso
  pago_cubierto: boolean
  ficha_referencia?: string | null
  ficha_codigo: string | null
  ficha_vencida?: boolean
  ficha_vence?: string | null
  porcentaje: number
  codigo_constancia: string | null
  badge_codigo: string | null
}

export interface AulaYo {
  perfil: {
    tipo: 'alumno' | 'externo'
    nombre: string
    correo: string
    matricula: string
  }
  inscripciones: AulaInscripcionResumen[]
}

export interface PortalCursos {
  inscripciones: AulaInscripcionResumen[]
  disponibles: {
    clave: string
    titulo: string
    tipo: string
    modalidad: string
    duracion_horas: number
    es_gratuito: boolean
    precio: string | null
    precio_alumno?: string | null
    precio_externo?: string | null
  }[]
}

export interface AulaCursoDetalle {
  inscripcion: {
    id: number
    folio: string
    estado: EstadoInscripcionCurso
    pago_cubierto: boolean
    ficha_referencia: string | null
    ficha_codigo: string | null
    ficha_monto: string | null
    ficha_vencida?: boolean
    ficha_vence?: string | null
    asistencia_pct: number
    calificacion_final: number | null
    codigo_constancia: string | null
    badge_codigo: string | null
    completada_en: string | null
  }
  curso: {
    id: number
    clave: string
    titulo: string
    tipo_texto: string
    modalidad_texto: string
    descripcion: string
    objetivos: string
    instructor_nombre: string
    duracion_horas: number
    requiere_proyecto: boolean
    instrucciones_proyecto: string
    requiere_asistencia: boolean
    asistencia_minima_pct: number
    insignia_nombre: string
  }
  progreso: ProgresoCurso
  modulos: {
    id: number
    titulo: string
    descripcion: string
    orden: number
    lecciones: {
      id: number
      titulo: string
      contenido: string
      video_url: string
      enlace_url: string
      con_pdf: boolean
      archivo_nombre: string
      materiales?: MaterialLeccion[]
      duracion_min: number
      obligatoria: boolean
      completada: boolean
    }[]
  }[]
  evaluaciones: {
    id: number
    modulo?: number | null
    titulo: string
    instrucciones: string
    calificacion_minima: number
    intentos_maximos: number
    intentos_usados: number
    intentos_restantes: number
    mejor_calificacion: number | null
    aprobada: boolean
    intentos?: IntentoEvaluacionAula[]
    ultimo_detalle?: DetallePreguntaIntento[]
    preguntas: { id: number; enunciado: string; opciones: string[]; orden: number }[]
  }[]
  avisos?: AvisoCursoItem[]
  mensajes?: MensajeCursoItem[]
  sesiones?: SesionCursoAula[]
  entrega: EntregaCursoItem | null
}

export interface AvisoCursoItem {
  id: number
  curso: number
  titulo: string
  mensaje: string
  fijado: boolean
  creado_por_nombre: string
  creado: string
}

export interface MensajeCursoItem {
  id: number
  curso: number
  leccion: number | null
  leccion_titulo: string
  autor_nombre: string
  es_instructor: boolean
  es_mio: boolean
  texto: string
  creado: string
}

export interface SesionCursoAdmin {
  id: number
  curso: number
  titulo: string
  fecha: string
  hora_inicio: string | null
  hora_fin: string | null
  lugar_o_enlace: string
  orden: number
  presentes_ids: number[]
  total_presentes: number
}

export interface SesionCursoAula {
  id: number
  titulo: string
  fecha: string
  hora_inicio: string | null
  hora_fin: string | null
  lugar_o_enlace: string
  orden: number
  presente: boolean | null
}

export interface EstadisticasCurso {
  total_inscritos: number
  activas: number
  pendientes_pago: number
  fichas_vencidas: number
  completadas: number
  canceladas: number
  tasa_completado_pct: number
  promedio_calificacion: number | null
  avance_promedio_pct: number
  entregas_por_revisar: number
  badges_emitidas: number
}

export interface IntentoEvaluacionAula {
  id: number
  aciertos: number
  total: number
  calificacion: number
  aprobado: boolean
  enviado_en: string
}

export interface DetallePreguntaIntento {
  pregunta: number
  correcta: boolean
  explicacion: string
}

export interface VerificacionCursoPublica {
  valida: boolean
  motivo?: string
  folio?: string
  codigo_formateado?: string
  participante?: string
  curso_titulo?: string
  curso_tipo?: string
  modalidad?: string
  duracion_horas?: number
  instructor_nombre?: string
  completada_en?: string | null
  calificacion_final?: number | null
  badge_codigo?: string | null
}

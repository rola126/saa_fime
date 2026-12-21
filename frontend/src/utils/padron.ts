import type { AlumnoConsulta, CampoTipo, PadronEstado } from '../api/types'

export interface AvisoPadron {
  texto: string
  /** `ok` informa; `alerta` advierte; `error` es lo que el servidor va a rechazar. */
  nivel: 'ok' | 'alerta' | 'error'
}

const SITUACION = { regular: 'Regular', irregular: 'Irregular' }

/**
 * Lo que dice el padrón del alumno para el documento elegido. Espeja la regla del servidor
 * (`EmitirSerializer._validar_padron`), que es quien decide: aquí solo se avisa antes.
 * `consulta` es `'desconocido'` si la matrícula no está registrada.
 */
export function avisoDelPadron(
  padron: PadronEstado | null,
  consulta: AlumnoConsulta | 'desconocido' | null,
  aceptaEgresados: boolean | null,
): AvisoPadron | null {
  if (!padron?.cargado || consulta === null) return null
  const estado = consulta === 'desconocido' ? null : consulta.estado

  if (estado === 'activo' && consulta !== 'desconocido' && aceptaEgresados !== true) {
    const datos = [
      'En el padrón: activo',
      consulta.semestre ? `${consulta.semestre}.º semestre` : '',
      consulta.situacion ? SITUACION[consulta.situacion] : '',
    ]
    return { texto: datos.filter(Boolean).join(' · '), nivel: 'ok' }
  }
  if (aceptaEgresados === null) {
    // Todavía no se elige el documento: solo se informa.
    const que = estado === null ? 'no aparece en el padrón' : `está como «${estado}»`
    return { texto: `No es un alumno activo (${que}).`, nivel: 'alerta' }
  }
  if (aceptaEgresados) {
    if (estado === null) {
      return {
        texto:
          'No aparece en el padrón: se presume egresado, así que se puede emitir y quedará ' +
          'registrado como egresado.',
        nivel: 'ok',
      }
    }
    if (estado === 'activo') {
      return {
        texto:
          'Sigue como alumno activo: este documento solo se emite a egresados. Cuando termine, ' +
          'el administrador lo marca como egresado (Administración → Alumnos).',
        nivel: 'error',
      }
    }
    if (estado === 'egresado') return { texto: 'Egresado.', nivel: 'ok' }
    if (estado === 'baja') {
      return {
        texto: 'Está dado de baja: este documento solo se emite a egresados.',
        nivel: 'error',
      }
    }
    return {
      texto:
        'Ya no aparece en el padrón y aún no está clasificado como egresado o baja. ' +
        'Pide al administrador que lo clasifique.',
      nivel: 'error',
    }
  }
  if (estado === 'egresado') {
    return { texto: 'Es egresado: este documento solo se emite a alumnos activos.', nivel: 'error' }
  }
  if (estado === 'baja') {
    return {
      texto: 'Está dado de baja: este documento solo se emite a alumnos activos.',
      nivel: 'error',
    }
  }
  return {
    texto:
      'No aparece en el padrón de estudiantes activos y este documento solo se emite a ' +
      'alumnos activos. Revisa la matrícula.',
    nivel: 'error',
  }
}

/**
 * Valores que el padrón ya sabe de los campos del documento: el semestre y, si hay un campo
 * «situacion» con esas opciones, regular o irregular. Es una sugerencia: se puede cambiar.
 */
export function desdePadron(campos: CampoTipo[], alumno: AlumnoConsulta): Record<string, string> {
  const valores: Record<string, string> = {}
  for (const c of campos) {
    if (c.tipo === 'semestre' && alumno.semestre) valores[c.clave] = String(alumno.semestre)
    if (
      c.clave === 'situacion' &&
      c.tipo === 'eleccion' &&
      alumno.situacion &&
      c.opciones.includes(alumno.situacion)
    ) {
      valores[c.clave] = alumno.situacion
    }
  }
  return valores
}

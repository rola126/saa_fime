import type { Carrera, Plan } from '../api/types'

/** Planes que se pueden elegir: los activos, o todos si el documento acepta inactivos. */
export function planesVisibles(carrera: Carrera | undefined, aceptaInactivos: boolean): Plan[] {
  if (!carrera) return []
  return carrera.planes.filter((p) => aceptaInactivos || p.activo)
}

/** Carreras que se pueden elegir (con al menos un plan elegible). */
export function carrerasVisibles(carreras: Carrera[], aceptaInactivos: boolean): Carrera[] {
  return carreras.filter(
    (c) => (aceptaInactivos || c.activa) && planesVisibles(c, aceptaInactivos).length > 0,
  )
}

/**
 * Ajusta la carrera y el plan elegidos a lo permitido por el documento: si ya no son
 * válidos se limpian; con un solo plan elegible se elige solo.
 */
export function normalizarSeleccion(
  carreras: Carrera[],
  carrera: string,
  plan: string,
  aceptaInactivos: boolean,
): { carrera: string; plan: string } {
  const c = carrerasVisibles(carreras, aceptaInactivos).find((x) => x.nombre === carrera)
  if (!c) return { carrera: '', plan: '' }
  const planes = planesVisibles(c, aceptaInactivos)
  if (planes.some((p) => p.clave === plan)) return { carrera, plan }
  return { carrera, plan: planes.length === 1 ? planes[0].clave : '' }
}

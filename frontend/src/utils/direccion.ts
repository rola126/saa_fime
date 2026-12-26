import type { Perfil } from '../api/types'

/** Dónde entran los alumnos y externos: su propia dirección, o esta misma. */
export const direccionAlumnos = (perfil: Perfil | null) =>
  perfil?.direccion_alumnos || window.location.origin

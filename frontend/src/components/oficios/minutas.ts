import type { Acuerdo, EstadoAcuerdo, EstadoMinuta, TipoMinuta } from '../../api/types'

export const ETIQUETA_TIPO: Record<TipoMinuta, string> = {
  direccion: 'Dirección',
  academia: 'Academia',
  consejo: 'Consejo',
  administrativa: 'Administrativa',
  otra: 'Otra',
}

export const ETIQUETA_ESTADO: Record<EstadoMinuta, string> = {
  convocada: 'Convocada',
  borrador: 'Borrador',
  aprobada: 'Aprobada',
  cancelada: 'Cancelada',
}

export const CLASE_ESTADO: Record<EstadoMinuta, string> = {
  convocada: 'etiqueta',
  borrador: 'etiqueta pendiente',
  aprobada: 'etiqueta pagado',
  cancelada: 'etiqueta cancelado',
}

export const ETIQUETA_ACUERDO: Record<EstadoAcuerdo, string> = {
  pendiente: 'Pendiente',
  en_proceso: 'En proceso',
  cumplido: 'Cumplido',
  cancelado: 'Cancelado',
}

const CLASE_ACUERDO: Record<EstadoAcuerdo, string> = {
  pendiente: 'etiqueta pendiente',
  en_proceso: 'etiqueta pendiente',
  cumplido: 'etiqueta pagado',
  cancelado: 'etiqueta cancelado',
}

/** Cómo va: con su color, y si ya se pasó de su fecha. */
export const comoVa = (ac: Acuerdo) =>
  ac.vencido
    ? { clase: 'etiqueta cancelado', texto: 'Vencido' }
    : { clase: CLASE_ACUERDO[ac.estado], texto: ETIQUETA_ACUERDO[ac.estado] }

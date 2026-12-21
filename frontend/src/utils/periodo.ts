/**
 * Periodo escolar de una fecha de expedición (`AAAA-MM-DD`): enero – junio o
 * agosto – diciembre del mismo año. Julio, de vacaciones, cuenta con el semestre que
 * terminó. Espeja `constancias/periodos.py`: el servidor es quien lo pone en el documento;
 * aquí solo se muestra para que se vea antes de emitir.
 */
export function periodoEscolar(fecha: string): string {
  const [anio, mes] = fecha.split('-')
  if (!/^\d{4}$/.test(anio ?? '') || !/^\d{2}$/.test(mes ?? '')) return ''
  return Number(mes) <= 7 ? `Enero – junio ${anio}` : `Agosto – diciembre ${anio}`
}

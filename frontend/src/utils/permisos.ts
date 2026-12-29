import type { GrupoPermisos, Interruptor, ModuloGestion, Permisos } from '../api/types'

/** Calcula los permisos efectivos sumando grupos y aplicando excepciones propias. */
export function permisosEfectivos(valor: Permisos, grupos: GrupoPermisos[] = []): Permisos {
  const quitados = new Set(valor.quitados ?? [])
  const docsQuitados = new Set(valor.documentos_quitados ?? [])
  const resultado: Permisos = {
    ...valor,
    documentos: [...(valor.documentos ?? [])],
    quitados: [...quitados],
    documentos_quitados: [...docsQuitados],
  }
  const docs = new Set<number>(resultado.documentos)
  for (const g of grupos) {
    for (const clave of Object.keys(g) as (keyof GrupoPermisos)[]) {
      if (clave === 'id' || clave === 'nombre' || clave === 'personas' || clave === 'miembros') {
        continue
      }
      if (clave === 'documentos') {
        for (const id of g.documentos ?? []) {
          if (!docsQuitados.has(id)) docs.add(id)
        }
        continue
      }
      if (clave === 'quitados' || clave === 'documentos_quitados') continue
      const interruptor = clave as Interruptor
      if (g[interruptor] && !quitados.has(interruptor)) {
        resultado[interruptor] = true
      }
    }
  }
  for (const q of quitados) {
    resultado[q] = false
  }
  resultado.documentos = [...docs].filter((id) => !docsQuitados.has(id))
  return resultado
}

export interface ResumenModulo {
  clave: string
  nombre: string
  nivel: 'ninguno' | 'basico' | 'parcial' | 'completo'
  activos: number
  total: number
}

/** Resume qué nivel de acceso tiene una persona o grupo en cada módulo encendido. */
export function resumenPorModulo(
  valor: Permisos,
  modulos: ModuloGestion[],
  grupos: GrupoPermisos[] = [],
): ResumenModulo[] {
  const efectivos = permisosEfectivos(valor, grupos)
  return modulos
    .filter((m) => m.activo)
    .map((m) => {
      const entrar = m.permisos[0]?.clave
      const tieneEntrar = entrar ? Boolean(efectivos[entrar]) : false
      const total = m.permisos.length
      if (!tieneEntrar) {
        return { clave: m.clave, nombre: m.nombre, nivel: 'ninguno' as const, activos: 0, total }
      }
      const activos = m.permisos.filter((p) => Boolean(efectivos[p.clave])).length
      const nivel =
        activos >= total ? 'completo' : activos === 1 && total > 1 ? 'basico' : 'parcial'
      return { clave: m.clave, nombre: m.nombre, nivel, activos, total }
    })
}

/** Texto compacto de los módulos que otorga un grupo o perfil. */
export function resumenCortoGrupo(grupo: Permisos, modulos: ModuloGestion[]): string {
  const activos = resumenPorModulo(grupo, modulos).filter((m) => m.nivel !== 'ninguno')
  if (activos.length === 0) return 'Sin módulos activos'
  return activos
    .map((m) => {
      if (m.total === 1 || m.nivel === 'completo') return m.nombre
      if (m.nivel === 'basico') return `${m.nombre} (solo entrar)`
      return `${m.nombre} (${m.activos}/${m.total})`
    })
    .join(' · ')
}

/** Indica si existen permisos o excepciones asignadas directamente a una persona. */
export function tieneAjustesPropios(valor: Permisos): boolean {
  if ((valor.documentos?.length ?? 0) > 0) return true
  if ((valor.quitados?.length ?? 0) > 0) return true
  if ((valor.documentos_quitados?.length ?? 0) > 0) return true
  for (const [clave, v] of Object.entries(valor)) {
    if (clave === 'documentos' || clave === 'quitados' || clave === 'documentos_quitados') {
      continue
    }
    if (v === true) return true
  }
  return false
}

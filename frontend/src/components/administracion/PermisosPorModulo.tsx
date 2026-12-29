import { useState } from 'react'
import type {
  GrupoPermisos,
  Interruptor,
  ModuloGestion,
  Permisos,
  TipoGestion,
} from '../../api/types'
import { useDatos } from '../../api/useDatos'
import { contiene } from '../../utils/texto'
import { Casilla } from './Formulario'

interface Props {
  valor: Permisos
  onCambio: (valor: Permisos) => void
  /** Los grupos de la persona: lo que dan sale marcado, y se le puede quitar solo a ella. */
  grupos?: GrupoPermisos[]
}

/** La lista con ese elemento, o sin él. */
const con = <T,>(lista: T[], x: T, si: boolean) => [
  ...lista.filter((y) => y !== x),
  ...(si ? [x] : []),
]

/** Lo que se le da a una persona o a un grupo en cada módulo encendido. */
export default function PermisosPorModulo({ valor, onCambio, grupos = [] }: Props) {
  const [busqueda, setBusqueda] = useState('')
  const [soloActivos, setSoloActivos] = useState(false)
  const modulos = useDatos<ModuloGestion[]>(
    '/gestion/modulos/',
    'No se pudieron cargar los módulos.',
  )
  const encendidos = modulos.datos?.filter((m) => m.activo) ?? []
  const tipos = useDatos<TipoGestion[]>(
    encendidos.some((m) => m.clave === 'tramites') ? '/gestion/tipos/' : null,
    'No se pudieron cargar los documentos.',
  )
  // Los de empleados no se marcan uno por uno: van con su propio permiso.
  const formatos = tipos.datos?.filter((t) => !t.para_empleados) ?? []
  const { quitados = [], documentos_quitados: sinFormato = [] } = valor

  const poner = (cambio: Partial<Permisos>) => onCambio({ ...valor, ...cambio })
  const loDa = (clave: Interruptor) => grupos.find((g) => g[clave])
  const daFormato = (id: number) => grupos.find((g) => g.documentos.includes(id))
  const tiene = (clave: Interruptor) => !quitados.includes(clave) && (valor[clave] || !!loDa(clave))
  const emite = (id: number) =>
    !sinFormato.includes(id) &&
    (tiene('todos_los_documentos') || valor.documentos.includes(id) || !!daFormato(id))

  /** Lo que ya da el grupo no se repite en lo propio: se hereda, o se anota como quitado. */
  const dar = (clave: Interruptor, si: boolean): Partial<Permisos> => ({
    [clave]: si && !loDa(clave),
    quitados: con(quitados, clave, !si && !!loDa(clave)),
  })

  function aplicarNivelModulo(modulo: ModuloGestion, nivel: 'ninguno' | 'basico' | 'todo') {
    const entrar = modulo.permisos[0].clave
    const nuevosQuitados = new Set(quitados)
    const cambios: Partial<Permisos> = {}
    for (const p of modulo.permisos) {
      const si = nivel === 'todo' || (nivel === 'basico' && p.clave === entrar)
      const grupoDa = Boolean(loDa(p.clave))
      cambios[p.clave] = si && !grupoDa
      if (!si && grupoDa) nuevosQuitados.add(p.clave)
      else nuevosQuitados.delete(p.clave)
    }
    if (modulo.clave === 'tramites') {
      cambios.documentos = []
      cambios.documentos_quitados = []
    }
    poner({ ...cambios, quitados: [...nuevosQuitados] })
  }

  function cambiar(modulo: ModuloGestion, clave: Interruptor, si: boolean) {
    if (clave === modulo.permisos[0].clave && !si) {
      // Sin entrar al módulo, lo demás no sirve: se quita junto.
      const suyos = Object.fromEntries(modulo.permisos.map((p) => [p.clave, false]))
      poner({
        ...suyos,
        ...dar(clave, false),
        ...(modulo.clave === 'tramites' ? { documentos: [] } : {}),
      })
    } else if (clave === 'todos_los_documentos') {
      // Al desmarcar quedan marcados uno por uno, para quitar solo los que sobren.
      poner({
        ...dar(clave, si),
        documentos: si ? [] : formatos.map((t) => t.id),
        documentos_quitados: [],
      })
    } else {
      const entrar = modulo.permisos[0].clave
      if (clave !== entrar && si && !tiene(entrar)) {
        const extra = dar(entrar, true)
        const base = dar(clave, true)
        poner({
          ...extra,
          ...base,
          quitados: quitados.filter((q) => q !== entrar && q !== clave),
        })
      } else {
        poner(dar(clave, si))
      }
    }
  }

  function cambiarFormato(id: number, si: boolean) {
    // Quitar uno deja de ser «todos»: los demás quedan marcados uno por uno.
    const todos = tiene('todos_los_documentos')
    poner({
      ...(todos && !si ? dar('todos_los_documentos', false) : {}),
      documentos: con(
        todos && !si ? formatos.map((t) => t.id) : valor.documentos,
        id,
        si && !daFormato(id),
      ),
      documentos_quitados: con(sinFormato, id, !si && !!daFormato(id)),
    })
  }

  function casilla(
    etiqueta: string,
    marcada: boolean,
    grupo: GrupoPermisos | undefined,
    onSi: (si: boolean) => void,
  ) {
    return (
      <Casilla
        key={etiqueta}
        etiqueta={etiqueta}
        marcada={marcada}
        ayuda={
          grupo &&
          (marcada
            ? `Se lo da el grupo ${grupo.nombre}.`
            : `El grupo ${grupo.nombre} lo da; a esta persona se le quitó.`)
        }
        onCambio={onSi}
      />
    )
  }

  const activosCount = encendidos.filter((m) => tiene(m.permisos[0].clave)).length
  const visibles = encendidos.filter((m) => {
    const entrar = m.permisos[0].clave
    if (soloActivos && !tiene(entrar)) return false
    if (!busqueda.trim()) return true
    const texto = [
      m.nombre,
      m.descripcion,
      ...m.permisos.map((p) => p.etiqueta),
      ...(m.clave === 'tramites' ? formatos.map((f) => f.nombre) : []),
    ].join(' ')
    return contiene(texto, busqueda)
  })

  return (
    <>
      {encendidos.length > 0 && (
        <div className="permisos-herramientas">
          <input
            type="search"
            aria-label="Buscar permiso o módulo"
            placeholder="Buscar módulo o permiso (ej. conciliar, alumnos)…"
            value={busqueda}
            onChange={(e) => setBusqueda(e.target.value)}
          />
          <div className="chips" role="group" aria-label="Filtrar módulos">
            <button
              type="button"
              className={!soloActivos ? 'chip activo' : 'chip'}
              aria-pressed={!soloActivos}
              onClick={() => setSoloActivos(false)}
            >
              Todos <span className="chip-cuenta">{encendidos.length}</span>
            </button>
            <button
              type="button"
              className={soloActivos ? 'chip activo' : 'chip'}
              aria-pressed={soloActivos}
              onClick={() => setSoloActivos(true)}
            >
              Con acceso <span className="chip-cuenta">{activosCount}</span>
            </button>
          </div>
        </div>
      )}
      {visibles.map((m) => {
        const entrar = m.permisos[0].clave
        const moduloActivo = tiene(entrar)
        const total = m.permisos.length
        const activos = moduloActivo ? m.permisos.filter((p) => tiene(p.clave)).length : 0
        const estadoTexto = !moduloActivo
          ? 'Sin acceso'
          : activos >= total
            ? 'Completo'
            : activos === 1 && total > 1
              ? 'Solo entrar'
              : `${activos}/${total}`
        const mostrarTodo = Boolean(busqueda.trim()) && m.permisos.length > 1
        return (
          <fieldset
            key={m.clave}
            className={moduloActivo ? 'modulo-permisos activo' : 'modulo-permisos'}
          >
            <legend>{m.nombre}</legend>
            <div className="modulo-permisos-cabecera">
              <span className={moduloActivo ? 'etiqueta beca' : 'etiqueta'}>{estadoTexto}</span>
              <div className="acciones" role="group" aria-label={`Nivel rápido de ${m.nombre}`}>
                <button
                  type="button"
                  className="btn pequeno secundario"
                  aria-label={`Sin acceso a ${m.nombre}`}
                  disabled={!moduloActivo}
                  onClick={() => aplicarNivelModulo(m, 'ninguno')}
                >
                  Sin acceso
                </button>
                {m.permisos.length > 1 && (
                  <button
                    type="button"
                    className="btn pequeno secundario"
                    aria-label={`Solo entrar a ${m.nombre}`}
                    onClick={() => aplicarNivelModulo(m, 'basico')}
                  >
                    Solo entrar
                  </button>
                )}
                <button
                  type="button"
                  className="btn pequeno secundario"
                  aria-label={`Todo en ${m.nombre}`}
                  disabled={moduloActivo && activos >= total}
                  onClick={() => aplicarNivelModulo(m, 'todo')}
                >
                  Todo
                </button>
              </div>
            </div>
            {m.permisos
              .filter((p) => moduloActivo || mostrarTodo || p.clave === entrar)
              .map((p) => (
                <div key={p.clave}>
                  {casilla(p.etiqueta, tiene(p.clave), loDa(p.clave), (si) =>
                    cambiar(m, p.clave, si),
                  )}
                  {p.clave === 'todos_los_documentos' && moduloActivo && (
                    <div className="sangria">
                      {formatos.map((t) =>
                        casilla(`Emitir ${t.nombre}`, emite(t.id), daFormato(t.id), (si) =>
                          cambiarFormato(t.id, si),
                        ),
                      )}
                    </div>
                  )}
                </div>
              ))}
          </fieldset>
        )
      })}
      {encendidos.length > 0 && visibles.length === 0 && (
        <p className="ayuda">Ningún módulo o permiso coincide con la búsqueda.</p>
      )}
      {(modulos.error || tipos.error) && <p className="error">{modulos.error || tipos.error}</p>}
    </>
  )
}

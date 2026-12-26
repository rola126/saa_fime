import type {
  GrupoPermisos,
  Interruptor,
  ModuloGestion,
  Permisos,
  TipoGestion,
} from '../../api/types'
import { useDatos } from '../../api/useDatos'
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
      poner(dar(clave, si))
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

  return (
    <>
      {encendidos.map((m) => {
        const entrar = m.permisos[0].clave
        return (
          <fieldset key={m.clave}>
            <legend>{m.nombre}</legend>
            {m.permisos
              .filter((p) => tiene(entrar) || p.clave === entrar)
              .map((p) => (
                <div key={p.clave}>
                  {casilla(p.etiqueta, tiene(p.clave), loDa(p.clave), (si) =>
                    cambiar(m, p.clave, si),
                  )}
                  {p.clave === 'todos_los_documentos' && (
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
      {(modulos.error || tipos.error) && <p className="error">{modulos.error || tipos.error}</p>}
    </>
  )
}

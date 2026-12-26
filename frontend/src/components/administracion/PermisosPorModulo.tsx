import type { GrupoPermisos, ModuloGestion, Permisos, TipoGestion } from '../../api/types'
import { useDatos } from '../../api/useDatos'
import { Casilla } from './Formulario'

type Clave = ModuloGestion['permisos'][number]['clave']

interface Props {
  valor: Permisos
  onCambio: (valor: Permisos) => void
  /** Los grupos de la persona: lo que ya dan sale marcado y no se quita aquí. */
  grupos?: GrupoPermisos[]
}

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
  const poner = (cambio: Partial<Permisos>) => onCambio({ ...valor, ...cambio })
  const loDa = (clave: Clave) => grupos.find((g) => g[clave])

  function cambiar(modulo: ModuloGestion, clave: Clave, si: boolean) {
    if (clave === modulo.permisos[0].clave && !si) {
      // Sin entrar al módulo, lo demás no sirve: se quita junto.
      const suyos = Object.fromEntries(modulo.permisos.map((p) => [p.clave, false]))
      poner({ ...suyos, ...(modulo.clave === 'tramites' ? { documentos: [] } : {}) })
    } else if (clave === 'todos_los_documentos') {
      // Al desmarcar quedan marcados uno por uno, para quitar solo los que sobren.
      poner({ [clave]: si, documentos: si ? [] : (tipos.datos ?? []).map((t) => t.id) })
    } else {
      poner({ [clave]: si })
    }
  }

  function casilla(
    etiqueta: string,
    propia: boolean,
    grupo: GrupoPermisos | undefined,
    onSi: (si: boolean) => void,
  ) {
    return (
      <Casilla
        key={etiqueta}
        etiqueta={etiqueta}
        marcada={propia || grupo !== undefined}
        deshabilitada={grupo !== undefined}
        ayuda={grupo && `Se lo da el grupo ${grupo.nombre}.`}
        onCambio={onSi}
      />
    )
  }

  return (
    <>
      {encendidos.map((m) => {
        const entrar = m.permisos[0].clave
        const entra = valor[entrar] || loDa(entrar)
        return (
          <fieldset key={m.clave}>
            <legend>{m.nombre}</legend>
            {m.permisos
              .filter((p) => entra || p.clave === entrar)
              .map((p) => (
                <div key={p.clave}>
                  {casilla(p.etiqueta, valor[p.clave], loDa(p.clave), (si) =>
                    cambiar(m, p.clave, si),
                  )}
                  {p.clave === 'todos_los_documentos' && !valor[p.clave] && !loDa(p.clave) && (
                    <div className="sangria">
                      {tipos.datos?.map((t) =>
                        casilla(
                          `Emitir ${t.nombre}`,
                          valor.documentos.includes(t.id),
                          grupos.find((g) => g.documentos.includes(t.id)),
                          (si) =>
                            poner({
                              documentos: si
                                ? [...valor.documentos, t.id]
                                : valor.documentos.filter((id) => id !== t.id),
                            }),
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

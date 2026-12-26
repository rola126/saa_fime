import { useState } from 'react'
import { api } from '../api/client'
import { erroresDeFormulario } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { MEDIO_PEDIDO } from '../api/types'
import type { OrdenDeCompra } from '../api/types'
import { comoCampo } from '../utils/fecha'
import { Campo } from './administracion/Formulario'

interface Props {
  orden: OrdenDeCompra
  onGuardada: (aviso: string) => void
  onVolver: () => void
}

/** Ya se le mandó al proveedor: cuándo, cómo y con qué número lo tiene él. */
export default function MarcarPedida({ orden, onGuardada, onVolver }: Props) {
  const [datos, setDatos] = useState({
    fecha: orden.pedida ?? comoCampo(),
    medio: orden.medio,
    pedido_proveedor: orden.pedido_proveedor,
  })
  const [errores, setErrores] = useState<ErroresDeFormulario>({ general: '', campos: {} })
  const [guardando, setGuardando] = useState(false)
  const poner = (cambio: Partial<typeof datos>) => setDatos({ ...datos, ...cambio })

  async function guardar() {
    setGuardando(true)
    try {
      await api.post(`/compras/ordenes/${orden.id}/pedir/`, datos)
      onGuardada(`Se anotó el pedido de ${orden.folio}.`)
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <form
      className="edicion"
      aria-label="Marcar como pedida"
      onSubmit={(e) => {
        e.preventDefault()
        void guardar()
      }}
    >
      <div className="edicion-campos">
        <Campo etiqueta="Cómo se le pidió" error={errores.campos.medio}>
          <select
            value={datos.medio}
            onChange={(e) => poner({ medio: e.target.value as OrdenDeCompra['medio'] })}
            required
          >
            <option value="">Elige una opción</option>
            {Object.entries(MEDIO_PEDIDO).map(([clave, texto]) => (
              <option key={clave} value={clave}>
                {texto}
              </option>
            ))}
          </select>
        </Campo>
        <Campo etiqueta="Qué día se pidió" error={errores.campos.fecha}>
          <input
            type="date"
            value={datos.fecha}
            max={comoCampo()}
            onChange={(e) => poner({ fecha: e.target.value })}
            required
          />
        </Campo>
        <Campo
          etiqueta="Número de pedido del proveedor (opcional)"
          ayuda="El que le pone el proveedor. Si lo da después, se agrega entonces."
          error={errores.campos.pedido_proveedor}
        >
          <input
            value={datos.pedido_proveedor}
            maxLength={40}
            autoComplete="off"
            onChange={(e) => poner({ pedido_proveedor: e.target.value })}
          />
        </Campo>
      </div>
      {errores.general && (
        <p className="error" role="alert">
          {errores.general}
        </p>
      )}
      <div className="acciones">
        <button className="btn" disabled={guardando}>
          {guardando ? 'Guardando…' : 'Guardar'}
        </button>
        <button type="button" className="btn secundario" onClick={onVolver}>
          Volver
        </button>
      </div>
    </form>
  )
}

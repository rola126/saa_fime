import { useState } from 'react'
import { api } from '../api/client'
import { erroresDeFormulario } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import type { Pagina, Proveedor } from '../api/types'
import { useDatos } from '../api/useDatos'
import Paginacion from '../components/Paginacion'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, MarcoDeFormulario } from '../components/administracion/Formulario'

/** A quién se le compra. También se registran solos al hacer una orden. */
export default function Proveedores() {
  const avisar = useAvisar()
  const [busqueda, setBusqueda] = useState('')
  const [pagina, setPagina] = useState(1)
  const [editando, setEditando] = useState<Proveedor | 'nuevo' | null>(null)
  const { datos, error, recargar } = useDatos<Pagina<Proveedor>>(
    `/compras/proveedores/?q=${encodeURIComponent(busqueda.trim())}&page=${pagina}`,
    'No se pudieron cargar los proveedores.',
  )
  return (
    <>
      <div className="encabezado-seccion">
        <h1>Proveedores</h1>
        <button className="btn" onClick={() => setEditando('nuevo')}>
          Nuevo proveedor
        </button>
      </div>
      <p className="ayuda">
        Quien se escribe por primera vez en una orden queda aquí. Completa sus datos: salen en la
        hoja que se le manda.
      </p>
      <div className="herramientas">
        <input
          type="search"
          placeholder="Buscar por nombre"
          aria-label="Buscar proveedores"
          value={busqueda}
          onChange={(e) => {
            setBusqueda(e.target.value)
            setPagina(1)
          }}
        />
      </div>
      {error && <p className="error">{error}</p>}
      <ul className="filas">
        {datos?.results.map((p) => (
          <li key={p.id} className="fila">
            <div className="fila-datos">
              <strong>{p.nombre}</strong>
              <div className="ayuda">
                {[p.rfc, p.telefono, p.correo].filter(Boolean).join(', ') || 'Faltan sus datos'}
              </div>
            </div>
            <button
              className="btn pequeno secundario"
              aria-label={`Editar ${p.nombre}`}
              onClick={() => setEditando(p)}
            >
              Editar
            </button>
          </li>
        ))}
      </ul>
      {datos?.count === 0 && (
        <p className="vacio">
          {busqueda.trim() ? 'Ninguno coincide.' : 'Todavía no hay proveedores.'}
        </p>
      )}
      {datos && <Paginacion pagina={pagina} total={datos.count} onCambio={setPagina} />}
      {editando && (
        <FormProveedor
          proveedor={editando === 'nuevo' ? null : editando}
          onGuardado={(nombre) => {
            setEditando(null)
            avisar(`Se guardó «${nombre}».`)
            recargar()
          }}
          onCancelar={() => setEditando(null)}
        />
      )}
    </>
  )
}

interface FormProveedorProps {
  proveedor: Proveedor | null
  onGuardado: (nombre: string) => void
  onCancelar: () => void
}

function FormProveedor({ proveedor, onGuardado, onCancelar }: FormProveedorProps) {
  const [datos, setDatos] = useState({
    nombre: proveedor?.nombre ?? '',
    rfc: proveedor?.rfc ?? '',
    telefono: proveedor?.telefono ?? '',
    correo: proveedor?.correo ?? '',
  })
  const [errores, setErrores] = useState<ErroresDeFormulario>({ general: '', campos: {} })
  const [guardando, setGuardando] = useState(false)
  const poner = (cambio: Partial<typeof datos>) => setDatos({ ...datos, ...cambio })

  async function guardar() {
    setGuardando(true)
    try {
      if (proveedor) await api.patch(`/compras/proveedores/${proveedor.id}/`, datos)
      else await api.post('/compras/proveedores/', datos)
      onGuardado(datos.nombre.trim())
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={proveedor ? `Editar ${proveedor.nombre}` : 'Nuevo proveedor'}
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general}
    >
      <Campo etiqueta="Nombre o empresa" error={errores.campos.nombre}>
        <input
          value={datos.nombre}
          maxLength={200}
          onChange={(e) => poner({ nombre: e.target.value })}
          required
        />
      </Campo>
      <Campo etiqueta="RFC (opcional)" error={errores.campos.rfc}>
        <input
          value={datos.rfc}
          maxLength={13}
          autoComplete="off"
          spellCheck={false}
          onChange={(e) => poner({ rfc: e.target.value.toUpperCase() })}
        />
      </Campo>
      <Campo etiqueta="Teléfono (opcional)" error={errores.campos.telefono}>
        <input
          type="tel"
          value={datos.telefono}
          maxLength={30}
          onChange={(e) => poner({ telefono: e.target.value })}
        />
      </Campo>
      <Campo etiqueta="Correo (opcional)" error={errores.campos.correo}>
        <input
          type="email"
          value={datos.correo}
          maxLength={254}
          onChange={(e) => poner({ correo: e.target.value })}
        />
      </Campo>
    </MarcoDeFormulario>
  )
}

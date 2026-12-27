import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import type { MaterialLab, Pagina, ResumenLaboratorios } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import Paginacion from '../components/Paginacion'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, Casilla, MarcoDeFormulario } from '../components/administracion/Formulario'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }

/** Catálogo de herramienta y equipo prestable por taller. */
export default function MaterialesLaboratorio() {
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const [busqueda, setBusqueda] = useState('')
  const [estado, setEstado] = useState('activos')
  const [pagina, setPagina] = useState(1)
  const [editando, setEditando] = useState<MaterialLab | 'nuevo' | null>(null)
  const maneja = Boolean(perfil?.es_admin || perfil?.permisos?.maneja_laboratorios)

  const filtros = new URLSearchParams({ estado, q: busqueda.trim(), page: String(pagina) })
  const { datos, error, recargar } = useDatos<Pagina<MaterialLab>>(
    `/laboratorios/material/?${filtros}`,
    'No se pudo cargar el material prestable.',
  )

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Material prestable</h1>
        <div className="acciones">
          {maneja && (
            <button className="btn" onClick={() => setEditando('nuevo')}>
              Agregar material
            </button>
          )}
          <Link className="btn secundario" to="/laboratorios">
            Volver a préstamos
          </Link>
        </div>
      </div>
      <div className="herramientas">
        <input
          type="search"
          placeholder="Buscar por nombre, taller o código"
          aria-label="Buscar material"
          value={busqueda}
          onChange={(e) => {
            setBusqueda(e.target.value)
            setPagina(1)
          }}
        />
        <div className="chips" role="group" aria-label="Filtrar material">
          {(
            [
              ['activos', 'En uso'],
              ['inactivos', 'Inactivos'],
              ['todos', 'Todos'],
            ] as const
          ).map(([clave, texto]) => (
            <button
              key={clave}
              className={estado === clave ? 'chip activo' : 'chip'}
              aria-pressed={estado === clave}
              onClick={() => {
                setEstado(clave)
                setPagina(1)
              }}
            >
              {texto}
            </button>
          ))}
        </div>
      </div>
      {error && <p className="error">{error}</p>}
      {datos && (
        <>
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Material</th>
                <th>Taller</th>
                <th>Código</th>
                <th>Disponibles</th>
                <th>Estado</th>
                {maneja && <th />}
              </tr>
            </thead>
            <tbody>
              {datos.results.map((m) => (
                <tr key={m.id}>
                  <td data-label="Material">
                    <strong>{m.nombre}</strong>
                    {m.notas && <span className="sub">{m.notas}</span>}
                  </td>
                  <td data-label="Taller">{m.taller}</td>
                  <td data-label="Código">{m.codigo || '—'}</td>
                  <td data-label="Disponibles">
                    {m.disponibles} de {m.total}
                  </td>
                  <td data-label="Estado">
                    <span className={`etiqueta ${m.activo ? 'pagado' : ''}`}>
                      {m.activo ? 'En uso' : 'Inactivo'}
                    </span>
                  </td>
                  {maneja && (
                    <td>
                      <button className="btn secundario pequeno" onClick={() => setEditando(m)}>
                        Editar
                      </button>
                    </td>
                  )}
                </tr>
              ))}
              {datos.results.length === 0 && (
                <tr>
                  <td colSpan={maneja ? 6 : 5}>Sin material registrado.</td>
                </tr>
              )}
            </tbody>
          </table>
          <Paginacion pagina={pagina} total={datos.count} onCambio={setPagina} />
        </>
      )}
      {editando && (
        <FormMaterial
          material={editando === 'nuevo' ? null : editando}
          onGuardado={() => {
            avisar('Material guardado.')
            setEditando(null)
            recargar()
          }}
          onCancelar={() => setEditando(null)}
        />
      )}
    </>
  )
}

function FormMaterial({
  material,
  onGuardado,
  onCancelar,
}: {
  material: MaterialLab | null
  onGuardado: () => void
  onCancelar: () => void
}) {
  const { datos: resumen } = useDatos<ResumenLaboratorios>(
    '/laboratorios/material/resumen/',
    'No se pudieron cargar los talleres.',
  )
  const [nombre, setNombre] = useState(material?.nombre ?? '')
  const [taller, setTaller] = useState(material?.taller ?? '')
  const [codigo, setCodigo] = useState(material?.codigo ?? '')
  const [total, setTotal] = useState(String(material?.total ?? 1))
  const [notas, setNotas] = useState(material?.notas ?? '')
  const [activo, setActivo] = useState(material?.activo ?? true)
  const [errores, setErrores] = useState<ErroresDeFormulario>(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    const cuerpo = {
      nombre: nombre.trim(),
      taller: taller.trim(),
      codigo: codigo.trim(),
      total: Number(total),
      notas: notas.trim(),
      activo,
    }
    try {
      if (material) {
        await api.patch(`/laboratorios/material/${material.id}/`, cuerpo)
      } else {
        await api.post('/laboratorios/material/', cuerpo)
      }
      onGuardado()
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={material ? 'Editar material' : 'Agregar material'}
      guardando={guardando}
      general={errores.general}
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
    >
      <Campo etiqueta="Nombre" error={errores.campos.nombre}>
        <input
          value={nombre}
          maxLength={120}
          required
          onChange={(e) => setNombre(e.target.value)}
        />
      </Campo>
      <Campo etiqueta="Taller o laboratorio" error={errores.campos.taller}>
        <input
          value={taller}
          maxLength={120}
          required
          list="talleres-de-laboratorio"
          onChange={(e) => setTaller(e.target.value)}
        />
      </Campo>
      <datalist id="talleres-de-laboratorio">
        {resumen?.talleres.map((t) => (
          <option key={t} value={t} />
        ))}
      </datalist>
      <Campo etiqueta="Código o etiqueta (opcional)" error={errores.campos.codigo}>
        <input value={codigo} maxLength={60} onChange={(e) => setCodigo(e.target.value)} />
      </Campo>
      <Campo etiqueta="Cantidad total" error={errores.campos.total}>
        <input
          type="number"
          min={Math.max(1, material?.prestados ?? 0)}
          required
          value={total}
          onChange={(e) => setTotal(e.target.value)}
        />
      </Campo>
      <Campo etiqueta="Notas (opcional)" error={errores.campos.notas}>
        <input value={notas} maxLength={300} onChange={(e) => setNotas(e.target.value)} />
      </Campo>
      <Casilla etiqueta="En uso" marcada={activo} onCambio={setActivo} />
    </MarcoDeFormulario>
  )
}

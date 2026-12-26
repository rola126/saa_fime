import { useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../../api/client'
import { erroresDeFormulario, primerMensaje } from '../../api/errores'
import type { Puesto } from '../../api/types'
import { useDatos } from '../../api/useDatos'
import { useAvisar } from '../../components/administracion/contextoAvisos'

/** Puesto y nombre de quien lo ocupa; sin `puesto` es el renglón para agregar uno. */
function FormPuesto({ puesto, onCambio }: { puesto?: Puesto; onCambio: () => void }) {
  const avisar = useAvisar()
  const [cargo, setCargo] = useState(puesto?.cargo ?? '')
  const [nombre, setNombre] = useState(puesto?.nombre ?? '')
  const [error, setError] = useState('')
  const sinCambios = puesto !== undefined && cargo === puesto.cargo && nombre === puesto.nombre

  async function guardar(e: FormEvent) {
    e.preventDefault()
    setError('')
    try {
      const datos = { cargo: cargo.trim(), nombre: nombre.trim() }
      if (puesto) {
        await api.patch(`/gestion/puestos/${puesto.id}/`, datos)
        avisar('Se guardó. Sale en los documentos que se emitan desde ahora.')
      } else {
        await api.post('/gestion/puestos/', datos)
        setCargo('')
        setNombre('')
        avisar('Puesto agregado.')
      }
      onCambio()
    } catch (err) {
      const { general, campos } = erroresDeFormulario(err)
      setError(campos.cargo ?? campos.nombre ?? general)
    }
  }

  async function borrar(p: Puesto) {
    if (!window.confirm(`¿Borrar el puesto «${p.cargo}»?`)) return
    try {
      await api.delete(`/gestion/puestos/${p.id}/`)
      avisar('Puesto borrado.')
      onCambio()
    } catch (err) {
      avisar(primerMensaje(err), 'error')
    }
  }

  return (
    <form
      className="puesto"
      aria-label={puesto ? puesto.cargo : 'Agregar puesto'}
      onSubmit={guardar}
    >
      <label>
        Puesto
        <input value={cargo} required maxLength={200} onChange={(e) => setCargo(e.target.value)} />
      </label>
      <label>
        Nombre
        <input
          value={nombre}
          maxLength={120}
          placeholder="Sin nombre: sale solo el puesto"
          onChange={(e) => setNombre(e.target.value)}
        />
      </label>
      <span className="acciones">
        <button className="btn pequeno" disabled={sinCambios}>
          {puesto ? 'Guardar' : 'Agregar puesto'}
        </button>
        {puesto && !puesto.es_director && (
          <button type="button" className="btn pequeno secundario" onClick={() => borrar(puesto)}>
            Borrar
          </button>
        )}
      </span>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </form>
  )
}

export default function Puestos() {
  const { datos, error, recargar } = useDatos<Puesto[]>(
    '/gestion/puestos/',
    'No se pudieron cargar los puestos.',
  )
  return (
    <>
      <div className="encabezado-seccion">
        <h1>Puestos y firmas</h1>
      </div>
      <p className="ayuda">
        El puesto y el nombre salen al pie de los documentos que se emitan después (los ya emitidos
        no cambian). Quién firma cada documento se elige en Tipos de documento → Configurar; si no
        se elige otro, firma el Director.
      </p>
      {error && <p className="error">{error}</p>}
      {datos && (
        <>
          {datos.map((p) => (
            // La clave incluye los valores: lo guardado vuelve a llenar el renglón.
            <FormPuesto key={`${p.id}|${p.cargo}|${p.nombre}`} puesto={p} onCambio={recargar} />
          ))}
          <h3>Otro puesto</h3>
          <FormPuesto onCambio={recargar} />
        </>
      )}
    </>
  )
}

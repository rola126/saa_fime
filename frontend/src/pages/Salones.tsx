import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import type { Salon } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, Casilla, MarcoDeFormulario } from '../components/administracion/Formulario'
import { TIPOS_DE_SALON } from './tiposDeSalon'

/** Dónde se dan las clases. */
export default function Salones() {
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const arma = perfil?.es_admin || perfil?.permisos?.arma_horarios === true
  const [editando, setEditando] = useState<Salon | 'nuevo' | null>(null)
  const { datos, error, recargar } = useDatos<Salon[]>(
    '/horarios/salones/',
    'No se pudieron cargar los salones.',
  )
  return (
    <>
      <div className="encabezado-seccion">
        <h1>Salones</h1>
        {arma && (
          <button className="btn" onClick={() => setEditando('nuevo')}>
            Agregar salón
          </button>
        )}
      </div>
      <p className="ayuda">
        Aulas, laboratorios y salas de cómputo donde se dan las clases del{' '}
        <Link to="/horario">horario</Link>.
      </p>
      {error && <p className="error">{error}</p>}
      {Object.entries(TIPOS_DE_SALON).map(([tipo, nombre]) => {
        const suyos = datos?.filter((s) => s.tipo === tipo) ?? []
        return (
          suyos.length > 0 && (
            <section key={tipo}>
              <h2>{nombre}</h2>
              <ul className="derivaciones">
                {suyos.map((s) => (
                  <li key={s.id}>
                    {arma ? (
                      <button className="como-enlace" onClick={() => setEditando(s)}>
                        {s.nombre}
                      </button>
                    ) : (
                      <strong>{s.nombre}</strong>
                    )}
                    <span>
                      {!s.activo && <span className="etiqueta beca">Ya no se usa</span>}
                      {s.lugares && `${s.lugares} lugares`}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          )
        )
      })}
      {datos?.length === 0 && <p className="vacio">Todavía no hay salones.</p>}
      {editando && (
        <FormSalon
          key={editando === 'nuevo' ? 'nuevo' : editando.id}
          salon={editando === 'nuevo' ? null : editando}
          onGuardado={(aviso) => {
            setEditando(null)
            avisar(aviso)
            recargar()
          }}
          onCancelar={() => setEditando(null)}
        />
      )}
    </>
  )
}

interface FormSalonProps {
  salon: Salon | null
  onGuardado: (aviso: string) => void
  onCancelar: () => void
}

function FormSalon({ salon, onGuardado, onCancelar }: FormSalonProps) {
  const [nombre, setNombre] = useState(salon?.nombre ?? '')
  const [tipo, setTipo] = useState<string>(salon?.tipo ?? 'aula')
  const [lugares, setLugares] = useState(String(salon?.lugares ?? ''))
  const [activo, setActivo] = useState(salon?.activo ?? true)
  const [errores, setErrores] = useState<ErroresDeFormulario>({ general: '', campos: {} })
  const [guardando, setGuardando] = useState(false)

  async function hacer(accion: () => Promise<unknown>, aviso: string) {
    setGuardando(true)
    try {
      await accion()
      onGuardado(aviso)
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  const cuerpo = { nombre, tipo, lugares: lugares ? Number(lugares) : null, activo }
  return (
    <MarcoDeFormulario
      titulo={salon ? `Editar ${salon.nombre}` : 'Agregar salón'}
      onSubmit={() =>
        void hacer(
          () =>
            salon
              ? api.patch(`/horarios/salones/${salon.id}/`, cuerpo)
              : api.post('/horarios/salones/', cuerpo),
          `Se guardó «${nombre.trim()}».`,
        )
      }
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general}
    >
      <Campo etiqueta="Nombre" error={errores.campos.nombre}>
        <input
          value={nombre}
          maxLength={60}
          placeholder="Ej. Aula 1"
          autoComplete="off"
          onChange={(e) => setNombre(e.target.value)}
          required
        />
      </Campo>
      <Campo etiqueta="Qué es" error={errores.campos.tipo}>
        <select value={tipo} onChange={(e) => setTipo(e.target.value)}>
          <option value="aula">Aula</option>
          <option value="laboratorio">Laboratorio</option>
          <option value="computo">Sala de cómputo</option>
        </select>
      </Campo>
      <Campo etiqueta="Cuántos lugares tiene (opcional)" error={errores.campos.lugares}>
        <input
          type="number"
          min={1}
          max={1000}
          value={lugares}
          onChange={(e) => setLugares(e.target.value)}
        />
      </Campo>
      {salon && (
        <>
          <Casilla
            etiqueta="Se usa"
            ayuda="Sin marcar, ya no sale al armar un horario; lo que ya tenía se conserva."
            marcada={activo}
            onCambio={setActivo}
          />
          <button
            type="button"
            className="btn pequeno secundario"
            disabled={guardando}
            onClick={() =>
              void hacer(
                () => api.delete(`/horarios/salones/${salon.id}/`),
                `Se quitó «${salon.nombre}».`,
              )
            }
          >
            Quitar el salón
          </button>
        </>
      )}
    </MarcoDeFormulario>
  )
}

import { Link, useParams } from 'react-router-dom'
import { api } from '../api/client'
import type { DocenciaConOpciones } from '../api/types'
import { useDatos } from '../api/useDatos'
import EnlaceSiEntra from '../components/EnlaceSiEntra'
import { useAuth } from '../auth/AuthContext'
import HorasDelDocente from '../components/HorasDelDocente'
import { useAvisar } from '../components/administracion/contextoAvisos'

/** Lo que hace falta de un docente para armar el horario. */
export default function Docente() {
  const { id } = useParams()
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const arma = perfil?.es_admin || perfil?.permisos?.coordina_docentes === true
  const { datos, error } = useDatos<DocenciaConOpciones>(
    `/docentes/${id}/`,
    'No se encontró a este docente.',
  )
  return (
    <>
      <h1>{datos?.nombre ?? 'Docente'}</h1>
      <p className="ayuda">
        <Link to="/docentes">Todos los docentes</Link>. Con esto el sistema{' '}
        <EnlaceSiEntra modulo="horarios" to="/armar">
          arma el horario
        </EnlaceSiEntra>
        : respeta las horas en que no puede y busca lo que prefiere, si se puede. Quién da cada
        materia se dice en{' '}
        <EnlaceSiEntra modulo="horarios" to="/grupos">
          Grupos
        </EnlaceSiEntra>
        .
      </p>
      {error && <p className="error">{error}</p>}
      {datos && (
        // Quien solo mira ve lo mismo, sin poder tocarlo.
        <fieldset className="solo-marco" disabled={!arma}>
          <HorasDelDocente
            key={datos.id}
            docencia={datos}
            opciones={datos.opciones}
            onGuardar={async (cuerpo) => {
              await api.patch(`/docentes/${id}/`, cuerpo)
              avisar(`Se guardó lo de ${datos.nombre}.`)
            }}
          />
        </fieldset>
      )}
    </>
  )
}

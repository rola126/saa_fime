import { useState } from 'react'
import { api } from '../api/client'
import { erroresDeFormulario } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { MOTIVOS } from '../utils/asistencia'
import { Campo, MarcoDeFormulario } from './administracion/Formulario'

interface Props {
  fecha: string
  /** A quién se le pone; sin esto, es la de quien la pide. */
  docente?: { id: number; nombre: string }
  onGuardada: () => void
  onCancelar: () => void
}

/** Qué días y por qué: la pide un docente, o se la pone quien lleva la asistencia. */
export default function FormJustificacion({ fecha, docente, onGuardada, onCancelar }: Props) {
  const [desde, setDesde] = useState(fecha)
  const [hasta, setHasta] = useState(fecha)
  const [motivo, setMotivo] = useState('')
  const [nota, setNota] = useState('')
  const [errores, setErrores] = useState<ErroresDeFormulario>({ general: '', campos: {} })
  const [guardando, setGuardando] = useState(false)

  async function guardar() {
    setGuardando(true)
    try {
      await api.post(docente ? '/docentes/justificaciones/' : '/docentes/mio/justificaciones/', {
        desde,
        hasta,
        motivo,
        nota,
        ...(docente && { docente: docente.id }),
      })
      onGuardada()
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={docente ? `Justificar a ${docente.nombre}` : 'Justificar'}
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general}
      boton={docente ? 'Justificar' : 'Mandar a revisión'}
    >
      <Campo etiqueta="Desde" error={errores.campos.desde}>
        <input
          type="date"
          value={desde}
          required
          onChange={(e) => {
            setDesde(e.target.value)
            if (hasta < e.target.value) setHasta(e.target.value)
          }}
        />
      </Campo>
      <Campo
        etiqueta="Hasta"
        ayuda="Vale para todas las clases de esos días que queden tarde o sin registro."
        error={errores.campos.hasta}
      >
        <input
          type="date"
          value={hasta}
          min={desde}
          required
          onChange={(e) => setHasta(e.target.value)}
        />
      </Campo>
      <Campo etiqueta="Motivo" error={errores.campos.motivo}>
        <select value={motivo} required onChange={(e) => setMotivo(e.target.value)}>
          <option value="">Elige uno</option>
          {Object.entries(MOTIVOS).map(([clave, texto]) => (
            <option key={clave} value={clave}>
              {texto}
            </option>
          ))}
        </select>
      </Campo>
      <Campo
        etiqueta={motivo === 'otro' ? 'Cuál' : 'Algo más (si hace falta)'}
        ayuda="No escribas datos de salud: con «Permiso» basta."
        error={errores.campos.nota}
      >
        <textarea
          value={nota}
          maxLength={300}
          rows={3}
          required={motivo === 'otro'}
          onChange={(e) => setNota(e.target.value)}
        />
      </Campo>
    </MarcoDeFormulario>
  )
}

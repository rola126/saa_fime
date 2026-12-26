import { useState } from 'react'
import { api } from '../../api/client'
import { erroresDeFormulario, primerMensaje } from '../../api/errores'
import type { ErroresDeFormulario } from '../../api/errores'
import { TIPO_PERSONA } from '../../api/types'
import type { Concepto, TipoPersona } from '../../api/types'
import { useDatos } from '../../api/useDatos'
import { useAvisar } from '../../components/administracion/contextoAvisos'
import { Campo, Casilla, MarcoDeFormulario } from '../../components/administracion/Formulario'
import Interruptor from '../../components/administracion/Interruptor'
import { pesos } from '../../utils/pesos'

/** Lo que se cobra y cuánto cuesta. Lo que ya no se cobra se apaga, no se borra. */
export default function Conceptos() {
  const avisar = useAvisar()
  const { datos, error, recargar } = useDatos<Concepto[]>(
    '/pagos/conceptos/',
    'No se pudieron cargar los conceptos.',
  )
  const [editando, setEditando] = useState<Concepto | 'nuevo' | null>(null)

  async function cambiar(c: Concepto, activo: boolean) {
    try {
      await api.patch(`/pagos/conceptos/${c.id}/`, { activo })
      avisar(activo ? `Ya se cobra ${c.nombre}.` : `Ya no se cobra ${c.nombre}.`)
      recargar()
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Conceptos y precios</h1>
        <button className="btn" onClick={() => setEditando('nuevo')}>
          Nuevo concepto
        </button>
      </div>
      <p className="ayuda">
        Lo que se puede cobrar con una ficha: trámites, cursos y servicios, y a quién. Un precio
        nuevo vale para las fichas que se hagan desde ahora; las ya entregadas conservan el suyo.
      </p>
      {error && <p className="error">{error}</p>}
      <ul className="filas">
        {datos?.map((c) => (
          <li key={c.id} className={c.activo ? 'fila' : 'fila apagada'}>
            <div className="fila-datos">
              <strong>{c.nombre}</strong>
              <div className="ayuda">
                {pesos(c.precio)}. Clave {c.clave}
                {c.es_inscripcion && '. Vence a los 5 días hábiles'}
                {`. Para ${c.para.map((t) => `${t}s`).join(', ')}`}
                {c.en_linea && '. Se ve en línea'}
              </div>
            </div>
            <button
              className="btn pequeno secundario"
              aria-label={`Editar ${c.nombre}`}
              onClick={() => setEditando(c)}
            >
              Editar
            </button>
            <span className="fila-interruptor">
              <Interruptor
                activo={c.activo}
                etiqueta={`Cobrar ${c.nombre}`}
                onCambio={(activo) => void cambiar(c, activo)}
              />
              <span className="ayuda">{c.activo ? 'Se cobra' : 'Apagado'}</span>
            </span>
          </li>
        ))}
      </ul>
      {datos?.length === 0 && (
        <p className="vacio">Todavía no hay conceptos. Agrega el primero para hacer fichas.</p>
      )}
      {editando && (
        <FormConcepto
          concepto={editando === 'nuevo' ? null : editando}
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

interface FormConceptoProps {
  concepto: Concepto | null
  onGuardado: (nombre: string) => void
  onCancelar: () => void
}

function FormConcepto({ concepto, onGuardado, onCancelar }: FormConceptoProps) {
  const [datos, setDatos] = useState({
    clave: String(concepto?.clave ?? ''),
    nombre: concepto?.nombre ?? '',
    precio: concepto?.precio ?? '',
    es_inscripcion: concepto?.es_inscripcion ?? false,
    en_linea: concepto?.en_linea ?? false,
    para: concepto?.para ?? (['alumno'] as TipoPersona[]),
  })
  const [errores, setErrores] = useState<ErroresDeFormulario>({ general: '', campos: {} })
  const [guardando, setGuardando] = useState(false)
  const poner = (cambio: Partial<typeof datos>) => setDatos({ ...datos, ...cambio })

  async function guardar() {
    setGuardando(true)
    try {
      if (concepto) await api.patch(`/pagos/conceptos/${concepto.id}/`, datos)
      else await api.post('/pagos/conceptos/', datos)
      onGuardado(datos.nombre.trim())
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={concepto ? `Editar ${concepto.nombre}` : 'Nuevo concepto'}
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general}
    >
      <Campo etiqueta="Nombre" error={errores.campos.nombre}>
        <input
          value={datos.nombre}
          maxLength={120}
          placeholder="Ej. Constancia de estudios"
          onChange={(e) => poner({ nombre: e.target.value })}
          required
        />
      </Campo>
      <Campo etiqueta="Precio" error={errores.campos.precio}>
        <input
          type="number"
          min="1"
          max="999999.99"
          step="0.01"
          value={datos.precio}
          onChange={(e) => poner({ precio: e.target.value })}
          required
        />
      </Campo>
      <Campo
        etiqueta="Clave (del 1 al 99)"
        ayuda="Va dentro del número de ficha y ya no se cambia."
        error={errores.campos.clave}
      >
        <input
          type="number"
          min="1"
          max="99"
          value={datos.clave}
          disabled={concepto !== null}
          onChange={(e) => poner({ clave: e.target.value })}
          required
        />
      </Campo>
      <fieldset className="campo">
        <legend>A quién se le cobra</legend>
        {(Object.keys(TIPO_PERSONA) as TipoPersona[]).map((tipo) => (
          <Casilla
            key={tipo}
            etiqueta={`${TIPO_PERSONA[tipo]}s`}
            marcada={datos.para.includes(tipo)}
            onCambio={(si) =>
              poner({ para: si ? [...datos.para, tipo] : datos.para.filter((t) => t !== tipo) })
            }
          />
        ))}
        <span className="ayuda">
          Si el precio cambia según quién paga, agrega uno para cada quien.
        </span>
        {errores.campos.para && (
          <span className="error" role="alert">
            {errores.campos.para}
          </span>
        )}
      </fieldset>
      <Casilla
        etiqueta="Se ve en la página de alumnos y externos"
        ayuda="Con su precio, y solo a quien marcaste arriba. Necesita encendido «Solicitudes en línea»."
        marcada={datos.en_linea}
        onCambio={(en_linea) => poner({ en_linea })}
      />
      <Casilla
        etiqueta="Es inscripción"
        ayuda="Su ficha vence a los 5 días hábiles. Las demás, a las 72 horas."
        marcada={datos.es_inscripcion}
        onCambio={(es_inscripcion) => poner({ es_inscripcion })}
      />
    </MarcoDeFormulario>
  )
}

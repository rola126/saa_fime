import { useState } from 'react'
import { api } from '../../api/client'
import { erroresDeFormulario } from '../../api/errores'
import type { ErroresDeFormulario } from '../../api/errores'
import { ETIQUETA_TIPO_CAMPO } from '../../api/types'
import type { CampoGestion, TipoCampo, TipoGestion } from '../../api/types'
import { Campo, Casilla } from '../../components/administracion/Formulario'
import { claveDesdeEtiqueta } from '../../utils/texto'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }

interface Props {
  tipo: TipoGestion
  /** El campo que se edita; `null` para uno nuevo. */
  campo: CampoGestion | null
  onGuardado: (campo: CampoGestion) => void
  onCancelar: () => void
}

/** Alta o edición de un campo que se captura al emitir el documento. */
export default function FormCampo({ tipo, campo, onGuardado, onCancelar }: Props) {
  const [etiqueta, setEtiqueta] = useState(campo?.etiqueta ?? '')
  const [clave, setClave] = useState(campo?.clave ?? '')
  const [clavePropia, setClavePropia] = useState(false)
  const [tipoDato, setTipoDato] = useState<TipoCampo>(campo?.tipo ?? 'texto')
  const [opciones, setOpciones] = useState(campo?.opciones ?? '')
  const [inicial, setInicial] = useState(campo?.valor_inicial ?? '')
  const [requerido, setRequerido] = useState(campo?.requerido ?? true)
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)

  const tipoFijo = campo !== null && tipo.documentos > 0

  function escribirEtiqueta(texto: string) {
    setEtiqueta(texto)
    if (!campo && !clavePropia) setClave(claveDesdeEtiqueta(texto))
  }

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    const datos = {
      etiqueta: etiqueta.trim(),
      tipo: tipoDato,
      opciones: tipoDato === 'eleccion' ? opciones : '',
      requerido,
      valor_inicial: inicial.trim(),
    }
    try {
      onGuardado(
        campo
          ? await api.patch<CampoGestion>(`/gestion/campos/${campo.id}/`, datos)
          : await api.post<CampoGestion>('/gestion/campos/', {
              ...datos,
              tipo_documento: tipo.id,
              clave: clave.trim(),
            }),
      )
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  const error = errores.campos
  return (
    <form
      className="campo-form"
      aria-label={campo ? `Editar el campo ${campo.etiqueta}` : 'Nuevo campo'}
      onSubmit={(e) => {
        e.preventDefault()
        void guardar()
      }}
    >
      <h5>{campo ? `Editar «${campo.etiqueta}»` : 'Nuevo campo'}</h5>
      <div className="edicion-campos">
        <Campo
          etiqueta="Etiqueta"
          error={error.etiqueta}
          ayuda="Lo que ve la secretaria al emitir."
        >
          <input value={etiqueta} onChange={(e) => escribirEtiqueta(e.target.value)} required />
        </Campo>
        <Campo
          etiqueta="Clave"
          error={error.clave}
          ayuda={
            campo
              ? 'La clave no se puede cambiar: el texto y los documentos ya emitidos la usan.'
              : `Así se escribe en el texto: {${clave || 'clave'}}. Minúsculas, números y guion bajo.`
          }
        >
          <input
            value={clave}
            maxLength={40}
            disabled={campo !== null}
            onChange={(e) => {
              setClavePropia(true)
              setClave(e.target.value)
            }}
            required
          />
        </Campo>
        <Campo
          etiqueta="Tipo de dato"
          error={error.tipo}
          ayuda={
            tipoFijo ? 'No se puede cambiar: ya hay documentos emitidos con este campo.' : undefined
          }
        >
          <select
            value={tipoDato}
            disabled={tipoFijo}
            onChange={(e) => setTipoDato(e.target.value as TipoCampo)}
          >
            {Object.entries(ETIQUETA_TIPO_CAMPO).map(([valor, texto]) => (
              <option key={valor} value={valor}>
                {texto}
              </option>
            ))}
          </select>
        </Campo>
        {tipoDato === 'eleccion' && (
          <Campo
            etiqueta="Opciones"
            error={error.opciones}
            ayuda="Una opción por línea (mínimo dos)."
          >
            <textarea rows={4} value={opciones} onChange={(e) => setOpciones(e.target.value)} />
          </Campo>
        )}
        <Campo
          etiqueta="Valor inicial"
          error={error.valor_inicial}
          ayuda="Opcional: texto que ya aparece escrito al emitir."
        >
          <input value={inicial} onChange={(e) => setInicial(e.target.value)} />
        </Campo>
        <Casilla
          etiqueta="Obligatorio"
          marcada={requerido}
          onCambio={setRequerido}
          error={error.requerido}
          ayuda="Si no es obligatorio, la secretaria puede dejarlo vacío."
        />
      </div>
      {errores.general && (
        <p className="error" role="alert">
          {errores.general}
        </p>
      )}
      <div className="acciones">
        <button className="btn" type="submit" disabled={guardando}>
          {guardando ? 'Guardando…' : 'Guardar campo'}
        </button>
        <button className="btn secundario" type="button" onClick={onCancelar}>
          Cancelar
        </button>
      </div>
    </form>
  )
}

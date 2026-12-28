import { useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../../api/client'
import { erroresDeFormulario } from '../../api/errores'
import type { ErroresDeFormulario } from '../../api/errores'
import { useDatos } from '../../api/useDatos'
import { useAvisar } from '../../components/administracion/contextoAvisos'
import { Campo } from '../../components/administracion/Formulario'
import { conHora } from '../../utils/fecha'

interface Cuenta {
  beneficiario: string
  numero: string
  clabe: string
  /** Está completa: ya se pueden imprimir fichas. */
  lista: boolean
  puesta: string | null
  puesta_por: string | null
}

const RUTA = '/pagos/cuenta-de-banco/'

function FormCuenta({ cuenta, onGuardada }: { cuenta: Cuenta; onGuardada: () => void }) {
  const avisar = useAvisar()
  const [beneficiario, setBeneficiario] = useState(cuenta.beneficiario)
  const [numero, setNumero] = useState(cuenta.numero)
  const [clabe, setClabe] = useState(cuenta.clabe)
  const [codigo, setCodigo] = useState('')
  const [errores, setErrores] = useState<ErroresDeFormulario>({ general: '', campos: {} })
  const [guardando, setGuardando] = useState(false)
  const sinCambios =
    beneficiario === cuenta.beneficiario && numero === cuenta.numero && clabe === cuenta.clabe

  async function guardar(e: FormEvent) {
    e.preventDefault()
    setGuardando(true)
    try {
      await api.post(RUTA, { beneficiario, numero, clabe, codigo })
      avisar('Se guardó. Sale en las fichas que se impriman desde ahora.')
      onGuardada()
    } catch (err) {
      setErrores(erroresDeFormulario(err))
      setGuardando(false)
    }
  }

  return (
    <form className="edicion" aria-label="Cuenta de banco" onSubmit={(e) => void guardar(e)}>
      <div className="edicion-campos">
        <Campo etiqueta="A nombre de quién está" error={errores.campos.beneficiario}>
          <input
            value={beneficiario}
            maxLength={120}
            autoComplete="off"
            required
            onChange={(e) => setBeneficiario(e.target.value)}
          />
        </Campo>
        <Campo etiqueta="Número de cuenta (Banorte)" error={errores.campos.numero}>
          <input
            value={numero}
            maxLength={40}
            inputMode="numeric"
            autoComplete="off"
            required
            onChange={(e) => setNumero(e.target.value)}
          />
        </Campo>
        <Campo etiqueta="CLABE" ayuda="Son 18 dígitos." error={errores.campos.clabe}>
          <input
            value={clabe}
            maxLength={40}
            inputMode="numeric"
            autoComplete="off"
            required
            onChange={(e) => setClabe(e.target.value)}
          />
        </Campo>
        <Campo
          etiqueta="Código de 6 dígitos de tu app"
          ayuda="El de la app con la que entras. Si lo acabas de usar para entrar, espera el siguiente."
          error={errores.campos.codigo}
        >
          <input
            value={codigo}
            maxLength={10}
            inputMode="numeric"
            autoComplete="one-time-code"
            required
            onChange={(e) => setCodigo(e.target.value)}
          />
        </Campo>
      </div>
      {errores.general && (
        <p className="error" role="alert">
          {errores.general}
        </p>
      )}
      <div className="acciones">
        <button className="btn" disabled={guardando || sinCambios}>
          {guardando ? 'Guardando…' : 'Guardar'}
        </button>
      </div>
    </form>
  )
}

/** La cuenta a la que pagan los alumnos. Solo la cambia el administrador, con su código. */
export default function CuentaDeBanco() {
  const { datos, error, recargar } = useDatos<Cuenta>(RUTA, 'No se pudo cargar la cuenta de banco.')
  return (
    <>
      <h1>Cuenta de banco</h1>
      <p className="ayuda">
        A esta cuenta pagan los alumnos: sale en cada ficha y en la página donde avisan su pago.
        Solo la cambia el administrador, y la anterior queda en la bitácora.
      </p>
      {error && <p className="error">{error}</p>}
      {datos && (
        <>
          {!datos.lista && (
            <p className="aviso alerta">
              Falta la cuenta, o tiene un dato mal. Mientras tanto no se puede imprimir ninguna
              ficha.
            </p>
          )}
          {datos.puesta && (
            <p>
              La puso <strong>{datos.puesta_por}</strong> el {conHora(datos.puesta)}
            </p>
          )}
          {/* La clave cambia al guardar: se vuelve a llenar con lo guardado y sin el código. */}
          <FormCuenta key={datos.puesta} cuenta={datos} onGuardada={recargar} />
        </>
      )}
    </>
  )
}

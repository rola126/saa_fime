import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import type { DocumentoDeFicha, FichaDePago } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import { usa } from '../modulos'
import { conHora } from '../utils/fecha'
import { contados } from '../utils/texto'
import { Campo } from './administracion/Formulario'

/** Con la hora: puede haber dos iguales del mismo día. */
const nombreCon = (d: DocumentoDeFicha) =>
  `${d.nombre} del ${new Date(d.fecha).toLocaleString('es-MX', { dateStyle: 'medium', timeStyle: 'short' })}`

interface Props {
  ficha: FichaDePago
  /** Cambió el documento: se vuelve a pedir la ficha. */
  onCambio: () => void
}

/** Qué se entrega con la ficha: lo hace la secretaria en Trámites y el pago lo libera. */
export default function DocumentoDePago({ ficha, onCambio }: Props) {
  const { perfil } = useAuth()
  const base = `/pagos/fichas/${ficha.id}/documento/`
  const actual = ficha.documento
  const falta = !ficha.entregada && (!actual || actual.cancelado)
  const debe = ficha.por_entregar.length > 0
  // Un documento de Trámites siempre es de alguien con matrícula.
  const loHace = debe && !ficha.tercero && usa(perfil, 'tramites')
  const posibles = useDatos<DocumentoDeFicha[]>(
    falta ? base : null,
    'No se pudieron cargar los documentos del alumno.',
  )
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [anotando, setAnotando] = useState(false)
  const [nota, setNota] = useState('')

  async function mandar(ruta: string, datos: object) {
    setOcupado(true)
    setError('')
    try {
      await api.post(ruta, datos)
      setAnotando(false)
      onCambio()
    } catch (e) {
      setError(primerMensaje(e))
    } finally {
      setOcupado(false)
    }
  }
  const elegir = (documento: string | null) => mandar(base, { documento })
  const entregar = (entregada: boolean) =>
    mandar(`/pagos/fichas/${ficha.id}/entregar/`, { entregada, nota: entregada ? nota : '' })

  return (
    <section className="documento-pago" aria-labelledby="titulo-documento">
      <strong id="titulo-documento">Lo que se entrega</strong>
      {debe && (
        <p>
          <span className="etiqueta beca">Falta entregar</span> {contados(ficha.por_entregar)}
        </p>
      )}
      {ficha.entregada && (
        <>
          <p>Ya se le entregó.{ficha.nota_de_entrega && ` ${ficha.nota_de_entrega}`}</p>
          <p className="ayuda">
            Lo anotó {ficha.entregada_por}, {conHora(ficha.entregada)}
          </p>
        </>
      )}
      {actual && (
        <p>
          {nombreCon(actual)}
          {actual.folio && `, ${actual.folio}`}
          {actual.cancelado && '. Está cancelado: elige el que lo reemplaza.'}
        </p>
      )}
      {actual && !actual.cancelado && (
        <p className="ayuda">
          {ficha.situacion === 'pagada'
            ? 'Ya se liberó: el alumno lo descarga con el código de su ficha.'
            : 'Se libera solo al validar el pago, y el alumno lo descarga con el código de su ficha.'}
        </p>
      )}
      {falta && !loHace && !ficha.tercero && posibles.datos?.length === 0 && (
        <p className="ayuda">
          Si es una constancia, primero hazla en Trámites como «No pagado» y aparecerá aquí.
        </p>
      )}
      <div className="acciones">
        {falta
          ? posibles.datos?.map((d) => (
              <button
                key={d.codigo}
                className="btn secundario"
                disabled={ocupado}
                onClick={() => void elegir(d.codigo)}
              >
                Entregar {nombreCon(d)}
              </button>
            ))
          : actual &&
            ficha.situacion !== 'pagada' && (
              <button
                className="btn pequeno secundario"
                disabled={ocupado}
                onClick={() => void elegir(null)}
              >
                Quitar el documento
              </button>
            )}
        {loHace && (
          <Link className="btn" to={`/emitir?ficha=${ficha.id}`}>
            Hacer el documento
          </Link>
        )}
        {debe && !anotando && (
          <button className="btn secundario" onClick={() => setAnotando(true)}>
            Ya se le entregó
          </button>
        )}
        {ficha.entregada && (
          <button
            className="btn pequeno secundario"
            disabled={ocupado}
            onClick={() => void entregar(false)}
          >
            Todavía no se le entrega
          </button>
        )}
      </div>
      {debe && anotando && (
        <form
          className="edicion edicion-campos"
          aria-label="Anotar la entrega"
          onSubmit={(e) => {
            e.preventDefault()
            void entregar(true)
          }}
        >
          <Campo
            etiqueta="¿Qué se le dio y a quién? (opcional)"
            ayuda="Solo si no se hizo aquí, en Trámites: ese se anota solo."
          >
            <input
              value={nota}
              maxLength={300}
              onChange={(e) => setNota(e.target.value)}
              autoFocus
            />
          </Campo>
          <div className="acciones">
            <button className="btn" disabled={ocupado}>
              Anotar la entrega
            </button>
            <button type="button" className="btn secundario" onClick={() => setAnotando(false)}>
              Cancelar
            </button>
          </div>
        </form>
      )}
      {(error || posibles.error) && (
        <p className="error" role="alert">
          {error || posibles.error}
        </p>
      )}
    </section>
  )
}

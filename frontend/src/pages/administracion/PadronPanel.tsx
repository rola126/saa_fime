import { useState } from 'react'
import type { ChangeEvent } from 'react'
import { api } from '../../api/client'
import { listaDeErrores, primerMensaje } from '../../api/errores'
import type { CargaPadron, EstrategiaBajas, VistaPreviaPadron } from '../../api/types'
import Panel from '../../components/administracion/Panel'

const OPCIONES: { clave: EstrategiaBajas; texto: string; ayuda: string }[] = [
  {
    clave: 'despues',
    texto: 'Dejarlos por clasificar',
    ayuda: 'Después marcas quién es egresado y quién se dio de baja. Lo más seguro.',
  },
  {
    clave: 'semestre',
    texto: 'Según su último semestre',
    ayuda: 'De 9.º semestre en adelante, egresados; el resto, bajas. Es una suposición.',
  },
  {
    clave: 'egresados',
    texto: 'Todos son egresados',
    ayuda: 'Por ejemplo, al cierre de un ciclo.',
  },
  { clave: 'bajas', texto: 'Todos son bajas', ayuda: '' },
]

interface Props {
  onCargado: (carga: CargaPadron) => void
  onCerrar: () => void
}

/** Sube el padrón de estudiantes, muestra qué cambiaría y, al confirmar, lo carga. */
export default function PadronPanel({ onCargado, onCerrar }: Props) {
  const [archivo, setArchivo] = useState<File | null>(null)
  const [vista, setVista] = useState<VistaPreviaPadron | null>(null)
  const [alIrse, setAlIrse] = useState<EstrategiaBajas>('despues')
  const [confirmado, setConfirmado] = useState(false)
  // Matrículas de inactivos que reaparecen y que sí se vuelven a activar (por omisión, ninguna).
  const [reactivar, setReactivar] = useState<Set<string>>(new Set())
  const [errores, setErrores] = useState<string[]>([])
  const [trabajando, setTrabajando] = useState(false)

  function elegir(e: ChangeEvent<HTMLInputElement>) {
    setArchivo(e.target.files?.[0] ?? null)
    setVista(null) // otro archivo: hay que revisarlo de nuevo
    setConfirmado(false)
    setReactivar(new Set())
    setErrores([])
  }

  async function revisar() {
    if (!archivo) return
    setTrabajando(true)
    setErrores([])
    setReactivar(new Set())
    try {
      const formulario = new FormData()
      formulario.append('archivo', archivo)
      setVista(
        await api.postForm<VistaPreviaPadron>('/gestion/alumnos/padron-vista-previa/', formulario),
      )
    } catch (e) {
      setVista(null)
      setErrores(listaDeErrores(e, 'archivo'))
    } finally {
      setTrabajando(false)
    }
  }

  async function cargar() {
    if (!archivo || !vista) return
    setTrabajando(true)
    setErrores([])
    try {
      const formulario = new FormData()
      formulario.append('archivo', archivo)
      formulario.append('al_irse', alIrse)
      formulario.append('confirmar_bajas', confirmado ? 'true' : 'false')
      for (const matricula of reactivar) formulario.append('reactivar', matricula)
      onCargado(await api.postForm<CargaPadron>('/gestion/alumnos/padron-importar/', formulario))
    } catch (e) {
      setErrores([primerMensaje(e)])
      setTrabajando(false)
    }
  }

  function marcar(matricula: string, si: boolean) {
    setReactivar((antes) => {
      const ahora = new Set(antes)
      if (si) ahora.add(matricula)
      else ahora.delete(matricula)
      return ahora
    })
  }

  const destino = vista?.al_irse[alIrse]
  const puedeCargar =
    vista !== null && !trabajando && (!vista.requiere_confirmar_bajas || confirmado)

  return (
    <Panel titulo="Actualizar el padrón de estudiantes" onCerrar={onCerrar} ancho>
      <p className="ayuda">
        Sube el <strong>«Padrón de Estudiantes»</strong> completo, tal como lo exporta el sistema
        (.xls o .xlsx). La matrícula es la llave: quien ya está se actualiza, quien es nuevo se
        agrega, nadie se duplica y quien ya no aparece pasa a inactivo (no se borra). Antes de
        guardar verás qué cambiaría.
      </p>

      <div className="campo">
        <label>
          Archivo del padrón
          <input type="file" accept=".xls,.xlsx" onChange={elegir} />
        </label>
      </div>
      <div className="acciones">
        <button
          type="button"
          className="btn"
          disabled={!archivo || trabajando}
          onClick={() => void revisar()}
        >
          {trabajando && !vista ? 'Revisando…' : 'Revisar archivo'}
        </button>
      </div>

      {errores.length > 0 && (
        <ul className="errores-texto" role="alert">
          {errores.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      )}

      {vista && (
        <section aria-label="Qué cambiaría">
          <h4>
            {vista.archivo}
            {vista.ciclo && ` · ciclo ${vista.ciclo}`}
            {vista.fecha && ` · ${vista.fecha}`}
          </h4>
          <p className="ayuda">
            {vista.total} alumnos en el archivo
            {vista.por_estatus.length > 0 &&
              ': ' + vista.por_estatus.map((e) => `${e.etiqueta} ${e.total}`).join(' · ')}
            . {vista.sin_correo} sin correo.
          </p>

          <ul className="cifras">
            <li>
              <strong>{vista.nuevos}</strong> nuevos
            </li>
            <li>
              <strong>{vista.cambian}</strong> cambian
            </li>
            <li>
              <strong>{vista.sin_cambios}</strong> sin cambios
            </li>
            {vista.reaparecen > 0 && (
              <li>
                <strong>{vista.reaparecen}</strong> inactivos reaparecen
              </li>
            )}
            <li>
              <strong>{vista.bajas}</strong> dejan de aparecer
            </li>
          </ul>

          {vista.advertencias.length > 0 && (
            <ul className="avisos-padron" aria-label="Advertencias">
              {vista.advertencias.map((a) => (
                <li key={a}>{a}</li>
              ))}
            </ul>
          )}

          {vista.reaparecen > 0 && (
            <fieldset className="dejan-de-aparecer reaparecen">
              <legend>
                {vista.reaparecen} alumnos que estaban inactivos vuelven a aparecer en este padrón:
                ¿los reactivo?
              </legend>
              <p className="ayuda">
                Si no marcas a nadie, siguen como estaban (egresado, baja o por clasificar); sus
                datos —correo, semestre, estatus— sí se actualizan. Marca solo a quienes deben
                volver a estar activos.
              </p>
              <div className="acciones">
                <button
                  type="button"
                  className="btn secundario"
                  onClick={() => setReactivar(new Set(vista.reaparecidos.map((r) => r.matricula)))}
                >
                  Marcar a todos
                </button>
                <button
                  type="button"
                  className="btn secundario"
                  disabled={reactivar.size === 0}
                  onClick={() => setReactivar(new Set())}
                >
                  Quitar las marcas
                </button>
              </div>
              <ul className="lista-reaparecen">
                {vista.reaparecidos.map((r) => (
                  <li key={r.matricula}>
                    <label className="casilla-linea">
                      <input
                        type="checkbox"
                        checked={reactivar.has(r.matricula)}
                        onChange={(e) => marcar(r.matricula, e.target.checked)}
                      />
                      <span>
                        {r.nombre}{' '}
                        <span className="ayuda">
                          {r.matricula} · {r.estado_etiqueta}
                        </span>
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
              <p aria-live="polite">
                Se reactivarán: <strong>{reactivar.size}</strong> de {vista.reaparecen}.
              </p>
            </fieldset>
          )}

          {vista.bajas > 0 && (
            <fieldset className="dejan-de-aparecer">
              <legend>
                {vista.bajas} alumnos activos ya no aparecen en este padrón: ¿qué hago con ellos?
              </legend>
              <p className="ayuda">
                El archivo no dice si terminaron o se dieron de baja. Quien ya recibió su constancia
                de terminación queda como egresado en cualquier caso, salvo que elijas «Todos son
                bajas».
              </p>
              {OPCIONES.map((o) => (
                <label key={o.clave} className="opcion">
                  <input
                    type="radio"
                    name="al_irse"
                    checked={alIrse === o.clave}
                    onChange={() => setAlIrse(o.clave)}
                  />
                  <span>
                    {o.texto}
                    {o.ayuda && <span className="ayuda"> {o.ayuda}</span>}
                  </span>
                </label>
              ))}
              {destino && (
                <p aria-live="polite">
                  Quedarían: <strong>{destino.egresados}</strong> egresados ·{' '}
                  <strong>{destino.bajas}</strong> bajas · <strong>{destino.por_clasificar}</strong>{' '}
                  por clasificar.
                </p>
              )}
              <details>
                <summary>Ver a quién se refiere</summary>
                <ul>
                  {vista.ejemplos.bajas.map((p) => (
                    <li key={p.matricula}>
                      {p.nombre} <span className="ayuda">{p.matricula}</span>
                    </li>
                  ))}
                  {vista.bajas > vista.ejemplos.bajas.length && (
                    <li className="ayuda">y {vista.bajas - vista.ejemplos.bajas.length} más…</li>
                  )}
                </ul>
              </details>
            </fieldset>
          )}

          {vista.nuevos > 0 && (
            <details>
              <summary>Ejemplos de alumnos nuevos</summary>
              <ul>
                {vista.ejemplos.nuevos.map((p) => (
                  <li key={p.matricula}>
                    {p.nombre} <span className="ayuda">{p.matricula}</span>
                  </li>
                ))}
              </ul>
            </details>
          )}
          {vista.cambian > 0 && (
            <details>
              <summary>Ejemplos de cambios</summary>
              <ul>
                {vista.ejemplos.cambian.map((p) => (
                  <li key={p.matricula}>
                    {p.nombre} <span className="ayuda">{p.cambios.join(' · ')}</span>
                  </li>
                ))}
              </ul>
            </details>
          )}

          {vista.requiere_confirmar_bajas && (
            <label className="casilla-linea alerta-bajas">
              <input
                type="checkbox"
                checked={confirmado}
                onChange={(e) => setConfirmado(e.target.checked)}
              />
              Confirmo que el archivo está completo y que {vista.bajas} de {vista.activos_actuales}{' '}
              alumnos activos dejarán de serlo.
            </label>
          )}

          <div className="acciones">
            <button
              type="button"
              className="btn"
              disabled={!puedeCargar}
              onClick={() => void cargar()}
            >
              {trabajando ? 'Cargando…' : 'Cargar el padrón'}
            </button>
            <button type="button" className="btn secundario" onClick={onCerrar}>
              Cancelar
            </button>
          </div>
        </section>
      )}
    </Panel>
  )
}

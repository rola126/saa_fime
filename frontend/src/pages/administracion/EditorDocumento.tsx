import { useEffect, useRef, useState } from 'react'
import { api } from '../../api/client'
import { listaDeErrores, primerMensaje } from '../../api/errores'
import { abrirVistaPreviaPdf } from '../../api/plantillas'
import { ETIQUETA_TIPO_CAMPO } from '../../api/types'
import type { CampoGestion, TipoGestion, VistaPrevia } from '../../api/types'
import { useAvisar } from '../../components/administracion/contextoAvisos'
import Hoja from '../../components/administracion/Hoja'
import Panel from '../../components/administracion/Panel'
import FormCampo from './FormCampo'

const ESPERA_VISTA_PREVIA_MS = 450

interface Props {
  tipo: TipoGestion
  /** Recibe el documento completo tal como quedó en el servidor. */
  onTipo: (tipo: TipoGestion) => void
  onCerrar: () => void
}

/** Editor del texto de la hoja y de los campos de un documento, con vista previa en vivo. */
export default function EditorDocumento({ tipo, onTipo, onCerrar }: Props) {
  const avisar = useAvisar()
  const area = useRef<HTMLTextAreaElement>(null)
  const [cuerpo, setCuerpo] = useState(tipo.cuerpo)
  const [vista, setVista] = useState<VistaPrevia | null>(null)
  const [errores, setErrores] = useState<string[]>([])
  const [guardando, setGuardando] = useState(false)
  const [errorPdf, setErrorPdf] = useState('')
  const [campo, setCampo] = useState<CampoGestion | 'nuevo' | null>(null)

  const sucio = cuerpo.replace(/\r\n/g, '\n').trim() !== tipo.cuerpo
  // La vista previa también se actualiza cuando cambian los campos (usan datos de muestra).
  const firmaCampos = tipo.campos
    .map((c) => [c.id, c.clave, c.tipo, c.opciones, c.valor_inicial])
    .join('|')

  useEffect(() => {
    let vigente = true // una respuesta tardía no debe pisar a la más reciente
    const espera = setTimeout(() => {
      api
        .post<VistaPrevia>(`/gestion/tipos/${tipo.id}/vista-previa/`, { cuerpo })
        .then((v) => {
          if (!vigente) return
          setVista(v)
          setErrores([])
        })
        .catch((e) => {
          if (vigente) setErrores(listaDeErrores(e, 'cuerpo'))
        })
    }, ESPERA_VISTA_PREVIA_MS)
    return () => {
      vigente = false
      clearTimeout(espera)
    }
  }, [cuerpo, tipo.id, firmaCampos])

  function cerrar() {
    if (!sucio || window.confirm('Hay cambios sin guardar en el texto. ¿Cerrar sin guardarlos?'))
      onCerrar()
  }

  /** Cambia el texto y deja el cursor donde corresponde. */
  function reescribir(antes: string, seleccion: string, despues: string, ini: number, fin: number) {
    const el = area.current
    setCuerpo(cuerpo.slice(0, ini) + antes + seleccion + despues + cuerpo.slice(fin))
    const cursor = ini + antes.length + seleccion.length + despues.length
    setTimeout(() => {
      el?.focus()
      el?.setSelectionRange(cursor, cursor)
    }, 0)
  }

  /** Escribe `texto` donde está el cursor (o en lugar de lo seleccionado). */
  function insertar(texto: string) {
    const el = area.current
    if (el) reescribir(texto, '', '', el.selectionStart, el.selectionEnd)
    else setCuerpo(cuerpo + texto)
  }

  /** Rodea lo seleccionado con una marca: <b>…</b>. */
  function envolver(antes: string, despues: string) {
    const el = area.current
    if (!el) return
    reescribir(
      antes,
      cuerpo.slice(el.selectionStart, el.selectionEnd),
      despues,
      el.selectionStart,
      el.selectionEnd,
    )
  }

  async function guardarTexto() {
    setGuardando(true)
    try {
      const nuevo = await api.patch<TipoGestion>(`/gestion/tipos/${tipo.id}/`, { cuerpo })
      onTipo(nuevo)
      setCuerpo(nuevo.cuerpo)
      avisar('Se guardó el texto. Los documentos que se emitan desde ahora lo usan.')
    } catch (e) {
      setErrores(listaDeErrores(e, 'cuerpo'))
    } finally {
      setGuardando(false)
    }
  }

  async function verPdf() {
    setErrorPdf('')
    try {
      await abrirVistaPreviaPdf(tipo.id, cuerpo)
    } catch (e) {
      setErrorPdf(
        e instanceof Error && !('detalle' in e) ? e.message : listaDeErrores(e, 'cuerpo').join(' '),
      )
    }
  }

  async function refrescar() {
    onTipo(await api.get<TipoGestion>(`/gestion/tipos/${tipo.id}/`))
  }

  /** Corre un cambio de campos y deja la pantalla al día; los rechazos se avisan. */
  async function operar(accion: () => Promise<unknown>, mensaje: string): Promise<boolean> {
    try {
      await accion()
      await refrescar()
      avisar(mensaje)
      return true
    } catch (e) {
      avisar(primerMensaje(e), 'error')
      return false
    }
  }

  function mover(indice: number, delta: -1 | 1) {
    const ids = tipo.campos.map((c) => c.id)
    const destino = indice + delta
    if (destino < 0 || destino >= ids.length) return
    ;[ids[indice], ids[destino]] = [ids[destino], ids[indice]]
    void operar(
      () => api.post(`/gestion/tipos/${tipo.id}/orden-campos/`, { ids }),
      'Se cambió el orden de los campos.',
    )
  }

  function quitar(c: CampoGestion) {
    if (!window.confirm(`¿Quitar el campo «${c.etiqueta}»?`)) return
    void operar(() => api.delete(`/gestion/campos/${c.id}/`), `Se quitó «${c.etiqueta}».`)
  }

  async function campoGuardado(c: CampoGestion, nuevo: boolean) {
    setCampo(null)
    await refrescar()
    avisar(nuevo ? `Se agregó el campo «${c.etiqueta}».` : `Se guardó el campo «${c.etiqueta}».`)
  }

  const delDocumento = tipo.variables.filter((v) => v.campo)
  const delSistema = tipo.variables.filter((v) => !v.campo)

  return (
    <Panel titulo={`Texto y campos: ${tipo.nombre}`} onCerrar={cerrar} ancho>
      <div className="editor-doc">
        <section className="editor-texto" aria-label="Texto de la hoja">
          <h4>Texto de la hoja</h4>
          <p className="ayuda">
            Toca una variable para escribirla donde está el cursor: se reemplaza por el dato de cada
            documento.
          </p>
          {delDocumento.length > 0 && (
            <div className="variables" role="group" aria-label="Campos de este documento">
              {delDocumento.map((v) => (
                <button
                  key={v.clave}
                  type="button"
                  className="chip"
                  title={v.descripcion}
                  onClick={() => insertar(`{${v.clave}}`)}
                >
                  {`{${v.clave}}`}
                </button>
              ))}
            </div>
          )}
          <div className="variables sistema" role="group" aria-label="Datos del sistema">
            {delSistema.map((v) => (
              <button
                key={v.clave}
                type="button"
                className="chip"
                title={v.descripcion}
                onClick={() => insertar(`{${v.clave}}`)}
              >
                {`{${v.clave}}`}
              </button>
            ))}
          </div>
          <div className="formato-texto">
            <button
              type="button"
              className="btn pequeno secundario"
              onClick={() => envolver('<b>', '</b>')}
            >
              Negrita
            </button>
            <button
              type="button"
              className="btn pequeno secundario"
              onClick={() => envolver('<i>', '</i>')}
            >
              Cursiva
            </button>
          </div>
          <textarea
            ref={area}
            className="area-texto"
            aria-label="Texto de la hoja"
            rows={14}
            spellCheck
            value={cuerpo}
            onChange={(e) => setCuerpo(e.target.value)}
          />
          <details className="guia">
            <summary>Cómo se escribe el texto</summary>
            <ul>
              <li>Una línea en blanco separa los párrafos.</li>
              <li>
                <code>&lt;b&gt;negrita&lt;/b&gt;</code>, <code>&lt;i&gt;cursiva&lt;/i&gt;</code> y{' '}
                <code>&lt;u&gt;subrayado&lt;/u&gt;</code>.
              </li>
              <li>
                <code># Título</code>: subtítulo de sección.
              </li>
              <li>
                <code>&gt; NOMBRE</code> y debajo <code>&gt; otra línea</code>: destacado del
                interesado (con su fotografía si el documento la lleva).
              </li>
              <li>
                <code>| Etiqueta | valor |</code>: fila de una ficha de datos.
              </li>
              <li>
                <code>! Etiqueta | valor</code>: dato destacado en grande.
              </li>
              <li>
                <code>[si:campo] texto con {'{campo}'} [/si]</code>: solo sale si ese campo se
                llenó.
              </li>
              <li>
                Para escribir una llave usa <code>{'{{'}</code> y <code>{'}}'}</code>.
              </li>
            </ul>
          </details>
          {errores.length > 0 && (
            <ul className="errores-texto" role="alert">
              {errores.map((e) => (
                <li key={e}>{e}</li>
              ))}
            </ul>
          )}
          {errorPdf && (
            <p className="error" role="alert">
              {errorPdf}
            </p>
          )}
          <div className="acciones">
            <button
              type="button"
              className="btn"
              disabled={!sucio || errores.length > 0 || guardando}
              onClick={() => void guardarTexto()}
            >
              {guardando ? 'Guardando…' : 'Guardar texto'}
            </button>
            <button
              type="button"
              className="btn secundario"
              disabled={!sucio}
              onClick={() => setCuerpo(tipo.cuerpo)}
            >
              Descartar cambios
            </button>
            <button
              type="button"
              className="btn secundario"
              disabled={errores.length > 0}
              onClick={() => void verPdf()}
            >
              Ver PDF de ejemplo
            </button>
          </div>
          <p className="ayuda" aria-live="polite">
            {errores.length > 0
              ? 'Corrige el texto para poder guardarlo.'
              : sucio
                ? 'Hay cambios sin guardar.'
                : 'El texto guardado es el que se usa al emitir.'}
          </p>
        </section>
        <section className="editor-vista" aria-label="Vista previa">
          <h4>Vista previa</h4>
          <p className="ayuda">Con datos de ejemplo; se actualiza mientras escribes.</p>
          {vista ? <Hoja vista={vista} /> : <p className="ayuda">Preparando la vista previa…</p>}
        </section>
      </div>

      <section className="editor-campos" aria-label="Campos que se capturan">
        <div className="encabezado-seccion">
          <h4>Campos que se capturan al emitir</h4>
          {campo === null && (
            <button className="btn pequeno" onClick={() => setCampo('nuevo')}>
              Agregar campo
            </button>
          )}
        </div>
        {campo !== null && (
          <FormCampo
            key={campo === 'nuevo' ? 'nuevo' : campo.id}
            tipo={tipo}
            campo={campo === 'nuevo' ? null : campo}
            onGuardado={(c) => void campoGuardado(c, campo === 'nuevo')}
            onCancelar={() => setCampo(null)}
          />
        )}
        {tipo.campos.length === 0 ? (
          <p className="ayuda">
            Este documento no pide datos extra: solo los del alumno (nombre, matrícula, carrera y
            plan).
          </p>
        ) : (
          <ul className="filas compactas">
            {tipo.campos.map((c, i) => (
              <li key={c.id} className="fila">
                <div className="fila-datos">
                  <strong>{c.etiqueta}</strong>
                  <span className={c.requerido ? 'etiqueta' : 'etiqueta pendiente'}>
                    {c.requerido ? 'Obligatorio' : 'Opcional'}
                  </span>
                  <div className="ayuda">
                    <code>{`{${c.clave}}`}</code> · {ETIQUETA_TIPO_CAMPO[c.tipo]}
                  </div>
                </div>
                <span className="mover">
                  <button
                    className="btn pequeno secundario"
                    aria-label={`Subir el campo ${c.etiqueta}`}
                    disabled={i === 0}
                    onClick={() => mover(i, -1)}
                  >
                    ↑
                  </button>
                  <button
                    className="btn pequeno secundario"
                    aria-label={`Bajar el campo ${c.etiqueta}`}
                    disabled={i === tipo.campos.length - 1}
                    onClick={() => mover(i, 1)}
                  >
                    ↓
                  </button>
                </span>
                <button
                  className="btn pequeno secundario"
                  aria-label={`Editar el campo ${c.etiqueta}`}
                  onClick={() => setCampo(c)}
                >
                  Editar
                </button>
                <button
                  className="btn pequeno secundario"
                  aria-label={`Quitar el campo ${c.etiqueta}`}
                  onClick={() => quitar(c)}
                >
                  Quitar
                </button>
              </li>
            ))}
          </ul>
        )}
        <p className="ayuda">
          El orden es el del formulario al emitir. Un campo no se puede quitar si el texto lo usa o
          si ya hay documentos emitidos de este tipo.
        </p>
      </section>
    </Panel>
  )
}

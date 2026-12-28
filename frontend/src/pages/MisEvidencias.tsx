import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import { guardarArchivo } from '../api/reportes'
import type {
  ConvocatoriaDePtc,
  EvidenciaDePtc,
  ExpedienteDePtc,
  RequisitoDePtc,
} from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, MarcoDeFormulario } from '../components/administracion/Formulario'
import { soloDia } from '../utils/fecha'

type Datos = { id: null } | ExpedienteDePtc

/** Lo que guarda un PTC y qué le falta en cada convocatoria; con `id`, lo de otro. */
export default function MisEvidencias() {
  const { id } = useParams()
  const avisar = useAvisar()
  const de = id ? `?empleado=${id}` : ''
  const { datos, error, recargar } = useDatos<Datos>(
    `/evidencias/mio/${de}`,
    'No se pudieron cargar las evidencias.',
  )
  const [editando, setEditando] = useState<EvidenciaDePtc | 'nueva' | null>(null)
  /** Lo que sirve para el requisito desde el que se agrega; si no, cualquiera. */
  const [para, setPara] = useState<string[]>([])
  const suyo = datos?.id ? datos : null

  function agregar(tipos: string[]) {
    setPara(tipos)
    setEditando('nueva')
  }

  async function quitar(e: EvidenciaDePtc) {
    if (!window.confirm(`¿Quitar «${e.nombre}»? Se borra también su PDF.`)) return
    try {
      await api.delete(`/evidencias/${e.id}/`)
      avisar('Se quitó.')
      recargar()
    } catch (err) {
      avisar(primerMensaje(err), 'error')
    }
  }

  async function bajar(c: ConvocatoriaDePtc) {
    try {
      guardarArchivo(
        await api.blob(`/evidencias/carpeta/${c.clave}/${de}`),
        `${c.clave}_${c.anio}.zip`,
      )
    } catch (err) {
      avisar(primerMensaje(err), 'error')
    }
  }

  return (
    <>
      {id && (
        <p>
          <Link to="/evidencias">← Evidencias de PTC</Link>
        </p>
      )}
      <div className="encabezado-seccion">
        <h1>{id ? (suyo?.nombre ?? 'Evidencias') : 'Mis evidencias'}</h1>
        {suyo && !id && (
          <button className="btn" onClick={() => agregar([])}>
            Agregar evidencia
          </button>
        )}
      </div>
      {!id && (
        <p className="ayuda">
          Guarda aquí cada constancia en cuanto te la den. El sistema te dice qué ya tienes y qué te
          falta para Perfil Deseable, SNII y el estímulo docente, y te arma la carpeta. También las
          ve Vinculación, para ayudarte a conseguir lo que falta.
        </p>
      )}
      {error && <p className="error">{error}</p>}
      {datos?.id === null && (
        <p className="vacio">
          Esta parte es para los profesores de tiempo completo y tu cuenta no está en la lista.
          Avisa a Vinculación. La cuenta de cada docente es su número de expediente.
        </p>
      )}
      {suyo && (
        <>
          <h2>{id ? 'Cómo va' : 'Qué te falta'}</h2>
          {suyo.convocatorias.map((c) => (
            <details key={c.clave} className="mes">
              <summary>
                <strong>
                  {c.nombre} {c.anio}
                </strong>
                <span>
                  {c.faltan === 0
                    ? 'Completo'
                    : `${c.faltan === 1 ? 'Falta' : 'Faltan'} ${c.faltan}`}
                </span>
              </summary>
              <ul className="derivaciones">
                {c.requisitos.map((r) => (
                  <li key={r.que}>
                    <strong>{r.que}</strong>
                    <span>{ESTADO[r.estado]}</span>
                    <span className="entero">
                      {r.cuantas > 1 && `Lleva ${r.lleva} de ${r.cuantas}. `}
                      {r.nota}{' '}
                      {!id && (r.estado === 'falta' || r.estado === 'suma') && (
                        <button
                          className="como-enlace"
                          aria-label={`Agregar: ${r.que}`}
                          onClick={() => agregar(r.tipos)}
                        >
                          Agregar
                        </button>
                      )}
                    </span>
                  </li>
                ))}
              </ul>
              <p className="ayuda">
                {c.cuando} {c.ademas}{' '}
                <a href={c.pagina} target="_blank" rel="noreferrer">
                  Página oficial
                </a>
                : revisa ahí la convocatoria del año, porque los requisitos cambian.
              </p>
              <p>
                <button
                  className="btn secundario"
                  aria-label={`Bajar la carpeta de ${c.nombre}`}
                  onClick={() => void bajar(c)}
                >
                  Bajar la carpeta
                </button>
              </p>
            </details>
          ))}
          <h2>Lo que {id ? 'tiene' : 'tienes'}</h2>
          {suyo.evidencias.length === 0 && <p className="vacio">Todavía no hay nada.</p>}
          {suyo.areas.map((area) => {
            const claves = new Map(area.tipos.map((t) => [t.clave, t]))
            const aqui = suyo.evidencias.filter((e) => claves.has(e.tipo))
            if (aqui.length === 0) return null
            return (
              <section key={area.nombre}>
                <h3>{area.nombre}</h3>
                <ul className="derivaciones">
                  {aqui.map((e, i) => (
                    <li key={e.id ?? `${e.de}${i}`}>
                      <strong>{e.nombre}</strong>
                      <span>
                        {e.id && (
                          <button
                            className="como-enlace"
                            aria-label={`Abrir ${e.nombre}`}
                            onClick={() =>
                              abrirArchivo(`/evidencias/${e.id}/`).catch((err) =>
                                avisar(mensajeDePdf(err), 'error'),
                              )
                            }
                          >
                            Abrir
                          </button>
                        )}
                      </span>
                      <span className="entero">
                        {claves.get(e.tipo)?.texto}. {fechas(e, claves.get(e.tipo)?.dura)}
                      </span>
                      {e.de ? (
                        <span className="entero">Salió solo de {e.de}.</span>
                      ) : (
                        !id && (
                          <span className="entero">
                            <button
                              className="como-enlace"
                              aria-label={`Cambiar ${e.nombre}`}
                              onClick={() => {
                                setPara([])
                                setEditando(e)
                              }}
                            >
                              Cambiar
                            </button>{' '}
                            <button
                              className="como-enlace"
                              aria-label={`Quitar ${e.nombre}`}
                              onClick={() => void quitar(e)}
                            >
                              Quitar
                            </button>
                          </span>
                        )
                      )}
                    </li>
                  ))}
                </ul>
              </section>
            )
          })}
        </>
      )}
      {suyo && editando && (
        <FormEvidencia
          key={editando === 'nueva' ? 'nueva' : editando.id}
          evidencia={editando === 'nueva' ? null : editando}
          areas={suyo.areas}
          para={para}
          onGuardada={() => {
            setEditando(null)
            avisar('Se guardó tu evidencia.')
            recargar()
          }}
          onCancelar={() => setEditando(null)}
        />
      )}
    </>
  )
}

const ESTADO: Record<RequisitoDePtc['estado'], string> = {
  listo: 'Listo',
  falta: 'Falta',
  suma: 'Suma puntos',
  espera: 'Es de ese año',
}

function fechas(e: EvidenciaDePtc, dura = false) {
  if (!dura) return `Del ${soloDia(e.fecha)}.`
  return `Desde el ${soloDia(e.fecha)}${e.termino ? ` hasta el ${soloDia(e.termino)}` : ', y sigue'}.`
}

interface FormProps {
  evidencia: EvidenciaDePtc | null
  areas: ExpedienteDePtc['areas']
  para: string[]
  onGuardada: () => void
  onCancelar: () => void
}

function FormEvidencia({ evidencia, areas, para, onGuardada, onCancelar }: FormProps) {
  const [tipo, setTipo] = useState(evidencia?.tipo ?? (para.length === 1 ? para[0] : ''))
  const [nombre, setNombre] = useState(evidencia?.nombre ?? '')
  const [fecha, setFecha] = useState(evidencia?.fecha ?? '')
  const [termino, setTermino] = useState(evidencia?.termino ?? '')
  const [archivo, setArchivo] = useState<File | null>(null)
  const [errores, setErrores] = useState<ErroresDeFormulario>({ general: '', campos: {} })
  const [guardando, setGuardando] = useState(false)
  const visibles = areas
    .map((a) => ({
      ...a,
      tipos: a.tipos.filter((t) => para.length === 0 || para.includes(t.clave)),
    }))
    .filter((a) => a.tipos.length > 0)
  const dura = areas.flatMap((a) => a.tipos).find((t) => t.clave === tipo)?.dura === true

  async function guardar() {
    setGuardando(true)
    try {
      if (evidencia) {
        const cuerpo = { tipo, nombre, fecha, termino: termino || null }
        await api.patch(`/evidencias/${evidencia.id}/`, cuerpo)
      } else {
        const cuerpo = new FormData()
        cuerpo.append('tipo', tipo)
        cuerpo.append('nombre', nombre)
        cuerpo.append('fecha', fecha)
        if (dura && termino) cuerpo.append('termino', termino)
        if (archivo) cuerpo.append('archivo', archivo)
        await api.postForm('/evidencias/mio/', cuerpo)
      }
      onGuardada()
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={evidencia ? 'Cambiar evidencia' : 'Agregar evidencia'}
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general}
    >
      <Campo etiqueta="Qué es" error={errores.campos.tipo}>
        <select value={tipo} onChange={(e) => setTipo(e.target.value)} required>
          <option value="">Elige</option>
          {visibles.map((a) => (
            <optgroup key={a.nombre} label={a.nombre}>
              {a.tipos.map((t) => (
                <option key={t.clave} value={t.clave}>
                  {t.texto}
                </option>
              ))}
            </optgroup>
          ))}
        </select>
      </Campo>
      <Campo etiqueta="Nombre" error={errores.campos.nombre}>
        <input
          value={nombre}
          maxLength={200}
          placeholder="Ej. Título del artículo o de la tesis"
          autoComplete="off"
          onChange={(e) => setNombre(e.target.value)}
          required
        />
      </Campo>
      <Campo
        etiqueta={dura ? 'Cuándo empezó' : 'Fecha'}
        ayuda={dura ? undefined : 'La que dice el documento, o el día en que se publicó.'}
        error={errores.campos.fecha}
      >
        <input type="date" value={fecha} onChange={(e) => setFecha(e.target.value)} required />
      </Campo>
      {dura && (
        <Campo
          etiqueta="Cuándo terminó (opcional)"
          ayuda="Si todavía sigue, déjalo vacío."
          error={errores.campos.termino}
        >
          <input type="date" value={termino} onChange={(e) => setTermino(e.target.value)} />
        </Campo>
      )}
      {!evidencia && (
        <Campo
          etiqueta="Su PDF"
          ayuda="De hasta 5 MB. Las constancias deben ir membretadas, con fecha y firmadas."
          error={errores.campos.archivo}
        >
          <input
            type="file"
            accept="application/pdf,.pdf"
            onChange={(e) => setArchivo(e.target.files?.[0] ?? null)}
            required
          />
        </Campo>
      )}
    </MarcoDeFormulario>
  )
}

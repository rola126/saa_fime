import { useMemo, useState } from 'react'
import type { CursoAdmin, LeccionAdmin } from '../../api/types'
import Panel from '../administracion/Panel'
import MarkdownSeguro from '../MarkdownSeguro'
import MaterialesLeccion from './MaterialesLeccion'

interface Props {
  curso: CursoAdmin
  onCerrar: () => void
}

function esUrlSegura(url: string): boolean {
  try {
    const parsed = new URL(url)
    return parsed.protocol === 'http:' || parsed.protocol === 'https:'
  } catch {
    return false
  }
}

function etiquetaPlataforma(url: string): string {
  try {
    const host = new URL(url).hostname.toLowerCase()
    if (host.includes('youtube.com') || host.includes('youtu.be')) return 'Video en YouTube'
    if (host.includes('vimeo.com')) return 'Video en Vimeo'
    if (host.includes('zoom.us')) return 'Sesión en Zoom'
    if (host.includes('meet.google.com')) return 'Reunión en Google Meet'
    if (host.includes('teams.microsoft.com') || host.includes('teams.live.com')) {
      return 'Reunión en Microsoft Teams'
    }
  } catch {
    // URL no válida
  }
  return 'Ver video / clase'
}

interface LeccionConModulo extends LeccionAdmin {
  moduloTitulo: string
  moduloOrden: number
}

/**
 * Vista previa del aula para instructores y personal: muestra exactamente cómo
 * verán los participantes las lecciones, imágenes, PDFs y evaluaciones.
 */
export default function VistaPreviaAulaCurso({ curso, onCerrar }: Props) {
  const modulos = useMemo(() => curso.modulos ?? [], [curso.modulos])
  const evaluaciones = useMemo(() => curso.evaluaciones ?? [], [curso.evaluaciones])

  const leccionesPlanas = useMemo<LeccionConModulo[]>(() => {
    const salida: LeccionConModulo[] = []
    for (const mod of modulos) {
      for (const lec of mod.lecciones) {
        salida.push({ ...lec, moduloTitulo: mod.titulo, moduloOrden: mod.orden })
      }
    }
    return salida
  }, [modulos])

  const [leccionId, setLeccionId] = useState<number | null>(leccionesPlanas[0]?.id ?? null)

  const indiceActual = leccionesPlanas.findIndex((l) => l.id === leccionId)
  const leccionActiva =
    indiceActual >= 0 ? leccionesPlanas[indiceActual] : (leccionesPlanas[0] ?? null)
  const indiceReal = leccionActiva
    ? leccionesPlanas.findIndex((l) => l.id === leccionActiva.id)
    : -1
  const anterior = indiceReal > 0 ? leccionesPlanas[indiceReal - 1] : null
  const siguiente =
    indiceReal >= 0 && indiceReal < leccionesPlanas.length - 1
      ? leccionesPlanas[indiceReal + 1]
      : null

  return (
    <Panel titulo={`Vista previa: ${curso.titulo}`} completo onCerrar={onCerrar}>
      <div className="vista-previa-aula-banner" role="note">
        Vista previa como alumno — así verán los participantes el contenido de este curso.
      </div>

      {leccionesPlanas.length === 0 ? (
        <p className="vacio">
          Este curso todavía no tiene lecciones cargadas. Agrega un módulo y al menos una lección
          para previsualizar el aula.
        </p>
      ) : (
        <div className="aula-grid">
          <aside className="bloque" aria-label="Temario del curso en vista previa">
            <div className="aula-nav">
              {modulos.map((mod) => (
                <div key={mod.id}>
                  <div className="aula-nav-grupo">
                    Módulo {mod.orden}: {mod.titulo}
                  </div>
                  {mod.lecciones.map((lec) => {
                    const totalMat = (lec.materiales?.length ?? 0) + (lec.con_pdf ? 1 : 0)
                    return (
                      <button
                        key={lec.id}
                        type="button"
                        className={
                          leccionActiva?.id === lec.id ? 'aula-nav-item activo' : 'aula-nav-item'
                        }
                        onClick={() => setLeccionId(lec.id)}
                      >
                        <span>
                          {lec.orden}. {lec.titulo}
                        </span>
                        <span className="ayuda">
                          {totalMat > 0 ? `${totalMat} arch.` : `${lec.duracion_min} m`}
                        </span>
                      </button>
                    )
                  })}
                </div>
              ))}
              {evaluaciones.length > 0 && (
                <div>
                  <div className="aula-nav-grupo">Evaluaciones</div>
                  {evaluaciones.map((ev) => (
                    <div key={ev.id} className="aula-nav-item" aria-disabled="true">
                      <span>{ev.titulo}</span>
                      <span className="ayuda">mín. {ev.calificacion_minima}%</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </aside>

          <section className="bloque" aria-live="polite">
            {leccionActiva && (
              <>
                <div className="encabezado-seccion">
                  <div>
                    <p className="ayuda">
                      Módulo {leccionActiva.moduloOrden}: {leccionActiva.moduloTitulo} ·{' '}
                      {leccionActiva.duracion_min} min
                      {leccionActiva.obligatoria ? ' · Obligatoria' : ' · Opcional'}
                    </p>
                    <h2>{leccionActiva.titulo}</h2>
                  </div>
                </div>

                {leccionActiva.contenido && <MarkdownSeguro texto={leccionActiva.contenido} />}

                {(leccionActiva.video_url || leccionActiva.enlace_url) && (
                  <div className="material-acciones" style={{ marginTop: '1rem' }}>
                    {leccionActiva.video_url && esUrlSegura(leccionActiva.video_url) && (
                      <a
                        className="btn secundario"
                        href={leccionActiva.video_url}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        {etiquetaPlataforma(leccionActiva.video_url)}
                      </a>
                    )}
                    {leccionActiva.enlace_url && esUrlSegura(leccionActiva.enlace_url) && (
                      <a
                        className="btn secundario"
                        href={leccionActiva.enlace_url}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        Recurso externo
                      </a>
                    )}
                  </div>
                )}

                <MaterialesLeccion
                  key={leccionActiva.id}
                  leccionId={leccionActiva.id}
                  materiales={leccionActiva.materiales}
                  conPdfLegacy={leccionActiva.con_pdf}
                  nombrePdfLegacy={leccionActiva.archivo_nombre}
                  modo="gestion"
                />

                <div
                  className="encabezado-seccion"
                  style={{
                    marginTop: '1.25rem',
                    paddingTop: '0.75rem',
                    borderTop: '1px solid var(--borde)',
                  }}
                >
                  <button
                    className="btn secundario"
                    type="button"
                    disabled={!anterior}
                    onClick={() => anterior && setLeccionId(anterior.id)}
                  >
                    ← Anterior
                  </button>
                  <span className="ayuda">
                    Lección {indiceReal + 1} de {leccionesPlanas.length}
                  </span>
                  <button
                    className="btn secundario"
                    type="button"
                    disabled={!siguiente}
                    onClick={() => siguiente && setLeccionId(siguiente.id)}
                  >
                    Siguiente →
                  </button>
                </div>
              </>
            )}
          </section>
        </div>
      )}
    </Panel>
  )
}

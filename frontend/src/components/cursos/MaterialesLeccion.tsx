import { useEffect, useMemo, useRef, useState } from 'react'
import { ApiError, api, urlApi } from '../../api/client'
import type { MaterialLeccion } from '../../api/types'

interface Props {
  leccionId: number
  materiales?: MaterialLeccion[]
  conPdfLegacy?: boolean
  nombrePdfLegacy?: string
  /** `aula` usa cookie de sesión del estudiante; `gestion` usa JWT del personal/instructor. */
  modo: 'aula' | 'gestion'
}

export function formatearTamano(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

async function obtenerBlob(ruta: string, modo: 'aula' | 'gestion'): Promise<Blob> {
  if (modo === 'gestion') return api.blob(ruta)
  const resp = await fetch(urlApi(ruta), { credentials: 'include' })
  if (!resp.ok) {
    const detalle = (await resp.json().catch(() => ({}))) as Record<string, unknown>
    throw new ApiError(resp.status, detalle)
  }
  return resp.blob()
}

function rutaMaterial(id: number, modo: 'aula' | 'gestion', ver = false): string {
  const base = modo === 'gestion' ? `/cursos/materiales/${id}/` : `/cursos/aula/materiales/${id}/`
  return ver ? `${base}?ver=1` : base
}

function rutaPdfLegacy(leccionId: number, modo: 'aula' | 'gestion', ver = false): string {
  const base =
    modo === 'gestion'
      ? `/cursos/lecciones/${leccionId}/pdf/`
      : `/cursos/aula/lecciones/${leccionId}/pdf/`
  return ver ? `${base}?ver=1` : base
}

function dispararDescarga(blob: Blob, nombre: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = nombre
  a.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

const MATERIALES_VACIOS: MaterialLeccion[] = []

/**
 * Muestra imágenes en galería, PDFs con visor embebido alternable y archivos
 * de Office/ZIP/texto como tarjetas de descarga segura para el aula o la vista previa.
 */
export default function MaterialesLeccion({
  leccionId,
  materiales = MATERIALES_VACIOS,
  conPdfLegacy = false,
  nombrePdfLegacy = 'leccion.pdf',
  modo,
}: Props) {
  const [urlsImagenes, setUrlsImagenes] = useState<Record<string, string>>({})
  const [urlsPdf, setUrlsPdf] = useState<Record<string, string>>({})
  const [pdfsVisibles, setPdfsVisibles] = useState<Record<string, boolean>>({})
  const [cargandoClave, setCargandoClave] = useState<string | null>(null)
  const [error, setError] = useState('')
  const urlsPdfActivas = useRef<string[]>([])

  const imagenes = useMemo(() => materiales.filter((m) => m.tipo === 'imagen'), [materiales])
  const pdfs = useMemo(() => materiales.filter((m) => m.tipo === 'pdf'), [materiales])
  const otros = useMemo(
    () => materiales.filter((m) => m.tipo !== 'imagen' && m.tipo !== 'pdf'),
    [materiales],
  )
  const idsImagenes = useMemo(() => imagenes.map((img) => img.id).join(','), [imagenes])

  useEffect(() => {
    const lista = urlsPdfActivas.current
    return () => {
      for (const u of lista) URL.revokeObjectURL(u)
      urlsPdfActivas.current = []
    }
  }, [])

  useEffect(() => {
    const ids = idsImagenes.split(',').filter(Boolean).map(Number)
    if (ids.length === 0) return
    let cancelado = false
    const creadas: string[] = []
    const cargar = async () => {
      for (const id of ids) {
        try {
          const blob = await obtenerBlob(rutaMaterial(id, modo, true), modo)
          if (cancelado) return
          const url = URL.createObjectURL(blob)
          creadas.push(url)
          const llave = `${leccionId}:${id}`
          setUrlsImagenes((prev) => ({ ...prev, [llave]: url }))
        } catch {
          if (!cancelado) {
            setError('No se pudo cargar alguna imagen de la lección.')
          }
        }
      }
    }
    void cargar()
    return () => {
      cancelado = true
      for (const u of creadas) URL.revokeObjectURL(u)
    }
  }, [leccionId, modo, idsImagenes])

  const hayContenido = imagenes.length > 0 || pdfs.length > 0 || otros.length > 0 || conPdfLegacy
  if (!hayContenido) return null

  const claveScoped = (clave: string) => `${leccionId}:${clave}`

  const asegurarUrlPdf = async (clave: string, ruta: string): Promise<string | null> => {
    const scoped = claveScoped(clave)
    if (urlsPdf[scoped]) return urlsPdf[scoped]
    setCargandoClave(scoped)
    setError('')
    try {
      const blob = await obtenerBlob(ruta, modo)
      const url = URL.createObjectURL(blob)
      urlsPdfActivas.current.push(url)
      setUrlsPdf((prev) => ({ ...prev, [scoped]: url }))
      return url
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo abrir el PDF.')
      return null
    } finally {
      setCargandoClave(null)
    }
  }

  const alternarVisorPdf = async (clave: string, ruta: string) => {
    const scoped = claveScoped(clave)
    if (pdfsVisibles[scoped]) {
      setPdfsVisibles((prev) => ({ ...prev, [scoped]: false }))
      return
    }
    const url = await asegurarUrlPdf(clave, ruta)
    if (url) setPdfsVisibles((prev) => ({ ...prev, [scoped]: true }))
  }

  const abrirEnPestana = async (clave: string, ruta: string) => {
    const url = await asegurarUrlPdf(clave, ruta)
    if (url) window.open(url, '_blank', 'noopener,noreferrer')
  }

  const descargar = async (ruta: string, nombre: string) => {
    setError('')
    try {
      const blob = await obtenerBlob(ruta, modo)
      dispararDescarga(blob, nombre)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo descargar el archivo.')
    }
  }

  const legacyKey = claveScoped('legacy')

  return (
    <div className="materiales-leccion" aria-label="Materiales de la lección">
      <h3>Materiales de apoyo</h3>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {imagenes.length > 0 && (
        <div className="galeria-leccion">
          {imagenes.map((img) => {
            const src = urlsImagenes[claveScoped(String(img.id))]
            return (
              <figure key={img.id} className="material-tarjeta material-imagen">
                {src ? (
                  <img src={src} alt={img.titulo || img.nombre_archivo} />
                ) : (
                  <div className="material-cargando">Cargando imagen...</div>
                )}
                <figcaption className="material-pie">
                  <div>
                    <strong>{img.titulo || img.nombre_archivo}</strong>
                    <div className="ayuda">
                      {img.tipo_texto} · {formatearTamano(img.tamano)}
                    </div>
                  </div>
                  <button
                    className="btn secundario"
                    type="button"
                    onClick={() => void descargar(rutaMaterial(img.id, modo), img.nombre_archivo)}
                  >
                    Descargar
                  </button>
                </figcaption>
              </figure>
            )
          })}
        </div>
      )}

      {conPdfLegacy && (
        <div className="material-tarjeta">
          <div className="material-cabecera">
            <div>
              <span className="etiqueta">PDF</span>{' '}
              <strong>{nombrePdfLegacy || 'Documento PDF'}</strong>
            </div>
            <div className="material-acciones">
              <button
                className="btn"
                type="button"
                disabled={cargandoClave === legacyKey}
                onClick={() =>
                  void alternarVisorPdf('legacy', rutaPdfLegacy(leccionId, modo, true))
                }
              >
                {cargandoClave === legacyKey
                  ? 'Cargando...'
                  : pdfsVisibles[legacyKey]
                    ? 'Ocultar PDF'
                    : 'Ver PDF aquí'}
              </button>
              <button
                className="btn secundario"
                type="button"
                onClick={() => void abrirEnPestana('legacy', rutaPdfLegacy(leccionId, modo, true))}
              >
                Abrir en pestaña
              </button>
              <button
                className="btn secundario"
                type="button"
                onClick={() =>
                  void descargar(rutaPdfLegacy(leccionId, modo), nombrePdfLegacy || 'leccion.pdf')
                }
              >
                Descargar
              </button>
            </div>
          </div>
          {pdfsVisibles[legacyKey] && urlsPdf[legacyKey] && (
            <iframe
              src={urlsPdf[legacyKey]}
              className="visor-pdf-leccion"
              title={nombrePdfLegacy || 'Documento PDF de la lección'}
            />
          )}
        </div>
      )}

      {pdfs.map((pdf) => {
        const clave = `pdf-${pdf.id}`
        const scoped = claveScoped(clave)
        const rutaVer = rutaMaterial(pdf.id, modo, true)
        const rutaDesc = rutaMaterial(pdf.id, modo)
        return (
          <div key={pdf.id} className="material-tarjeta">
            <div className="material-cabecera">
              <div>
                <span className="etiqueta">{pdf.tipo_texto}</span>{' '}
                <strong>{pdf.titulo || pdf.nombre_archivo}</strong>
                <div className="ayuda">
                  {pdf.nombre_archivo} · {formatearTamano(pdf.tamano)}
                </div>
              </div>
              <div className="material-acciones">
                <button
                  className="btn"
                  type="button"
                  disabled={cargandoClave === scoped}
                  onClick={() => void alternarVisorPdf(clave, rutaVer)}
                >
                  {cargandoClave === scoped
                    ? 'Cargando...'
                    : pdfsVisibles[scoped]
                      ? 'Ocultar PDF'
                      : 'Ver PDF aquí'}
                </button>
                <button
                  className="btn secundario"
                  type="button"
                  onClick={() => void abrirEnPestana(clave, rutaVer)}
                >
                  Abrir en pestaña
                </button>
                <button
                  className="btn secundario"
                  type="button"
                  onClick={() => void descargar(rutaDesc, pdf.nombre_archivo)}
                >
                  Descargar
                </button>
              </div>
            </div>
            {pdfsVisibles[scoped] && urlsPdf[scoped] && (
              <iframe
                src={urlsPdf[scoped]}
                className="visor-pdf-leccion"
                title={pdf.titulo || pdf.nombre_archivo}
              />
            )}
          </div>
        )
      })}

      {otros.map((mat) => (
        <div key={mat.id} className="material-tarjeta">
          <div className="material-cabecera">
            <div>
              <span className="etiqueta">{mat.tipo_texto}</span>{' '}
              <strong>{mat.titulo || mat.nombre_archivo}</strong>
              <div className="ayuda">
                {mat.nombre_archivo} · {formatearTamano(mat.tamano)}
              </div>
            </div>
            <div className="material-acciones">
              <button
                className="btn secundario"
                type="button"
                onClick={() => void descargar(rutaMaterial(mat.id, modo), mat.nombre_archivo)}
              >
                Descargar
              </button>
            </div>
          </div>
        </div>
      ))}
    </div>
  )
}

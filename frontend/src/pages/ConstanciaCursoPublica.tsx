import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ApiError, api } from '../api/client'
import type { VerificacionCursoPublica } from '../api/types'
import { Campo } from '../components/administracion/Formulario'
import Encabezado from '../components/Encabezado'

const soloDia = (iso: string) =>
  new Date(iso).toLocaleDateString('es-MX', { day: '2-digit', month: 'long', year: 'numeric' })

/** Verificación pública por código QR de una constancia de curso o diplomado. */
export default function ConstanciaCursoPublica() {
  const { codigo = '' } = useParams()
  const navegar = useNavigate()
  const [entrada, setEntrada] = useState(codigo)
  const [datos, setDatos] = useState<VerificacionCursoPublica | null>(null)
  const [cargando, setCargando] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    setEntrada(codigo)
    if (!codigo.trim()) {
      setDatos(null)
      setError('')
      return
    }
    let cancelado = false
    setCargando(true)
    setError('')
    api
      .publico<VerificacionCursoPublica>(
        `/cursos/publico/verificar/${encodeURIComponent(codigo.trim())}/`,
      )
      .then((res) => {
        if (!cancelado) setDatos(res)
      })
      .catch((e) => {
        if (!cancelado) {
          setDatos(null)
          setError(
            e instanceof ApiError
              ? e.message
              : 'No se pudo consultar la constancia. Intenta de nuevo.',
          )
        }
      })
      .finally(() => {
        if (!cancelado) setCargando(false)
      })
    return () => {
      cancelado = true
    }
  }, [codigo])

  const buscar = (e: FormEvent) => {
    e.preventDefault()
    const limpio = entrada.trim()
    if (limpio) navegar(`/constancia-curso/${encodeURIComponent(limpio)}`)
  }

  return (
    <div className="pagina-publica">
      <Encabezado titulo="Verificación de constancias" />
      <main className="contenido medio">
        <h1>Verificar constancia de curso</h1>
        <p>
          Ingresa el código impreso en el documento o escanea el código QR para confirmar su
          autenticidad.
        </p>

        <form onSubmit={buscar} className="bloque" style={{ marginBottom: '1rem' }}>
          <Campo etiqueta="Código de verificación">
            <input
              value={entrada}
              onChange={(e) => setEntrada(e.target.value)}
              placeholder="Ej. ABCD-EFGH-JKMN"
              maxLength={24}
              required
            />
          </Campo>
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
            <button className="btn" type="submit" disabled={cargando}>
              {cargando ? 'Verificando…' : 'Verificar'}
            </button>
            <Link className="btn secundario" to="/cursos">
              Ver catálogo de cursos
            </Link>
          </div>
        </form>

        {error && (
          <div className="bloque" role="alert">
            <span className="etiqueta cancelado">No válida</span>
            <p style={{ marginTop: '0.5rem' }}>{error}</p>
          </div>
        )}

        {datos && datos.valida && (
          <section className="bloque" aria-label="Constancia verificada">
            <span className="etiqueta pagado">Constancia válida</span>
            <h2 style={{ marginTop: '0.5rem' }}>{datos.curso_titulo}</h2>
            <p>
              Expedida a favor de <strong>{datos.participante}</strong>.
            </p>
            <dl className="lista-datos">
              <dt>Folio</dt>
              <dd>{datos.folio}</dd>
              <dt>Código</dt>
              <dd>{datos.codigo_formateado}</dd>
              <dt>Tipo y modalidad</dt>
              <dd>
                {datos.curso_tipo} · {datos.modalidad}
              </dd>
              <dt>Duración</dt>
              <dd>{datos.duracion_horas} horas</dd>
              {datos.instructor_nombre && (
                <>
                  <dt>Instructor</dt>
                  <dd>{datos.instructor_nombre}</dd>
                </>
              )}
              {datos.completada_en && (
                <>
                  <dt>Acreditada el</dt>
                  <dd>{soloDia(datos.completada_en)}</dd>
                </>
              )}
              {datos.calificacion_final !== null && datos.calificacion_final !== undefined && (
                <>
                  <dt>Calificación final</dt>
                  <dd>{datos.calificacion_final} / 100</dd>
                </>
              )}
            </dl>
            {datos.badge_codigo && (
              <div style={{ marginTop: '1rem' }}>
                <Link className="btn" to={`/insignia/${datos.badge_codigo}`}>
                  Ver insignia Open Badges 3.0
                </Link>
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  )
}

import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { ApiError, api } from '../api/client'
import { valoresIniciales } from '../api/campos'
import type { Alumno, Carrera, DatosPago, Documento, TipoDocumento } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import CampoDinamico from '../components/CampoDinamico'
import FotoCampo from '../components/FotoCampo'
import PagoCampos from '../components/PagoCampos'
import { carrerasVisibles, normalizarSeleccion, planesVisibles } from '../utils/catalogo'

const ALUMNO_VACIO: Alumno = { matricula: '', nombre: '', carrera: '', plan: '' }
const PAGO_VACIO: DatosPago = { estado_pago: 'pendiente', monto: '', recibo: '', observaciones: '' }
const hoy = () => new Date().toLocaleDateString('sv-SE') // AAAA-MM-DD en hora local

export default function Emitir() {
  const navegar = useNavigate()
  const { perfil } = useAuth()
  const [tipos, setTipos] = useState<TipoDocumento[]>([])
  const [carreras, setCarreras] = useState<Carrera[]>([])
  const [alumno, setAlumno] = useState(ALUMNO_VACIO)
  const [tipoId, setTipoId] = useState('')
  const [campos, setCampos] = useState<Record<string, string>>({})
  const [fecha, setFecha] = useState(hoy())
  const [foto, setFoto] = useState('')
  const [pago, setPago] = useState(PAGO_VACIO)
  const [errores, setErrores] = useState<Record<string, string>>({})
  const [enviando, setEnviando] = useState(false)

  useEffect(() => {
    Promise.all([api.get<TipoDocumento[]>('/tipos/'), api.get<Carrera[]>('/carreras/')])
      .then(([t, c]) => {
        setTipos(t)
        setCarreras(c)
      })
      .catch(() => setErrores({ general: 'No se pudieron cargar los catálogos.' }))
  }, [])

  const tipo = tipos.find((t) => String(t.id) === tipoId)
  // Algunos documentos (p. ej. terminación) aceptan carreras y planes ya cerrados.
  const aceptaInactivos = tipo?.acepta_planes_inactivos ?? false
  const carrera = carreras.find((c) => c.nombre === alumno.carrera)
  const planes = planesVisibles(carrera, aceptaInactivos)
  const duracion = planes.find((p) => p.clave === alumno.plan)?.duracion_semestres

  /** Aplica una carrera/plan y limpia el semestre si ya no cabe en el plan. */
  function aplicarSeleccion(nombreCarrera: string, clave: string, acepta = aceptaInactivos) {
    const sel = normalizarSeleccion(carreras, nombreCarrera, clave, acepta)
    setAlumno((a) => ({ ...a, ...sel }))
    const total =
      carreras.find((c) => c.nombre === sel.carrera)?.planes.find((p) => p.clave === sel.plan)
        ?.duracion_semestres ?? 0
    if (Number(campos.semestre) > total) setCampos((c) => ({ ...c, semestre: '' }))
  }

  function elegirTipo(id: string) {
    setTipoId(id)
    const nuevo = tipos.find((t) => String(t.id) === id)
    setCampos(valoresIniciales(nuevo?.campos ?? []))
    // El monto sigue al costo del documento mientras la secretaria no lo haya cambiado a mano.
    const costoAnterior = tipo?.costo
    if (nuevo?.costo && (!pago.monto || pago.monto === costoAnterior)) {
      setPago({ ...pago, monto: nuevo.costo })
    }
    // La lista de carreras/planes cambia según el documento: se revisa la selección.
    aplicarSeleccion(alumno.carrera, alumno.plan, nuevo?.acepta_planes_inactivos ?? false)
  }

  /** Autocompleta nombre, carrera y plan si la matrícula ya se había capturado antes. */
  async function buscarAlumno() {
    if (!alumno.matricula.trim() || alumno.nombre) return
    try {
      const a = await api.get<Alumno>(`/alumnos/${encodeURIComponent(alumno.matricula.trim())}/`)
      setAlumno((x) => ({ ...x, nombre: a.nombre }))
      aplicarSeleccion(a.carrera, a.plan)
    } catch {
      /* matrícula nueva: se captura a mano */
    }
  }

  async function enviar(e: FormEvent) {
    e.preventDefault()
    setErrores({})
    setEnviando(true)
    try {
      const doc = await api.post<Documento>('/documentos/', {
        alumno,
        tipo: Number(tipoId),
        campos,
        ...(foto ? { foto } : {}),
        // Solo el administrador puede cambiar la fecha de expedición, y solo se envía si
        // la cambió: si no, el servidor usa su propio «hoy» (evita choques de zona horaria).
        ...(perfil?.es_admin && fecha !== hoy() ? { fecha } : {}),
        ...pago,
        monto: pago.monto || '0',
      })
      navegar(`/documento/${doc.folio}`)
    } catch (err) {
      setErrores(err instanceof ApiError ? err.campos() : { general: 'Error de conexión.' })
    } finally {
      setEnviando(false)
    }
  }

  return (
    <>
      <h1>Nuevo documento</h1>
      <form onSubmit={enviar} className="formulario">
        <fieldset>
          <legend>Documento</legend>
          <label>
            Tipo
            <select value={tipoId} required onChange={(e) => elegirTipo(e.target.value)}>
              <option value="">Selecciona…</option>
              {tipos.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.nombre}
                </option>
              ))}
            </select>
          </label>
        </fieldset>

        <fieldset>
          <legend>Alumno</legend>
          <label>
            Matrícula
            <input
              value={alumno.matricula}
              required
              onChange={(e) => setAlumno({ ...alumno, matricula: e.target.value })}
              onBlur={buscarAlumno}
            />
            {errores['alumno.matricula'] && (
              <span className="error">{errores['alumno.matricula']}</span>
            )}
          </label>
          <label>
            Nombre completo
            <input
              value={alumno.nombre}
              required
              onChange={(e) => setAlumno({ ...alumno, nombre: e.target.value })}
            />
            {errores['alumno.nombre'] && <span className="error">{errores['alumno.nombre']}</span>}
          </label>
          <label>
            Carrera
            <select
              value={alumno.carrera}
              required
              onChange={(e) => aplicarSeleccion(e.target.value, '')}
            >
              <option value="">Selecciona…</option>
              {carrerasVisibles(carreras, aceptaInactivos).map((c) => (
                <option key={c.id} value={c.nombre}>
                  {c.siglas ? `${c.siglas} · ${c.nombre}` : c.nombre}
                  {c.activa ? '' : ' (inactiva)'}
                </option>
              ))}
            </select>
            {errores['alumno.carrera'] && (
              <span className="error">{errores['alumno.carrera']}</span>
            )}
          </label>
          <label>
            Plan de estudios
            <select
              value={alumno.plan}
              required
              disabled={!carrera}
              onChange={(e) => aplicarSeleccion(alumno.carrera, e.target.value)}
            >
              <option value="">{carrera ? 'Selecciona…' : 'Elige primero la carrera'}</option>
              {planes.map((p) => (
                <option key={p.clave} value={p.clave}>
                  Plan {p.clave} · {p.duracion_semestres} semestres
                  {p.activo ? '' : ' (inactivo)'}
                </option>
              ))}
            </select>
            {errores['alumno.plan'] && <span className="error">{errores['alumno.plan']}</span>}
          </label>
        </fieldset>

        {tipo && (
          <fieldset>
            <legend>Datos del documento</legend>
            {tipo.campos.map((c) => (
              <CampoDinamico
                key={`${tipo.id}-${c.clave}`}
                campo={c}
                valor={campos[c.clave] ?? ''}
                duracion={duracion}
                error={errores[`campos.${c.clave}`]}
                onChange={(v) => setCampos({ ...campos, [c.clave]: v })}
              />
            ))}
            {perfil?.es_admin && (
              <label>
                Fecha de expedición
                <input
                  type="date"
                  max={hoy()}
                  value={fecha}
                  required
                  onChange={(e) => setFecha(e.target.value)}
                />
                <span className="ayuda">
                  Solo el administrador puede cambiarla; por defecto es hoy.
                </span>
                {errores.fecha && <span className="error">{errores.fecha}</span>}
              </label>
            )}
          </fieldset>
        )}

        <fieldset>
          <legend>Fotografía</legend>
          <FotoCampo valor={foto} error={errores.foto} onChange={setFoto} />
        </fieldset>

        <fieldset>
          <legend>Pago</legend>
          <PagoCampos valor={pago} errores={errores} onChange={(c) => setPago({ ...pago, ...c })} />
        </fieldset>

        {(errores.general || errores.campos || errores.alumno) && (
          <p className="error" role="alert">
            {errores.general ?? 'Revisa los datos marcados.'}
          </p>
        )}
        <button className="btn" disabled={enviando}>
          {enviando ? 'Generando…' : 'Generar documento'}
        </button>
      </form>
    </>
  )
}

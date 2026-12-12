import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { ApiError, api } from '../api/client'
import type { Alumno, Carrera, DatosPago, Documento, TipoDocumento } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import CampoDinamico from '../components/CampoDinamico'
import PagoCampos from '../components/PagoCampos'

const ALUMNO_VACIO: Alumno = { matricula: '', nombre: '', carrera: '' }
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
  const carrera = carreras.find((c) => c.nombre === alumno.carrera)

  function elegirTipo(id: string) {
    setTipoId(id)
    setCampos({})
    const costo = tipos.find((t) => String(t.id) === id)?.costo
    if (costo && !pago.monto) setPago({ ...pago, monto: costo })
  }

  function elegirCarrera(nombre: string) {
    setAlumno({ ...alumno, carrera: nombre })
    // Si el semestre elegido ya no cabe en la nueva carrera, se limpia.
    const total = carreras.find((c) => c.nombre === nombre)?.duracion_semestres ?? 0
    if (Number(campos.semestre) > total) setCampos({ ...campos, semestre: '' })
  }

  /** Autocompleta nombre y carrera si la matrícula ya se había capturado antes. */
  async function buscarAlumno() {
    if (!alumno.matricula.trim() || alumno.nombre) return
    try {
      const a = await api.get<Alumno>(`/alumnos/${encodeURIComponent(alumno.matricula.trim())}/`)
      setAlumno({ ...alumno, nombre: a.nombre, carrera: a.carrera })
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
        // Solo el administrador puede cambiar la fecha de expedición.
        ...(perfil?.es_admin ? { fecha } : {}),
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
            <select value={alumno.carrera} required onChange={(e) => elegirCarrera(e.target.value)}>
              <option value="">Selecciona…</option>
              {carreras.map((c) => (
                <option key={c.id} value={c.nombre}>
                  {c.nombre}
                </option>
              ))}
            </select>
            {carrera && (
              <span className="ayuda">Duración: {carrera.duracion_semestres} semestres</span>
            )}
            {errores['alumno.carrera'] && (
              <span className="error">{errores['alumno.carrera']}</span>
            )}
          </label>
        </fieldset>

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
          {tipo?.campos.map((c) => (
            <CampoDinamico
              key={`${tipo.id}-${c.clave}`}
              campo={c}
              valor={campos[c.clave] ?? ''}
              carrera={carrera}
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
          {enviando ? 'Generando…' : 'Generar y firmar'}
        </button>
      </form>
    </>
  )
}

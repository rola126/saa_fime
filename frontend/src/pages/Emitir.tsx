import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { ApiError, api } from '../api/client'
import type { Alumno, DatosPago, Documento, TipoDocumento } from '../api/types'
import PagoCampos from '../components/PagoCampos'

const ALUMNO_VACIO = { matricula: '', nombre: '', carrera: '', semestre: '', promedio: '' }
const PAGO_VACIO: DatosPago = { estado_pago: 'pendiente', monto: '', recibo: '', observaciones: '' }

export default function Emitir() {
  const navegar = useNavigate()
  const [tipos, setTipos] = useState<TipoDocumento[]>([])
  const [alumno, setAlumno] = useState(ALUMNO_VACIO)
  const [tipo, setTipo] = useState('')
  const [periodo, setPeriodo] = useState('')
  const [pago, setPago] = useState(PAGO_VACIO)
  const [errores, setErrores] = useState<Record<string, string>>({})
  const [enviando, setEnviando] = useState(false)

  useEffect(() => {
    api
      .get<TipoDocumento[]>('/tipos/')
      .then(setTipos)
      .catch(() => setErrores({ general: 'No se pudieron cargar los tipos.' }))
  }, [])

  function elegirTipo(id: string) {
    setTipo(id)
    const costo = tipos.find((t) => String(t.id) === id)?.costo
    if (costo && !pago.monto) setPago({ ...pago, monto: costo })
  }

  /** Autocompleta los datos si la matrícula ya existe. */
  async function buscarAlumno() {
    if (!alumno.matricula.trim()) return
    try {
      const a = await api.get<Alumno>(`/alumnos/${encodeURIComponent(alumno.matricula.trim())}/`)
      setAlumno({ ...a, promedio: a.promedio ?? '' })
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
        alumno: { ...alumno, promedio: alumno.promedio || null },
        tipo: Number(tipo),
        periodo,
        ...pago,
        monto: pago.monto || '0',
      })
      navegar(`/documento/${doc.folio}`)
    } catch (err) {
      if (err instanceof ApiError) {
        const c = err.campos()
        // Los errores anidados del alumno llegan como texto JSON; se muestran juntos.
        setErrores(c.alumno ? { ...c, general: 'Revisa los datos del alumno.' } : c)
      } else setErrores({ general: 'Error de conexión.' })
    } finally {
      setEnviando(false)
    }
  }

  const campoAlumno = (clave: keyof typeof ALUMNO_VACIO, etiqueta: string, requerido = true) => (
    <label>
      {etiqueta}
      <input
        value={alumno[clave]}
        required={requerido}
        onChange={(e) => setAlumno({ ...alumno, [clave]: e.target.value })}
        onBlur={clave === 'matricula' ? buscarAlumno : undefined}
      />
    </label>
  )

  return (
    <>
      <h1>Nuevo documento</h1>
      <form onSubmit={enviar} className="formulario">
        <fieldset>
          <legend>Alumno</legend>
          {campoAlumno('matricula', 'Matrícula')}
          {campoAlumno('nombre', 'Nombre completo')}
          {campoAlumno('carrera', 'Carrera')}
          {campoAlumno('semestre', 'Semestre', false)}
          <label>
            Promedio
            <input
              type="number"
              step="0.01"
              min="0"
              max="100"
              inputMode="decimal"
              value={alumno.promedio}
              onChange={(e) => setAlumno({ ...alumno, promedio: e.target.value })}
            />
          </label>
        </fieldset>
        <fieldset>
          <legend>Documento</legend>
          <label>
            Tipo
            <select value={tipo} required onChange={(e) => elegirTipo(e.target.value)}>
              <option value="">Selecciona…</option>
              {tipos.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.nombre}
                </option>
              ))}
            </select>
          </label>
          <label>
            Periodo
            <input
              value={periodo}
              placeholder="Ej. Ago-Dic 2026"
              onChange={(e) => setPeriodo(e.target.value)}
            />
          </label>
        </fieldset>
        <fieldset>
          <legend>Pago</legend>
          <PagoCampos valor={pago} errores={errores} onChange={(c) => setPago({ ...pago, ...c })} />
        </fieldset>
        {(errores.general || errores.alumno) && (
          <p className="error" role="alert">
            {errores.general ?? errores.alumno}
          </p>
        )}
        <button className="btn" disabled={enviando}>
          {enviando ? 'Generando…' : 'Generar y firmar'}
        </button>
      </form>
    </>
  )
}

import type { CampoTipo } from '../api/types'
import { useDatos } from '../api/useDatos'
import { periodoEscolar } from '../utils/periodo'

interface Props {
  campo: CampoTipo
  valor: string
  /** Semestres del plan elegido; undefined mientras no se elige carrera y plan. */
  duracion: number | undefined
  /** Fecha de expedición (AAAA-MM-DD): de ella sale el periodo escolar. */
  fecha?: string
  error?: string
  /** El valor viene del registro del alumno: se muestra y no se edita. */
  fijo?: boolean
  /** La fecha puede ser posterior a hoy (p. ej. una comisión). */
  futuro?: boolean
  onChange: (valor: string) => void
}

const ANIO_MAX = new Date().getFullYear() + 1
const MESES = [
  'Enero',
  'Febrero',
  'Marzo',
  'Abril',
  'Mayo',
  'Junio',
  'Julio',
  'Agosto',
  'Septiembre',
  'Octubre',
  'Noviembre',
  'Diciembre',
]
const CICLOS = ['Enero – junio', 'Agosto – diciembre']
const HOY = () => new Date().toLocaleDateString('sv-SE') // AAAA-MM-DD en hora local

/** Mes o ciclo (lista) y año (número): dos controles, iguales en todos los navegadores. */
function MesAnio({ campo, valor, error, onChange }: Omit<Props, 'duracion'>) {
  const [que, opciones] = campo.tipo === 'ciclo' ? ['Ciclo', CICLOS] : ['Mes', MESES]
  const [anio = '', mes = ''] = valor.split('-')
  const juntar = (a: string, m: string) => (a || m ? `${a}-${m}` : '')
  return (
    <div role="group" aria-label={campo.etiqueta} className="mes-anio">
      <span>
        {campo.etiqueta}
        {!campo.requerido && <span className="ayuda"> (opcional)</span>}
      </span>
      <div className="mes-anio-controles">
        <select
          aria-label={`${campo.etiqueta}: ${que.toLowerCase()}`}
          required={campo.requerido}
          value={mes}
          onChange={(e) => onChange(juntar(anio, e.target.value))}
        >
          <option value="">{que}…</option>
          {opciones.map((nombre, i) => (
            <option key={nombre} value={String(i + 1).padStart(que === 'Mes' ? 2 : 1, '0')}>
              {nombre}
            </option>
          ))}
        </select>
        <input
          type="number"
          aria-label={`${campo.etiqueta}: año`}
          placeholder="Año"
          min={1950}
          max={ANIO_MAX}
          step={1}
          inputMode="numeric"
          required={campo.requerido}
          value={anio}
          onChange={(e) => onChange(juntar(e.target.value, mes))}
        />
      </div>
      {error && <span className="error">{error}</span>}
    </div>
  )
}

/** Las vacaciones validadas del semestre de la fecha de expedición (pueden ser varias). */
function Vacaciones({ fecha }: { fecha: string }) {
  const { datos, error } = useDatos<{ texto: string }>(
    `/vacaciones/?fecha=${fecha}`,
    'No se pudo consultar el periodo vacacional.',
  )
  return (
    <div className="campo-automatico" role="group" aria-label="Periodo vacacional">
      <span>Periodo vacacional</span>
      <strong>{datos ? datos.texto || 'Ninguno validado' : '…'}</strong>
      <span className="ayuda">
        Los que el administrador validó para ese semestre; sin ninguno, el documento sale sin él.
      </span>
      {error && <span className="error">{error}</span>}
    </div>
  )
}

/** Dibuja el control adecuado para un campo propio del tipo de documento. */
export default function CampoDinamico(props: Props) {
  const { campo, valor, duracion, fecha, error, fijo, futuro, onChange } = props
  if (campo.tipo === 'periodo') {
    // No se captura: el sistema lo calcula con la fecha de expedición.
    return (
      <div className="campo-automatico" role="group" aria-label="Periodo escolar">
        <span>Periodo escolar</span>
        <strong>{periodoEscolar(fecha ?? HOY())}</strong>
        <span className="ayuda">Se pone solo, según la fecha de expedición del documento.</span>
      </div>
    )
  }
  if (campo.tipo === 'vacaciones') {
    return <Vacaciones fecha={fecha ?? HOY()} />
  }
  if (fijo) {
    return (
      <label>
        {campo.etiqueta}
        <input
          readOnly
          value={campo.tipo === 'semestre' && duracion ? `${valor} de ${duracion}` : valor}
        />
        {error && <span className="error">{error}</span>}
      </label>
    )
  }
  if (campo.tipo === 'mes_anio' || campo.tipo === 'ciclo') {
    return <MesAnio campo={campo} valor={valor} error={error} onChange={onChange} />
  }
  const comun = { required: campo.requerido, value: valor }
  let control
  switch (campo.tipo) {
    case 'parrafo':
      control = <textarea rows={3} {...comun} onChange={(e) => onChange(e.target.value)} />
      break
    case 'fecha':
      control = (
        <input
          type="date"
          max={futuro ? undefined : HOY()}
          {...comun}
          onChange={(e) => onChange(e.target.value)}
        />
      )
      break
    case 'numero':
      control = (
        <input
          type="number"
          step="any"
          inputMode="decimal"
          {...comun}
          onChange={(e) => onChange(e.target.value)}
        />
      )
      break
    case 'promedio':
      control = (
        <input
          type="number"
          min={0}
          max={100}
          step="0.01"
          inputMode="decimal"
          {...comun}
          onChange={(e) => onChange(e.target.value)}
        />
      )
      break
    case 'anio':
      control = (
        <input
          type="number"
          min={1950}
          max={ANIO_MAX}
          step={1}
          inputMode="numeric"
          {...comun}
          onChange={(e) => onChange(e.target.value)}
        />
      )
      break
    case 'eleccion':
      control = (
        <select {...comun} onChange={(e) => onChange(e.target.value)}>
          <option value="">Selecciona…</option>
          {campo.opciones.map((o) => (
            <option key={o} value={o}>
              {o}
            </option>
          ))}
        </select>
      )
      break
    case 'semestre': {
      const total = duracion ?? 0
      control = (
        <select {...comun} disabled={!duracion} onChange={(e) => onChange(e.target.value)}>
          <option value="">{duracion ? 'Selecciona…' : 'Elige primero carrera y plan'}</option>
          {Array.from({ length: total }, (_, i) => i + 1).map((n) => (
            <option key={n} value={n}>
              {n} de {total}
            </option>
          ))}
        </select>
      )
      break
    }
    default:
      control = <input {...comun} onChange={(e) => onChange(e.target.value)} />
  }

  return (
    <label>
      {campo.etiqueta}
      {!campo.requerido && <span className="ayuda"> (opcional)</span>}
      {control}
      {error && <span className="error">{error}</span>}
    </label>
  )
}

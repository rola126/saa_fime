import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import type { CargaEmpleados, Carrera, Equivalentes, Materia } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import CargarExcel from '../components/CargarExcel'
import ElegirPlan from '../components/ElegirPlan'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, Casilla, MarcoDeFormulario } from '../components/administracion/Formulario'

/** Las materias de cada plan por semestre, a mano o desde Excel. */
export default function Materias() {
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const arma = perfil?.es_admin || perfil?.permisos?.arma_horarios === true
  const [plan, setPlan] = useState('')
  const [editando, setEditando] = useState<Materia | 'nueva' | null>(null)
  const carreras = useDatos<Carrera[]>('/carreras/', 'No se pudieron cargar las carreras.')
  const { datos, error, recargar } = useDatos<Materia[]>(
    plan ? `/horarios/materias/?plan=${plan}` : null,
    'No se pudieron cargar las materias.',
  )
  const equivalentes = useDatos<Equivalentes>(
    '/horarios/equivalentes/',
    'No se pudieron cargar las materias equivalentes.',
  )
  const faltan = equivalentes.datos?.por_revisar.length ?? 0
  /** En qué otros planes está, si ya se dijo que es la misma. */
  const tambienEn = (m: Materia) =>
    (equivalentes.datos?.juntas.find((c) => c.some((otra) => otra.id === m.id)) ?? [])
      .filter((otra) => otra.id !== m.id)
      .map((otra) => otra.plan_texto)
      .join('; ')
  // Al cambiar de plan se conservan un momento las del anterior: no se muestran.
  const materias = datos?.filter((m) => String(m.plan) === plan) ?? []
  const semestres = [...new Set(materias.map((m) => m.semestre))]

  function guardado(texto: string) {
    setEditando(null)
    avisar(texto)
    recargar()
    equivalentes.recargar()
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Materias</h1>
        {arma && plan && (
          <button className="btn" onClick={() => setEditando('nueva')}>
            Agregar materia
          </button>
        )}
      </div>
      <p className="ayuda">
        Las de cada plan, por semestre. HT son las horas de teoría a la semana y HP, las de
        práctica.
      </p>
      <div className="herramientas">
        <label>
          Carrera y plan
          <ElegirPlan carreras={carreras.datos ?? []} valor={plan} onCambio={setPlan} />
        </label>
      </div>
      {(error || carreras.error || equivalentes.error) && (
        <p className="error">{error || carreras.error || equivalentes.error}</p>
      )}
      {arma && faltan > 0 && (
        <p className="aviso">
          {faltan === 1 ? 'Una materia se llama' : `${faltan} materias se llaman`} igual en otro
          plan. <Link to="/equivalentes">Di si {faltan === 1 ? 'es' : 'son'} la misma</Link>.
        </p>
      )}
      {arma && plan && (
        <CargarExcel<CargaEmpleados>
          key={plan}
          que="materias"
          ruta="/horarios/materias/"
          con={{ plan }}
          onCargado={(r) =>
            guardado(
              `Materias: ${r.nuevos} nuevas, ${r.actualizados} actualizadas, ${r.sin_cambios} sin cambios.`,
            )
          }
        >
          Sirve el «Formato de plan de estudios» de la Facultad o este machote: una materia por
          renglón. En las optativas, escribe «Optativa» en la columna Observaciones. La que ya está
          se actualiza por su clave; ninguna se borra.
        </CargarExcel>
      )}
      {semestres.map((s) => {
        const suyas = materias.filter((m) => m.semestre === s)
        const fijas = suyas.filter((m) => !m.optativa)
        const optativas = suyas.length - fijas.length
        return (
          <section key={s} aria-label={`Semestre ${s}`}>
            <h2>
              {s}.º semestre{' '}
              <small>
                {fijas.reduce((n, m) => n + m.horas, 0)} h
                {optativas > 0 && ` y ${optativas} ${optativas === 1 ? 'optativa' : 'optativas'}`}
              </small>
            </h2>
            <ul className="derivaciones">
              {suyas.map((m) => (
                <li key={m.id}>
                  {arma ? (
                    <button className="como-enlace" onClick={() => setEditando(m)}>
                      {m.nombre}
                    </button>
                  ) : (
                    <strong>{m.nombre}</strong>
                  )}
                  <span>{m.horas} h</span>
                  <span className="entero">
                    {m.clave}, HT {m.horas_teoria}, HP {m.horas_practica}
                    {m.optativa && ', optativa'}
                  </span>
                  {tambienEn(m) && <span className="entero">También en {tambienEn(m)}</span>}
                </li>
              ))}
            </ul>
          </section>
        )
      })}
      {plan && datos && materias.length === 0 && (
        <p className="vacio">Este plan todavía no tiene materias.</p>
      )}
      {editando && (
        <FormMateria
          plan={plan}
          materia={editando === 'nueva' ? null : editando}
          onGuardado={guardado}
          onCancelar={() => setEditando(null)}
        />
      )}
    </>
  )
}

interface FormMateriaProps {
  plan: string
  materia: Materia | null
  onGuardado: (aviso: string) => void
  onCancelar: () => void
}

function FormMateria({ plan, materia, onGuardado, onCancelar }: FormMateriaProps) {
  const [datos, setDatos] = useState({
    clave: materia?.clave ?? '',
    nombre: materia?.nombre ?? '',
    semestre: String(materia?.semestre ?? ''),
    horas_teoria: String(materia?.horas_teoria ?? ''),
    horas_practica: String(materia?.horas_practica ?? '0'),
  })
  const [optativa, setOptativa] = useState(materia?.optativa ?? false)
  const [errores, setErrores] = useState<ErroresDeFormulario>({ general: '', campos: {} })
  const [guardando, setGuardando] = useState(false)
  const poner = (campo: keyof typeof datos, valor: string) => setDatos({ ...datos, [campo]: valor })

  async function hacer(accion: () => Promise<unknown>, aviso: string) {
    setGuardando(true)
    try {
      await accion()
      onGuardado(aviso)
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  const numero = (campo: 'semestre' | 'horas_teoria' | 'horas_practica', etiqueta: string) => (
    <Campo etiqueta={etiqueta} error={errores.campos[campo]}>
      <input
        type="number"
        min={campo === 'semestre' ? 1 : 0}
        max={20}
        value={datos[campo]}
        onChange={(e) => poner(campo, e.target.value)}
        required
      />
    </Campo>
  )

  return (
    <MarcoDeFormulario
      titulo={materia ? `Editar ${materia.nombre}` : 'Agregar materia'}
      onSubmit={() =>
        void hacer(
          () =>
            materia
              ? api.patch(`/horarios/materias/${materia.id}/`, { ...datos, optativa })
              : api.post('/horarios/materias/', { ...datos, optativa, plan }),
          `Se guardó «${datos.nombre.trim()}».`,
        )
      }
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general}
    >
      <Campo etiqueta="Clave" error={errores.campos.clave}>
        <input
          value={datos.clave}
          maxLength={20}
          autoComplete="off"
          onChange={(e) => poner('clave', e.target.value.toUpperCase())}
          required
        />
      </Campo>
      <Campo etiqueta="Nombre" error={errores.campos.nombre}>
        <input
          value={datos.nombre}
          maxLength={160}
          onChange={(e) => poner('nombre', e.target.value)}
          required
        />
      </Campo>
      {numero('semestre', 'Semestre')}
      {numero('horas_teoria', 'Horas de teoría a la semana (HT)')}
      {numero('horas_practica', 'Horas de práctica a la semana (HP)')}
      <Casilla
        etiqueta="Es optativa"
        ayuda="Al abrir un grupo se pregunta si la lleva."
        marcada={optativa}
        onCambio={setOptativa}
      />
      {materia && (
        <button
          type="button"
          className="btn pequeno secundario"
          disabled={guardando}
          onClick={() =>
            void hacer(
              () => api.delete(`/horarios/materias/${materia.id}/`),
              `Se quitó «${materia.nombre}».`,
            )
          }
        >
          Quitar la materia
        </button>
      )}
    </MarcoDeFormulario>
  )
}

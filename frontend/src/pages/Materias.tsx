import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api/client'
import { erroresDeFormulario, listaDeErrores, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { guardarArchivo } from '../api/reportes'
import type { CargaEmpleados, Carrera, Materia } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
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
  // Al cambiar de plan se conservan un momento las del anterior: no se muestran.
  const materias = datos?.filter((m) => String(m.plan) === plan) ?? []
  const semestres = [...new Set(materias.map((m) => m.semestre))]

  function guardado(texto: string) {
    setEditando(null)
    avisar(texto)
    recargar()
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
      {(error || carreras.error) && <p className="error">{error || carreras.error}</p>}
      {arma && plan && <Cargar key={plan} plan={plan} onCargado={guardado} />}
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

function Cargar({ plan, onCargado }: { plan: string; onCargado: (aviso: string) => void }) {
  const avisar = useAvisar()
  const [archivo, setArchivo] = useState<File | null>(null)
  const [errores, setErrores] = useState<string[]>([])
  const [cargando, setCargando] = useState(false)
  const entrada = useRef<HTMLInputElement>(null)

  async function descargar() {
    try {
      guardarArchivo(await api.blob('/horarios/materias/machote/'), 'machote_materias.xlsx')
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  async function cargar(e: FormEvent) {
    e.preventDefault()
    if (!archivo) return
    setCargando(true)
    setErrores([])
    try {
      const formulario = new FormData()
      formulario.append('plan', plan)
      formulario.append('archivo', archivo)
      const r = await api.postForm<CargaEmpleados>('/horarios/materias/importar/', formulario)
      setArchivo(null)
      if (entrada.current) entrada.current.value = ''
      onCargado(
        `Materias: ${r.nuevos} nuevas, ${r.actualizados} actualizadas, ${r.sin_cambios} sin cambios.`,
      )
    } catch (err) {
      setErrores(listaDeErrores(err, 'archivo'))
    } finally {
      setCargando(false)
    }
  }

  return (
    <details>
      <summary>Cargar desde Excel</summary>
      <p className="ayuda">
        Sirve el «Formato de plan de estudios» de la Facultad o este machote: una materia por
        renglón. En las optativas, escribe «Optativa» en la columna Observaciones. La que ya está se
        actualiza por su clave; ninguna se borra.
      </p>
      <form className="herramientas" onSubmit={(e) => void cargar(e)}>
        <label>
          Archivo de Excel
          <input
            ref={entrada}
            type="file"
            accept=".xlsx,.xls"
            onChange={(e) => {
              setArchivo(e.target.files?.[0] ?? null)
              setErrores([])
            }}
          />
        </label>
        <button className="btn" disabled={!archivo || cargando}>
          {cargando ? 'Cargando…' : 'Cargar materias'}
        </button>
        <button className="btn secundario" type="button" onClick={() => void descargar()}>
          Descargar machote
        </button>
      </form>
      {errores.length > 0 && (
        <ul className="errores-texto" role="alert">
          {errores.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      )}
    </details>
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

import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import type { HoraPlaneada, Planeacion } from '../api/types'
import { useDatos } from '../api/useDatos'
import CargarExcel from '../components/CargarExcel'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, MarcoDeFormulario } from '../components/administracion/Formulario'
import { avanceDe } from '../utils/planeacion'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }

/** Lo que PRODEP pide de cada clase, con un ejemplo de cómo se llena. */
const PARTES = [
  ['tema', 'Tema y subtemas', 'Ej. Tipos de funciones y su representación'],
  [
    'objetivo',
    'Objetivo de aprendizaje',
    'Ej. Al concluir la clase, distingue los tipos de funciones y determina su dominio y rango.',
  ],
  [
    'metodologia',
    'Cómo se va a aprender',
    'Ej. Ejemplos con gráficas y luego ejercicios en equipo',
  ],
  [
    'evaluacion',
    'Cómo se evalúa esta clase',
    'Ej. Participación, y al cierre un conjunto de ejercicios',
  ],
  [
    'recursos',
    'Recursos y bibliografía',
    'Ej. Stewart, Cálculo de una variable, tema 1.1. GeoGebra',
  ],
] as const

const VACIA = { tema: '', objetivo: '', metodologia: '', evaluacion: '', recursos: '' }

/** Una planeación: primero su carta descriptiva y luego cada hora del semestre. */
export default function MiPlaneacion() {
  const { id } = useParams()
  const avisar = useAvisar()
  const ruta = `/horarios/planeaciones/${id}/`
  const { datos, error, recargar, modificar } = useDatos<Planeacion>(
    ruta,
    'No se pudo cargar tu planeación.',
  )
  const [hora, setHora] = useState(0)

  if (error) return <p className="error">{error}</p>
  if (!datos) return <p className="vacio">Cargando…</p>

  const semanas = Array.from({ length: datos.total / datos.a_la_semana }, (_, s) =>
    Array.from({ length: datos.a_la_semana }, (_, h) => s * datos.a_la_semana + h + 1),
  )
  const planeada = (n: number) => datos.horas.find((h) => h.numero === n)
  const completa = (n: number) => {
    const suya = planeada(n)
    return suya !== undefined && PARTES.every(([campo]) => suya[campo])
  }

  return (
    <>
      <p>
        <Link to="/mis-planeaciones">← Mis planeaciones</Link>
      </p>
      <div className="encabezado-seccion">
        <h1>{datos.nombre}</h1>
        <button
          className="btn secundario"
          onClick={() => abrirArchivo(`${ruta}pdf/`).catch((e) => avisar(mensajeDePdf(e), 'error'))}
        >
          Ver PDF
        </button>
      </div>
      <p className="ayuda">
        {datos.periodo_texto}. {datos.programas.join(', ')}. {datos.a_la_semana} horas a la semana,{' '}
        {datos.total} en total. Estos datos se ponen solos en el PDF.
      </p>
      <p role="status">{avanceDe(datos)}</p>
      <Carta key={datos.id} de={datos} ruta={ruta} onGuardada={(nueva) => modificar(() => nueva)} />
      <h2>Planeación, hora por hora</h2>
      <CargarExcel<{ horas: number }>
        que="horas"
        ruta={ruta}
        onCargado={(r) => {
          avisar(`Se cargaron ${r.horas} ${r.horas === 1 ? 'hora' : 'horas'}.`)
          recargar()
        }}
      >
        El machote trae un renglón por cada hora, con lo que ya escribiste. Para no empezar de cero,
        sube el del semestre pasado o el que te pase otro docente: lo que traiga reemplaza lo que
        haya en esas horas, y las que vengan vacías se quedan como están.
      </CargarExcel>
      {semanas.map((horas, s) => {
        const hechas = horas.filter(completa).length
        return (
          <details key={horas[0]} className="mes" open={s === 0 || undefined}>
            <summary>
              <strong>Semana {s + 1}</strong>
              <span>
                {hechas} de {horas.length} horas
              </span>
            </summary>
            <ul className="derivaciones">
              {horas.map((n) => (
                <li key={n}>
                  <button className="como-enlace" onClick={() => setHora(n)}>
                    Hora {n}
                  </button>
                  <span>{completa(n) ? 'Lista' : planeada(n) ? 'Le falta algo' : ''}</span>
                  <span className="entero">{planeada(n)?.tema || 'Sin tema'}</span>
                </li>
              ))}
            </ul>
          </details>
        )
      })}
      {hora > 0 && (
        <FormHora
          key={hora}
          numero={hora}
          total={datos.total}
          de={planeada(hora) ?? VACIA}
          anterior={planeada(hora - 1)}
          ruta={ruta}
          onGuardada={(nueva) => {
            modificar(() => nueva)
            avisar(`Se guardó la hora ${hora}.`)
            setHora(hora < datos.total ? hora + 1 : 0)
          }}
          onCerrar={() => setHora(0)}
        />
      )}
    </>
  )
}

interface CartaProps {
  de: Planeacion
  ruta: string
  onGuardada: (nueva: Planeacion) => void
}

function Carta({ de, ruta, onGuardada }: CartaProps) {
  const avisar = useAvisar()
  const [objetivo, setObjetivo] = useState(de.objetivo)
  const [metodologia, setMetodologia] = useState(de.metodologia)
  const [recursos, setRecursos] = useState(de.recursos)
  const [criterios, setCriterios] = useState(
    [...de.evaluacion, { que: '', porciento: '' }].map((c) => ({
      que: c.que,
      porciento: String(c.porciento),
    })),
  )
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)
  const suma = criterios.reduce((total, c) => total + (Number(c.porciento) || 0), 0)

  const cambiar = (i: number, cambio: Partial<(typeof criterios)[number]>) =>
    setCriterios(criterios.map((c, j) => (j === i ? { ...c, ...cambio } : c)))

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    try {
      const evaluacion = criterios.filter((c) => c.que.trim() || c.porciento)
      onGuardada(await api.patch<Planeacion>(ruta, { objetivo, metodologia, recursos, evaluacion }))
      avisar('Se guardó tu carta descriptiva.')
    } catch (e) {
      setErrores(erroresDeFormulario(e))
    } finally {
      setGuardando(false)
    }
  }

  return (
    <details className="mes" open={!de.carta || undefined}>
      <summary>
        <strong>Carta descriptiva</strong>
        <span>{de.carta ? 'Lista' : 'Le falta algo'}</span>
      </summary>
      <form
        className="edicion-campos"
        aria-label="Carta descriptiva"
        onSubmit={(e) => {
          e.preventDefault()
          void guardar()
        }}
      >
        <Campo
          etiqueta="Objetivos de aprendizaje"
          ayuda="Qué logrará el estudiante al final del curso. Que sea claro y se pueda medir."
          error={errores.campos.objetivo}
        >
          <textarea
            rows={4}
            maxLength={3000}
            value={objetivo}
            onChange={(e) => setObjetivo(e.target.value)}
          />
        </Campo>
        <Campo
          etiqueta="Metodología de enseñanza"
          ayuda="Cómo se va a aprender: clases teóricas, problemas, proyectos…"
          error={errores.campos.metodologia}
        >
          <textarea
            rows={3}
            maxLength={3000}
            value={metodologia}
            onChange={(e) => setMetodologia(e.target.value)}
          />
        </Campo>
        <fieldset>
          <legend>Criterios de evaluación</legend>
          {criterios.map((c, i) => (
            <div className="criterio" key={i}>
              <input
                aria-label={`Criterio ${i + 1}`}
                placeholder={i === 0 ? 'Ej. Exámenes' : 'Ej. Proyecto'}
                maxLength={100}
                value={c.que}
                onChange={(e) => cambiar(i, { que: e.target.value })}
              />
              <input
                aria-label={`Porcentaje del criterio ${i + 1}`}
                type="number"
                min={1}
                max={100}
                placeholder="%"
                value={c.porciento}
                onChange={(e) => cambiar(i, { porciento: e.target.value })}
              />
              <button
                type="button"
                className="como-enlace"
                aria-label={`Quitar el criterio ${i + 1}`}
                onClick={() => setCriterios(criterios.filter((_, j) => j !== i))}
              >
                Quitar
              </button>
            </div>
          ))}
          {criterios.length < 10 && (
            <button
              type="button"
              className="como-enlace"
              onClick={() => setCriterios([...criterios, { que: '', porciento: '' }])}
            >
              Agregar otro
            </button>
          )}
          <p className="ayuda">Suman {suma} %: deben sumar 100.</p>
          {errores.campos.evaluacion && (
            <p className="error" role="alert">
              {errores.campos.evaluacion}
            </p>
          )}
        </fieldset>
        <Campo
          etiqueta="Recursos y bibliografía"
          ayuda="Libros, lecturas, plataformas, programas y por dónde te comunicas con el grupo."
          error={errores.campos.recursos}
        >
          <textarea
            rows={3}
            maxLength={3000}
            value={recursos}
            onChange={(e) => setRecursos(e.target.value)}
          />
        </Campo>
        {errores.general && (
          <p className="error" role="alert">
            {errores.general}
          </p>
        )}
        <p>
          <button className="btn" disabled={guardando}>
            {guardando ? 'Guardando…' : 'Guardar la carta'}
          </button>
        </p>
      </form>
    </details>
  )
}

type Textos = typeof VACIA

interface HoraProps {
  numero: number
  total: number
  de: Textos
  anterior?: HoraPlaneada
  ruta: string
  onGuardada: (nueva: Planeacion) => void
  onCerrar: () => void
}

function FormHora({ numero, total, de, anterior, ruta, onGuardada, onCerrar }: HoraProps) {
  const [textos, setTextos] = useState<Textos>(de)
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)
  const cambio = PARTES.some(([campo]) => textos[campo] !== de[campo])

  async function guardar() {
    setGuardando(true)
    try {
      onGuardada(await api.post<Planeacion>(`${ruta}hora/`, { ...textos, numero }))
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={`Hora ${numero} de ${total}`}
      onSubmit={() => void guardar()}
      onCancelar={() => {
        if (!cambio || window.confirm('¿Cerrar sin guardar esta hora?')) onCerrar()
      }}
      guardando={guardando}
      general={errores.general}
      boton={numero < total ? 'Guardar y seguir' : 'Guardar'}
    >
      {anterior && (
        <p>
          <button
            type="button"
            className="como-enlace"
            onClick={() => {
              const { numero: _, ...copia } = anterior
              setTextos(copia)
            }}
          >
            Copiar lo de la hora {numero - 1}
          </button>
        </p>
      )}
      {PARTES.map(([campo, etiqueta, ejemplo]) => (
        <Campo key={campo} etiqueta={etiqueta} error={errores.campos[campo]}>
          <textarea
            rows={3}
            maxLength={1000}
            placeholder={ejemplo}
            value={textos[campo]}
            onChange={(e) => setTextos({ ...textos, [campo]: e.target.value })}
          />
        </Campo>
      ))}
    </MarcoDeFormulario>
  )
}

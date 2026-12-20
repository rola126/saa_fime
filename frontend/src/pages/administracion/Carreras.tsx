import { useMemo, useState } from 'react'
import { api } from '../../api/client'
import { erroresDeFormulario, primerMensaje } from '../../api/errores'
import type { ErroresDeFormulario } from '../../api/errores'
import type { CarreraGestion, PlanGestion } from '../../api/types'
import { useDatos } from '../../api/useDatos'
import { useAvisar } from '../../components/administracion/contextoAvisos'
import { Campo, Casilla, MarcoDeFormulario } from '../../components/administracion/Formulario'
import Interruptor from '../../components/administracion/Interruptor'
import { contiene } from '../../utils/texto'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }

/** Lo que se está editando: una carrera (nueva o existente) o un plan de una carrera. */
type Edicion =
  | { que: 'carrera'; carrera: CarreraGestion | null }
  | { que: 'plan'; carrera: CarreraGestion; plan: PlanGestion | null }

export default function Carreras() {
  const avisar = useAvisar()
  const { datos, error, recargar, modificar } = useDatos<CarreraGestion[]>(
    '/gestion/carreras/',
    'No se pudo cargar el catálogo de carreras.',
    60_000,
  )
  const [edicion, setEdicion] = useState<Edicion | null>(null)
  const [busqueda, setBusqueda] = useState('')

  const visibles = useMemo(
    () =>
      (datos ?? []).filter(
        (c) =>
          !busqueda.trim() ||
          contiene(`${c.nombre} ${c.siglas} ${c.planes.map((p) => p.clave).join(' ')}`, busqueda),
      ),
    [datos, busqueda],
  )

  const planes = datos?.reduce((n, c) => n + c.planes.length, 0) ?? 0

  /** Cambia un interruptor al instante; si el servidor lo rechaza, vuelve a como estaba. */
  async function interruptor<T extends { id: number }>(
    ruta: string,
    antes: T,
    cambio: Partial<T>,
    actualizar: (nuevo: T) => void,
    mensaje: string,
  ) {
    actualizar({ ...antes, ...cambio })
    try {
      actualizar(await api.patch<T>(ruta, cambio))
      avisar(mensaje)
    } catch (e) {
      actualizar(antes)
      avisar(primerMensaje(e), 'error')
    }
  }

  const cambiarCarrera = (c: CarreraGestion, activa: boolean) =>
    interruptor(
      `/gestion/carreras/${c.id}/`,
      c,
      { activa },
      (n) => modificar((l) => l.map((x) => (x.id === c.id ? { ...n, planes: x.planes } : x))),
      activa ? `«${c.nombre}» se ofrece de nuevo.` : `«${c.nombre}» ya no se ofrece al emitir.`,
    )

  const cambiarPlan = (c: CarreraGestion, p: PlanGestion, activo: boolean) =>
    interruptor(
      `/gestion/planes/${p.id}/`,
      p,
      { activo },
      (n) =>
        modificar((l) =>
          l.map((x) =>
            x.id === c.id ? { ...x, planes: x.planes.map((y) => (y.id === p.id ? n : y)) } : x,
          ),
        ),
      activo ? `El plan ${p.clave} se ofrece de nuevo.` : `El plan ${p.clave} ya no se ofrece.`,
    )

  function guardado(texto: string) {
    setEdicion(null)
    avisar(texto)
    recargar()
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h2>Carreras y planes de estudio</h2>
        <button className="btn" onClick={() => setEdicion({ que: 'carrera', carrera: null })}>
          Nueva carrera
        </button>
      </div>
      <p className="ayuda">
        Una carrera o un plan <strong>apagado</strong> ya no se ofrece al emitir documentos nuevos
        (salvo en los tipos que aceptan egresados); los ya emitidos no cambian. Nada se borra. La
        duración del plan es la que usan los documentos nuevos.
      </p>
      {error && <p className="error">{error}</p>}
      {datos && (
        <>
          <div className="herramientas">
            <input
              type="search"
              placeholder="Buscar carrera, siglas o clave de plan"
              aria-label="Buscar carreras"
              value={busqueda}
              onChange={(e) => setBusqueda(e.target.value)}
            />
            <span className="ayuda">
              {datos.length} carreras · {planes} planes
            </span>
          </div>
          {visibles.map((c) => (
            <section
              key={c.id}
              className={c.activa ? 'bloque' : 'bloque apagado'}
              aria-label={c.nombre}
            >
              <div className="bloque-titulo">
                <h3>
                  {c.siglas && <span className="clave">{c.siglas}</span>} {c.nombre}
                </h3>
                <span className="acciones">
                  <span className="fila-interruptor">
                    <Interruptor
                      activo={c.activa}
                      etiqueta={`Carrera activa: ${c.nombre}`}
                      onCambio={(a) => void cambiarCarrera(c, a)}
                    />
                    <span className="ayuda">{c.activa ? 'Activa' : 'Inactiva'}</span>
                  </span>
                  <button
                    className="btn pequeno secundario"
                    aria-label={`Editar la carrera ${c.nombre}`}
                    onClick={() => setEdicion({ que: 'carrera', carrera: c })}
                  >
                    Editar
                  </button>
                  <button
                    className="btn pequeno secundario"
                    aria-label={`Agregar un plan a ${c.nombre}`}
                    onClick={() => setEdicion({ que: 'plan', carrera: c, plan: null })}
                  >
                    + Plan
                  </button>
                </span>
              </div>
              {c.planes.length === 0 ? (
                <p className="ayuda">Sin planes: no se podrán emitir documentos a esta carrera.</p>
              ) : (
                <ul className="filas compactas">
                  {c.planes.map((p) => (
                    <li key={p.id} className={p.activo ? 'fila' : 'fila apagada'}>
                      <div className="fila-datos">
                        <strong>Plan {p.clave}</strong>
                        <span className="ayuda"> · {p.duracion_semestres} semestres</span>
                      </div>
                      <span className="fila-interruptor">
                        <Interruptor
                          activo={p.activo}
                          etiqueta={`Plan ${p.clave} activo en ${c.nombre}`}
                          onCambio={(a) => void cambiarPlan(c, p, a)}
                        />
                        <span className="ayuda">{p.activo ? 'Activo' : 'Inactivo'}</span>
                      </span>
                      <button
                        className="btn pequeno secundario"
                        aria-label={`Editar el plan ${p.clave} de ${c.nombre}`}
                        onClick={() => setEdicion({ que: 'plan', carrera: c, plan: p })}
                      >
                        Editar
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          ))}
          {visibles.length === 0 && <p>Ninguna carrera coincide con la búsqueda.</p>}
        </>
      )}
      {edicion?.que === 'carrera' && (
        <FormCarrera
          key={edicion.carrera?.id ?? 'nueva'}
          carrera={edicion.carrera}
          onGuardado={guardado}
          onCancelar={() => setEdicion(null)}
        />
      )}
      {edicion?.que === 'plan' && (
        <FormPlan
          key={edicion.plan?.id ?? `nuevo-${edicion.carrera.id}`}
          carrera={edicion.carrera}
          plan={edicion.plan}
          onGuardado={guardado}
          onCancelar={() => setEdicion(null)}
        />
      )}
    </>
  )
}

interface FormCarreraProps {
  carrera: CarreraGestion | null
  onGuardado: (aviso: string) => void
  onCancelar: () => void
}

function FormCarrera({ carrera, onGuardado, onCancelar }: FormCarreraProps) {
  const [nombre, setNombre] = useState(carrera?.nombre ?? '')
  const [siglas, setSiglas] = useState(carrera?.siglas ?? '')
  const [activa, setActiva] = useState(carrera?.activa ?? true)
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    const datos = { nombre: nombre.trim(), siglas: siglas.trim(), activa }
    try {
      if (carrera) await api.patch(`/gestion/carreras/${carrera.id}/`, datos)
      else await api.post('/gestion/carreras/', datos)
      onGuardado(
        carrera
          ? `Se guardó la carrera «${datos.nombre}».`
          : `Se creó la carrera «${datos.nombre}».`,
      )
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={carrera ? `Editar la carrera ${carrera.nombre}` : 'Nueva carrera'}
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general}
    >
      <Campo
        etiqueta="Nombre"
        error={errores.campos.nombre}
        ayuda={
          carrera ? 'Si lo cambias, los alumnos ya registrados pasan al nombre nuevo.' : undefined
        }
      >
        <input value={nombre} onChange={(e) => setNombre(e.target.value)} required />
      </Campo>
      <Campo etiqueta="Siglas" error={errores.campos.siglas}>
        <input value={siglas} maxLength={10} onChange={(e) => setSiglas(e.target.value)} />
      </Campo>
      <Casilla
        etiqueta="Carrera activa"
        marcada={activa}
        onCambio={setActiva}
        error={errores.campos.activa}
        ayuda="Si la desmarcas, ya no se ofrece al emitir documentos nuevos."
      />
    </MarcoDeFormulario>
  )
}

interface FormPlanProps {
  carrera: CarreraGestion
  plan: PlanGestion | null
  onGuardado: (aviso: string) => void
  onCancelar: () => void
}

function FormPlan({ carrera, plan, onGuardado, onCancelar }: FormPlanProps) {
  const [clave, setClave] = useState(plan?.clave ?? '')
  const [duracion, setDuracion] = useState(String(plan?.duracion_semestres ?? ''))
  const [activo, setActivo] = useState(plan?.activo ?? true)
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    const datos = { duracion_semestres: Number(duracion), activo }
    try {
      if (plan) await api.patch(`/gestion/planes/${plan.id}/`, datos)
      else
        await api.post('/gestion/planes/', { ...datos, carrera: carrera.id, clave: clave.trim() })
      onGuardado(
        plan
          ? `Se guardó el plan ${plan.clave} de ${carrera.nombre}.`
          : `Se agregó el plan ${clave.trim()} a ${carrera.nombre}.`,
      )
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={
        plan
          ? `Editar el plan ${plan.clave} de ${carrera.nombre}`
          : `Nuevo plan de ${carrera.nombre}`
      }
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general}
    >
      <Campo
        etiqueta="Clave del plan"
        error={errores.campos.clave}
        ayuda={plan ? 'La clave no se puede cambiar; crea un plan nuevo.' : 'Ej. 966, A05.'}
      >
        <input
          value={clave}
          maxLength={20}
          onChange={(e) => setClave(e.target.value)}
          disabled={plan !== null}
          required
        />
      </Campo>
      <Campo etiqueta="Duración (semestres)" error={errores.campos.duracion_semestres}>
        <input
          type="number"
          min={1}
          max={20}
          value={duracion}
          onChange={(e) => setDuracion(e.target.value)}
          required
        />
      </Campo>
      <Casilla
        etiqueta="Plan activo"
        marcada={activo}
        onCambio={setActivo}
        error={errores.campos.activo}
        ayuda="Déjalo activo mientras haya alumnos en curso; desmárcalo cuando ya no queden."
      />
    </MarcoDeFormulario>
  )
}

import { useState } from 'react'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import type { Academia, AcademiasDeSemestre, ReunionDeAcademia } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import MisReuniones from '../components/MisReuniones'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, MarcoDeFormulario } from '../components/administracion/Formulario'
import { comoCampo, cuandoEs } from '../utils/fecha'
import { contiene } from '../utils/texto'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }

/** Lo que está abierto a la derecha. */
type Abierto =
  | { que: 'academia'; academia: Academia | null }
  | { que: 'reunion'; academia: Academia; reunion: ReunionDeAcademia | null }
  | { que: 'lista'; reunion: ReunionDeAcademia }

/** Las academias, sus reuniones, quién va y qué se acordó. */
export default function Academias() {
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const arma = perfil?.es_admin || perfil?.permisos?.coordina_docentes === true
  const [abierto, setAbierto] = useState<Abierto | null>(null)
  const error = 'No se pudieron cargar las academias.'
  const [elegido, setElegido] = useState('')
  const [trayendo, setTrayendo] = useState(false)
  const todas = useDatos<AcademiasDeSemestre>(
    `/docentes/academias/${elegido && `?periodo=${elegido}`}`,
    error,
  )
  const mias = useDatos<ReunionDeAcademia[]>('/docentes/mio/reuniones/', error)
  const datos = todas.datos

  function recargar() {
    todas.recargar()
    mias.recargar()
  }

  async function hacer(accion: () => Promise<unknown>, listo: string) {
    try {
      await accion()
      avisar(listo)
      recargar()
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  function quitar(a: Academia) {
    if (!window.confirm(`¿Quitar la academia «${a.nombre}»?`)) return
    void hacer(() => api.delete(`/docentes/academias/${a.id}/`), 'Se quitó la academia.')
  }

  function cancelar(r: ReunionDeAcademia) {
    if (!window.confirm(`¿Cancelar la del ${cuandoEs(r)}? A todos les va a salir cancelada.`)) {
      return
    }
    void hacer(() => api.post(`/docentes/reuniones/${r.id}/cancelar/`, {}), 'Se canceló.')
  }

  async function traer(periodo: string) {
    setTrayendo(true)
    await hacer(
      () => api.post('/docentes/academias/traer/', { periodo }),
      'Ya están. Cambia a quien ya no esté o entre.',
    )
    setTrayendo(false)
  }

  function guardado(mensaje: string) {
    setAbierto(null)
    avisar(mensaje)
    recargar()
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Academias</h1>
        {arma && datos && (
          <button className="btn" onClick={() => setAbierto({ que: 'academia', academia: null })}>
            Agregar academia
          </button>
        )}
      </div>
      <p className="ayuda">
        Quien coordina convoca a la reunión, cada docente dice si va y, al pasar lista, sale la
        minuta para firmar.
      </p>
      {(todas.error || mias.error) && <p className="error">{error}</p>}
      <MisReuniones reuniones={mias.datos ?? []} onCambio={recargar} />
      {datos && datos.periodos.length > 0 && (
        <div className="herramientas">
          <label>
            Semestre
            <select value={datos.periodo} onChange={(e) => setElegido(e.target.value)}>
              {datos.periodos.map((p) => (
                <option key={p.clave} value={p.clave}>
                  {p.texto}
                </option>
              ))}
            </select>
          </label>
        </div>
      )}
      {datos && datos.por_traer.nombres.length > 0 && (
        <div className="aviso">
          <p>
            De {datos.por_traer.de} faltan aquí: {datos.por_traer.nombres.join(', ')}. Al traerlas
            vienen con su gente, y solo cambias a quien ya no esté o entre.
          </p>
          <button
            className="btn secundario"
            disabled={trayendo}
            onClick={() => void traer(datos.periodo)}
          >
            Traer las del semestre anterior
          </button>
        </div>
      )}
      {datos?.academias.length === 0 && (
        <p className="vacio">
          {arma
            ? 'En este semestre todavía no hay ninguna.'
            : 'No estás en ninguna academia. Te agrega quien coordina a los docentes.'}
        </p>
      )}
      {datos?.academias.map((a) => (
        <section key={a.id} aria-label={a.nombre}>
          <div className="encabezado-seccion">
            <h2>{a.nombre}</h2>
            {a.convoca && !datos.termino && (
              <button
                className="btn secundario"
                aria-label={`Convocar a ${a.nombre}`}
                onClick={() => setAbierto({ que: 'reunion', academia: a, reunion: null })}
              >
                Convocar
              </button>
            )}
          </div>
          <p>
            {a.coordina_nombre
              ? `Coordina: ${a.coordina_nombre}. `
              : 'Falta decir quién coordina. '}
            {a.miembros.length} {a.miembros.length === 1 ? 'docente' : 'docentes'}.{' '}
            {arma && (
              <>
                <button
                  className="como-enlace"
                  aria-label={`Cambiar ${a.nombre}`}
                  onClick={() => setAbierto({ que: 'academia', academia: a })}
                >
                  Cambiar
                </button>{' '}
                {a.reuniones.length === 0 && (
                  <button
                    className="como-enlace"
                    aria-label={`Quitar ${a.nombre}`}
                    onClick={() => quitar(a)}
                  >
                    Quitar
                  </button>
                )}
              </>
            )}
          </p>
          {a.reuniones.toReversed().map((r) => (
            <Reunion
              key={r.id}
              r={r}
              convoca={a.convoca}
              onCambiar={() => setAbierto({ que: 'reunion', academia: a, reunion: r })}
              onLista={() => setAbierto({ que: 'lista', reunion: r })}
              onCancelar={() => cancelar(r)}
            />
          ))}
          {a.reuniones.length === 0 && <p className="vacio">Sin reuniones todavía.</p>}
        </section>
      ))}
      {abierto?.que === 'academia' && (
        <FormAcademia
          academia={abierto.academia}
          periodo={datos?.periodo ?? ''}
          onGuardada={() => guardado('Se guardó la academia.')}
          onCancelar={() => setAbierto(null)}
        />
      )}
      {abierto?.que === 'reunion' && (
        <FormReunion
          academia={abierto.academia}
          reunion={abierto.reunion}
          onGuardada={() => guardado('Se guardó la reunión.')}
          onCancelar={() => setAbierto(null)}
        />
      )}
      {abierto?.que === 'lista' && (
        <FormLista
          reunion={abierto.reunion}
          onGuardada={() => guardado('Se pasó lista y está su minuta.')}
          onCancelar={() => setAbierto(null)}
        />
      )}
    </>
  )
}

interface ReunionProps {
  r: ReunionDeAcademia
  convoca: boolean
  onCambiar: () => void
  onLista: () => void
  onCancelar: () => void
}

function Reunion({ r, convoca, onCambiar, onLista, onCancelar }: ReunionProps) {
  const avisar = useAvisar()
  const hoy = comoCampo()
  const abierta = !r.cancelada && !r.folio
  const cuantos = (va: boolean) => r.personas.filter((p) => p.va === va).length
  const estado = r.cancelada
    ? 'Se canceló'
    : r.folio
      ? `Fueron ${r.personas.filter((p) => p.fue).length} de ${r.personas.length}`
      : r.fecha >= hoy
        ? `Van ${cuantos(true)} de ${r.personas.length}`
        : 'Falta pasar lista'
  const mensaje = `Reunión de academia de ${r.academia}: ${cuandoEs(r)}, ${r.lugar}.\n${r.asunto}\nEntra a Academias y di si vas.`

  return (
    <details className="mes">
      <summary>
        <strong>{cuandoEs(r)}</strong>
        <span>{estado}</span>
      </summary>
      <p>{r.lugar}</p>
      <p className="texto-libre">{r.asunto}</p>
      {r.avisos.map((a) => (
        <p key={a} className="aviso">
          {a}
        </p>
      ))}
      {r.folio && (
        <>
          <strong>Qué se trató y qué se acordó</strong>
          <p className="texto-libre">{r.acuerdos}</p>
        </>
      )}
      <ul>
        {r.personas.map((p) => (
          <li key={p.id}>
            {p.nombre}: {r.folio ? (p.fue ? 'fue' : 'no fue') : DIJO[String(p.va)]}
          </li>
        ))}
      </ul>
      <div className="acciones">
        {r.folio && (
          <button
            className="btn secundario"
            onClick={() =>
              abrirArchivo(`/docentes/reuniones/${r.id}/minuta/`).catch((e) =>
                avisar(mensajeDePdf(e), 'error'),
              )
            }
          >
            Ver minuta {r.folio}
          </button>
        )}
        {convoca && !r.cancelada && r.fecha <= hoy && (
          <button className={r.folio ? 'btn secundario' : 'btn'} onClick={onLista}>
            {r.folio ? 'Corregir la lista' : 'Pasar lista'}
          </button>
        )}
        {convoca && abierta && r.fecha >= hoy && (
          <>
            <a
              className="btn secundario"
              href={`https://wa.me/?text=${encodeURIComponent(mensaje)}`}
              target="_blank"
              rel="noreferrer"
            >
              Avisar por WhatsApp
            </a>
            <button className="btn secundario" onClick={onCambiar}>
              Cambiar
            </button>
          </>
        )}
        {convoca && abierta && (
          <button className="btn secundario" onClick={onCancelar}>
            Cancelar la reunión
          </button>
        )}
      </div>
    </details>
  )
}

const DIJO: Record<string, string> = { true: 'sí va', false: 'no puede', null: 'no ha contestado' }

interface FormProps {
  onGuardada: () => void
  onCancelar: () => void
}

/** Guarda y, si algo está mal, lo dice junto a su campo. */
function useGuardar(onGuardada: () => void) {
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)
  async function guardar(accion: () => Promise<unknown>) {
    setGuardando(true)
    try {
      await accion()
      onGuardada()
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }
  return { errores, guardando, guardar }
}

function FormAcademia({
  academia,
  periodo,
  onGuardada,
  onCancelar,
}: FormProps & { academia: Academia | null; periodo: string }) {
  const [nombre, setNombre] = useState(academia?.nombre ?? '')
  const [coordina, setCoordina] = useState(String(academia?.coordina ?? ''))
  const [miembros, setMiembros] = useState(academia?.miembros.map((m) => m.id) ?? [])
  const [busqueda, setBusqueda] = useState('')
  const { errores, guardando, guardar } = useGuardar(onGuardada)
  const { datos, error } = useDatos<{ id: number; nombre: string }[]>(
    '/docentes/',
    'No se pudo cargar la lista de docentes.',
  )

  return (
    <MarcoDeFormulario
      titulo={academia ? 'Cambiar academia' : 'Agregar academia'}
      onSubmit={() => {
        const cuerpo = { nombre, coordina: coordina ? Number(coordina) : null, miembros }
        void guardar(() =>
          academia
            ? api.patch(`/docentes/academias/${academia.id}/`, cuerpo)
            : api.post('/docentes/academias/', { ...cuerpo, periodo }),
        )
      }}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general || error}
    >
      <Campo etiqueta="Nombre" error={errores.campos.nombre}>
        <input
          value={nombre}
          maxLength={120}
          placeholder="Ej. Ciencias Básicas"
          autoComplete="off"
          onChange={(e) => setNombre(e.target.value)}
          required
        />
      </Campo>
      <Campo
        etiqueta="Quién la coordina"
        ayuda="Es quien convoca y pasa lista. También puede hacerlo quien coordina a los docentes."
        error={errores.campos.coordina}
      >
        <select value={coordina} onChange={(e) => setCoordina(e.target.value)}>
          <option value="">Nadie todavía</option>
          {datos?.map((d) => (
            <option key={d.id} value={d.id}>
              {d.nombre}
            </option>
          ))}
        </select>
      </Campo>
      <fieldset>
        <legend>Quiénes la forman ({miembros.length})</legend>
        <p className="ayuda">Solo en este semestre: en los demás queda como estaba.</p>
        <input
          type="search"
          placeholder="Buscar por nombre"
          aria-label="Buscar docentes"
          value={busqueda}
          onChange={(e) => setBusqueda(e.target.value)}
        />
        {datos
          ?.filter((d) => contiene(d.nombre, busqueda))
          .map((d) => (
            <Marcar key={d.id} persona={d} marcados={miembros} onCambio={setMiembros} />
          ))}
      </fieldset>
    </MarcoDeFormulario>
  )
}

interface MarcarProps {
  persona: { id: number; nombre: string }
  marcados: number[]
  onCambio: (marcados: number[]) => void
}

function Marcar({ persona, marcados, onCambio }: MarcarProps) {
  const resto = marcados.filter((id) => id !== persona.id)
  return (
    <label className="casilla-linea materia-por-elegir">
      <input
        type="checkbox"
        checked={marcados.includes(persona.id)}
        onChange={(e) => onCambio(e.target.checked ? [...resto, persona.id] : resto)}
      />
      {persona.nombre}
    </label>
  )
}

function FormReunion({
  academia,
  reunion,
  onGuardada,
  onCancelar,
}: FormProps & { academia: Academia; reunion: ReunionDeAcademia | null }) {
  const [campos, setCampos] = useState({
    fecha: reunion?.fecha ?? '',
    desde: reunion?.desde ?? '',
    hasta: reunion?.hasta ?? '',
    lugar: reunion?.lugar ?? '',
    asunto: reunion?.asunto ?? '',
  })
  const { errores, guardando, guardar } = useGuardar(onGuardada)
  const de = (campo: keyof typeof campos) => ({
    value: campos[campo],
    required: true,
    onChange: (e: { target: { value: string } }) =>
      setCampos({ ...campos, [campo]: e.target.value }),
  })

  return (
    <MarcoDeFormulario
      titulo={`${reunion ? 'Cambiar la reunión' : 'Convocar'}: ${academia.nombre}`}
      onSubmit={() =>
        void guardar(() =>
          reunion
            ? api.patch(`/docentes/reuniones/${reunion.id}/`, campos)
            : api.post(`/docentes/academias/${academia.id}/reuniones/`, campos),
        )
      }
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general}
    >
      <Campo
        etiqueta="Día"
        ayuda={reunion ? 'Si cambias el día o la hora, todos vuelven a contestar.' : undefined}
        error={errores.campos.fecha}
      >
        <input type="date" min={comoCampo()} {...de('fecha')} />
      </Campo>
      <Campo etiqueta="Empieza" error={errores.campos.desde}>
        <input type="time" {...de('desde')} />
      </Campo>
      <Campo etiqueta="Termina" error={errores.campos.hasta}>
        <input type="time" {...de('hasta')} />
      </Campo>
      <Campo etiqueta="Dónde" error={errores.campos.lugar}>
        <input maxLength={120} autoComplete="off" {...de('lugar')} />
      </Campo>
      <Campo
        etiqueta="Qué se va a tratar"
        ayuda="Un punto por renglón. No pongas preguntas de exámenes: esto lo leen todos."
        error={errores.campos.asunto}
      >
        <textarea rows={5} maxLength={2000} {...de('asunto')} />
      </Campo>
    </MarcoDeFormulario>
  )
}

function FormLista({
  reunion,
  onGuardada,
  onCancelar,
}: FormProps & { reunion: ReunionDeAcademia }) {
  // Se empieza con los que dijeron que iban.
  const [fueron, setFueron] = useState(
    reunion.personas.filter((p) => (reunion.folio ? p.fue : p.va)).map((p) => p.id),
  )
  const [acuerdos, setAcuerdos] = useState(reunion.acuerdos)
  const { errores, guardando, guardar } = useGuardar(onGuardada)

  return (
    <MarcoDeFormulario
      titulo={reunion.folio ? 'Corregir la lista' : 'Pasar lista'}
      onSubmit={() =>
        void guardar(() =>
          api.post(`/docentes/reuniones/${reunion.id}/lista/`, { fueron, acuerdos }),
        )
      }
      onCancelar={onCancelar}
      guardando={guardando}
      deshabilitado={fueron.length === 0}
      general={errores.general}
    >
      <fieldset>
        <legend>Quiénes fueron ({fueron.length})</legend>
        {reunion.personas.map((p) => (
          <Marcar key={p.id} persona={p} marcados={fueron} onCambio={setFueron} />
        ))}
      </fieldset>
      <Campo
        etiqueta="Qué se trató y qué se acordó"
        ayuda="Sale en la minuta. No pongas preguntas de exámenes."
        error={errores.campos.acuerdos}
      >
        <textarea
          rows={7}
          maxLength={5000}
          value={acuerdos}
          onChange={(e) => setAcuerdos(e.target.value)}
          required
        />
      </Campo>
    </MarcoDeFormulario>
  )
}

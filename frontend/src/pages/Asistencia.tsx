import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { guardarArchivo } from '../api/reportes'
import type { ClaseConAsistencia, CuentaDeAsistencia, Justificacion } from '../api/types'
import { useDatos } from '../api/useDatos'
import ClaseDelDia from '../components/ClaseDelDia'
import FormJustificacion from '../components/FormJustificacion'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, MarcoDeFormulario } from '../components/administracion/Formulario'
import { enDias } from '../utils/asistencia'
import { comoCampo, conHora, soloDia } from '../utils/fecha'
import { contiene } from '../utils/texto'

interface Dia {
  fecha: string
  hay_curso: boolean
  inhabil: boolean
  /** Los checadores de red que dejaron de responder. */
  callados: { nombre: string; visto: string }[]
  clases: ClaseConAsistencia[]
  por_revisar: Justificacion[]
}

const CADA_MINUTO = 60_000
const FILTROS = [
  { texto: 'Todas', pasa: () => true },
  { texto: 'Sin registro', pasa: (c: ClaseConAsistencia) => c.estado === 'sin_registro' },
  { texto: 'Tarde', pasa: (c: ClaseConAsistencia) => c.estado === 'tarde' },
]

/** La asistencia de los docentes: la de un día, clase por clase, o la de cada quien. */
export default function Asistencia() {
  const [porDocente, setPorDocente] = useState(false)
  const [ajustando, setAjustando] = useState(false)
  const [version, setVersion] = useState(0)
  const avisar = useAvisar()
  return (
    <>
      <div className="encabezado-seccion">
        <h1>Asistencia</h1>
        <button className="btn secundario" onClick={() => setAjustando(true)}>
          Días de clase
        </button>
      </div>
      <div className="herramientas chips" role="group" aria-label="Cómo verla">
        {[false, true].map((cual) => (
          <button
            key={String(cual)}
            className={porDocente === cual ? 'chip activo' : 'chip'}
            aria-pressed={porDocente === cual}
            onClick={() => setPorDocente(cual)}
          >
            {cual ? 'Por docente' : 'Por día'}
          </button>
        ))}
      </div>
      {porDocente ? <PorDocente key={version} /> : <PorDia key={version} />}
      <SubirReloj onSubido={() => setVersion((v) => v + 1)} />
      {ajustando && (
        <FormDias
          onGuardado={() => {
            setAjustando(false)
            avisar('Se guardaron los días de clase.')
            setVersion((v) => v + 1)
          }}
          onCancelar={() => setAjustando(false)}
        />
      )}
    </>
  )
}

function PorDia() {
  const avisar = useAvisar()
  const [fecha, setFecha] = useState(comoCampo())
  const [busqueda, setBusqueda] = useState('')
  const [filtro, setFiltro] = useState(0)
  const [justificando, setJustificando] = useState<ClaseConAsistencia | null>(null)
  const { datos, error, recargar } = useDatos<Dia>(
    `/horarios/asistencia/?fecha=${fecha}`,
    'No se pudo cargar la asistencia.',
    CADA_MINUTO,
  )
  const clases = datos?.clases ?? []
  const visibles = clases.filter(
    (c) =>
      FILTROS[filtro].pasa(c) &&
      contiene(`${c.docente_nombre} ${c.materia} ${c.grupos} ${c.salon}`, busqueda),
  )

  async function hacer(accion: Promise<unknown>, listo: string) {
    try {
      await accion
      avisar(listo)
      recargar()
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  return (
    <>
      {error && <p className="error">{error}</p>}
      {datos?.callados.map((c) => (
        <p key={c.nombre} className="error">
          El checador «{c.nombre}» no responde desde {conHora(c.visto)} Revisa que esté prendido y
          con red: lo que falte llega solo cuando vuelva.
        </p>
      ))}
      {datos && datos.por_revisar.length > 0 && (
        <PorRevisar
          pendientes={datos.por_revisar}
          onResolver={(j, acepta, respuesta) =>
            void hacer(
              api.post(`/horarios/justificaciones/${j.id}/resolver/`, { acepta, respuesta }),
              acepta ? 'Quedó justificado.' : 'No se aceptó. El docente ve tu respuesta.',
            )
          }
        />
      )}
      <div className="herramientas">
        <label>
          Día
          <input
            type="date"
            value={fecha}
            max={comoCampo()}
            onChange={(e) => setFecha(e.target.value || comoCampo())}
          />
        </label>
        <input
          type="search"
          placeholder="Buscar por docente, materia o salón"
          aria-label="Buscar clases"
          value={busqueda}
          onChange={(e) => setBusqueda(e.target.value)}
        />
        <div className="chips" role="group" aria-label="Filtrar clases">
          {FILTROS.map((f, n) => (
            <button
              key={f.texto}
              className={filtro === n ? 'chip activo' : 'chip'}
              aria-pressed={filtro === n}
              onClick={() => setFiltro(n)}
            >
              {`${f.texto} (${clases.filter(f.pasa).length})`}
            </button>
          ))}
        </div>
      </div>
      <ul className="derivaciones">
        {visibles.map((c) => (
          <ClaseDelDia key={`${c.docente} ${c.inicio}`} c={c} titulo={c.docente_nombre}>
            {(c.estado === 'sin_registro' || c.estado === 'tarde') && (
              <span className="entero chips">
                <button
                  className="como-enlace"
                  aria-label={`${c.docente_nombre} sí dio la de las ${c.inicio}`}
                  onClick={() =>
                    void hacer(
                      api.post('/horarios/asistencia/', {
                        docente: c.docente,
                        fecha: c.fecha,
                        inicio: c.inicio,
                      }),
                      'Se anotó que sí la dio, a tiempo.',
                    )
                  }
                >
                  {c.estado === 'tarde' ? 'Llegó a tiempo' : 'Sí la dio'}
                </button>
                <button
                  className="como-enlace"
                  aria-label={`Justificar a ${c.docente_nombre}, ${c.inicio}`}
                  onClick={() => setJustificando(c)}
                >
                  Justificar
                </button>
              </span>
            )}
            {c.registro?.origen === 'mano' && (
              <span className="entero">
                <button
                  className="como-enlace"
                  aria-label={`Quitar lo anotado a ${c.docente_nombre}, ${c.inicio}`}
                  onClick={() =>
                    void hacer(
                      api.delete(`/horarios/asistencia/registros/${c.registro?.id}/`),
                      'Se quitó lo anotado.',
                    )
                  }
                >
                  Quitar lo anotado
                </button>
              </span>
            )}
          </ClaseDelDia>
        ))}
      </ul>
      {datos && visibles.length === 0 && (
        <p className="vacio">
          {clases.length
            ? 'Ninguna coincide.'
            : !datos.hay_curso
              ? 'Ese día no se lleva la asistencia: en «Días de clase» di cuándo empiezan y terminan.'
              : datos.inhabil
                ? 'Es inhábil o de vacaciones en el calendario.'
                : 'Ese día no hay clases en el horario publicado.'}
        </p>
      )}
      {justificando && (
        <FormJustificacion
          fecha={justificando.fecha}
          docente={{ id: justificando.docente, nombre: justificando.docente_nombre }}
          onGuardada={() => {
            setJustificando(null)
            avisar('Quedó justificado.')
            recargar()
          }}
          onCancelar={() => setJustificando(null)}
        />
      )}
    </>
  )
}

interface PorRevisarProps {
  pendientes: Justificacion[]
  onResolver: (j: Justificacion, acepta: boolean, respuesta: string) => void
}

function PorRevisar({ pendientes, onResolver }: PorRevisarProps) {
  const [negando, setNegando] = useState(0)
  const [porque, setPorque] = useState('')
  return (
    <section>
      <h2>Justificaciones por revisar</h2>
      <ul className="derivaciones">
        {pendientes.map((j) => (
          <li key={j.id}>
            <strong>{j.docente_nombre}</strong>
            <span className="entero">{enDias(j.desde, j.hasta, soloDia)}</span>
            <span className="entero texto-libre">
              {[j.motivo_texto, j.nota].filter(Boolean).join('. ')}
            </span>
            {negando === j.id ? (
              <form
                className="entero herramientas"
                onSubmit={(e) => {
                  e.preventDefault()
                  onResolver(j, false, porque)
                  setNegando(0)
                }}
              >
                <label>
                  Por qué no
                  <input
                    value={porque}
                    maxLength={300}
                    required
                    onChange={(e) => setPorque(e.target.value)}
                  />
                </label>
                <button className="btn secundario">No aceptar</button>
                <button type="button" className="como-enlace" onClick={() => setNegando(0)}>
                  Cancelar
                </button>
              </form>
            ) : (
              <span className="entero chips">
                <button
                  className="como-enlace"
                  aria-label={`Aceptar la de ${j.docente_nombre}`}
                  onClick={() => onResolver(j, true, '')}
                >
                  Aceptar
                </button>
                <button
                  className="como-enlace"
                  aria-label={`No aceptar la de ${j.docente_nombre}`}
                  onClick={() => {
                    setPorque('')
                    setNegando(j.id)
                  }}
                >
                  No aceptar
                </button>
              </span>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}

function PorDocente() {
  const avisar = useAvisar()
  const hoy = comoCampo()
  const [desde, setDesde] = useState(`${hoy.slice(0, 8)}01`)
  const [hasta, setHasta] = useState(hoy)
  const [busqueda, setBusqueda] = useState('')
  const [bajando, setBajando] = useState(false)
  const dias = `desde=${desde}&hasta=${hasta}`
  const { datos, error } = useDatos<({ id: number; nombre: string } & CuentaDeAsistencia)[]>(
    desde && hasta && desde <= hasta ? `/horarios/asistencia/docentes/?${dias}` : null,
    'No se pudo cargar. Elige hasta un semestre.',
  )
  const visibles = (datos ?? []).filter((d) => contiene(d.nombre, busqueda))

  async function bajar() {
    setBajando(true)
    try {
      const excel = await api.blob(`/horarios/asistencia/docentes/?${dias}&excel=1`)
      guardarArchivo(excel, `asistencia-${desde}-a-${hasta}.xlsx`)
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    } finally {
      setBajando(false)
    }
  }

  return (
    <>
      <div className="herramientas">
        <label>
          Desde
          <input type="date" value={desde} onChange={(e) => setDesde(e.target.value)} />
        </label>
        <label>
          Hasta
          <input type="date" value={hasta} max={hoy} onChange={(e) => setHasta(e.target.value)} />
        </label>
        <input
          type="search"
          placeholder="Buscar por docente"
          aria-label="Buscar docentes"
          value={busqueda}
          onChange={(e) => setBusqueda(e.target.value)}
        />
        <button className="btn secundario" disabled={bajando} onClick={() => void bajar()}>
          {bajando ? 'Descargando…' : 'Descargar Excel'}
        </button>
      </div>
      {error && <p className="error">{error}</p>}
      <ul className="derivaciones">
        {visibles.map((d) => (
          <li key={d.id}>
            <strong>{d.nombre}</strong>
            <span className={d.sin_registro ? 'falta' : undefined}>
              {d.sin_registro ? `${d.sin_registro} sin registro` : 'Completa'}
            </span>
            <span className="entero">
              {`De ${d.clases} clases: ${d.a_tiempo} a tiempo, ${d.tarde} tarde y ${d.justificada} justificadas.`}
            </span>
          </li>
        ))}
      </ul>
      {datos && visibles.length === 0 && (
        <p className="vacio">
          {datos.length ? 'Ninguno coincide.' : 'No hubo clases en esos días.'}
        </p>
      )}
    </>
  )
}

interface CargaDelReloj {
  nuevos: number
  ya_estaban: number
  desconocidos: string[]
}

/** El archivo que se baja del reloj de siempre; se puede subir completo cada vez. */
function SubirReloj({ onSubido }: { onSubido: () => void }) {
  const avisar = useAvisar()
  const entrada = useRef<HTMLInputElement>(null)
  const [archivo, setArchivo] = useState<File | null>(null)
  const [subiendo, setSubiendo] = useState(false)
  const [mensaje, setMensaje] = useState('')

  async function subir(e: FormEvent) {
    e.preventDefault()
    if (!archivo) return
    setSubiendo(true)
    setMensaje('')
    try {
      const formulario = new FormData()
      formulario.append('archivo', archivo)
      const r = await api.postForm<CargaDelReloj>('/horarios/asistencia/reloj/', formulario)
      avisar(`Registros nuevos: ${r.nuevos}. Ya estaban: ${r.ya_estaban}.`)
      if (r.desconocidos.length)
        setMensaje(
          `Estos números no son de nadie en Personas, Empleados: ${r.desconocidos.join(', ')}.`,
        )
      setArchivo(null)
      if (entrada.current) entrada.current.value = ''
      onSubido()
    } catch (err) {
      setMensaje(primerMensaje(err))
    } finally {
      setSubiendo(false)
    }
  }

  return (
    <details className="mes">
      <summary>
        <strong>Reloj checador</strong>
        <span>Subir su archivo</span>
      </summary>
      <form className="herramientas" onSubmit={(e) => void subir(e)}>
        <label>
          Lo que se baja del reloj, en Excel o en texto
          <input
            ref={entrada}
            type="file"
            accept=".xlsx,.xls,.csv,.txt,.dat"
            onChange={(e) => setArchivo(e.target.files?.[0] ?? null)}
          />
        </label>
        <button className="btn secundario" disabled={!archivo || subiendo}>
          {subiendo ? 'Subiendo…' : 'Subir'}
        </button>
      </form>
      {mensaje && <p role="alert">{mensaje}</p>}
      <p className="ayuda">
        El número de cada quien en el reloj debe ser su expediente. Se puede subir completo: lo que
        ya estaba no se repite.
      </p>
    </details>
  )
}

interface Curso {
  periodo: string
  desde: string
  hasta: string
  tolerancia: number
}

function FormDias({ onGuardado, onCancelar }: { onGuardado: () => void; onCancelar: () => void }) {
  const { datos, error } = useDatos<{
    cursos: Curso[]
    periodos: { clave: string; texto: string }[]
  }>('/horarios/asistencia/dias/', 'No se pudieron cargar los días de clase.')
  const [cambios, setCambios] = useState<Partial<Record<keyof Curso, string>>>({})
  const [errores, setErrores] = useState<ErroresDeFormulario>({ general: '', campos: {} })
  const [guardando, setGuardando] = useState(false)
  // El que va en curso o, si no hay, el primero al que le faltan sus días.
  const hoy = comoCampo()
  const enCurso = datos?.cursos.find((c) => c.desde <= hoy && hoy <= c.hasta)
  const sinDias = datos?.periodos.findLast((p) => !datos.cursos.some((c) => c.periodo === p.clave))
  const periodo =
    cambios.periodo ?? enCurso?.periodo ?? sinDias?.clave ?? datos?.periodos.at(0)?.clave ?? ''
  const suyo = datos?.cursos.find((c) => c.periodo === periodo)
  const valor = {
    periodo,
    desde: cambios.desde ?? suyo?.desde ?? '',
    hasta: cambios.hasta ?? suyo?.hasta ?? '',
    tolerancia: cambios.tolerancia ?? String(suyo?.tolerancia ?? 10),
  }

  async function guardar() {
    setGuardando(true)
    try {
      await api.post('/horarios/asistencia/dias/', valor)
      onGuardado()
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo="Días de clase"
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general || error}
      deshabilitado={!periodo}
    >
      {datos?.periodos.length === 0 ? (
        <p>Primero publica un horario.</p>
      ) : (
        <>
          <Campo etiqueta="Semestre" error={errores.campos.periodo}>
            <select value={periodo} onChange={(e) => setCambios({ periodo: e.target.value })}>
              {datos?.periodos.map((p) => (
                <option key={p.clave} value={p.clave}>
                  {p.texto}
                </option>
              ))}
            </select>
          </Campo>
          <Campo
            etiqueta="Primer día de clases"
            ayuda="Desde ese día se cuenta. Si lo cambias, se cuenta de nuevo."
            error={errores.campos.desde}
          >
            <input
              type="date"
              value={valor.desde}
              required
              onChange={(e) => setCambios({ ...cambios, desde: e.target.value })}
            />
          </Campo>
          <Campo etiqueta="Último día de clases" error={errores.campos.hasta}>
            <input
              type="date"
              value={valor.hasta}
              min={valor.desde}
              required
              onChange={(e) => setCambios({ ...cambios, hasta: e.target.value })}
            />
          </Campo>
          <Campo
            etiqueta="Minutos de tolerancia"
            ayuda="Pasados estos, cuenta como tarde."
            error={errores.campos.tolerancia}
          >
            <input
              type="number"
              min={0}
              max={50}
              value={valor.tolerancia}
              required
              onChange={(e) => setCambios({ ...cambios, tolerancia: e.target.value })}
            />
          </Campo>
        </>
      )}
    </MarcoDeFormulario>
  )
}

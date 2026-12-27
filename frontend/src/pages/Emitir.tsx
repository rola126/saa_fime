import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ApiError, api } from '../api/client'
import { valoresIniciales } from '../api/campos'
import type {
  Alumno,
  AlumnoConsulta,
  Captura,
  Carrera,
  DatosPago,
  Documento,
  Empleado,
  PadronEstado,
  TipoDocumento,
} from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { useAvisar } from '../components/administracion/contextoAvisos'
import CampoDinamico from '../components/CampoDinamico'
import FotoCampo from '../components/FotoCampo'
import PagoCampos from '../components/PagoCampos'
import { carrerasVisibles, normalizarSeleccion, planesVisibles } from '../utils/catalogo'
import { avisoDelPadron, desdePadron } from '../utils/padron'

const ALUMNO_VACIO: Alumno = { matricula: '', nombre: '', carrera: '', plan: '' }
const PAGO_VACIO: DatosPago = { estado_pago: 'pendiente', recibo: '', observaciones: '' }
// Quien ya no es alumno (egresado o baja) pudo estar en una carrera o plan ya cerrado.
const aceptaCerrados = (tipo?: TipoDocumento) => (tipo?.para ?? 'activo') !== 'activo'
const hoy = () => new Date().toLocaleDateString('sv-SE') // AAAA-MM-DD en hora local

export default function Emitir() {
  const [consulta] = useSearchParams()
  const de = consulta.get('de')
  const solicitud = consulta.get('solicitud')
  const ficha = consulta.get('ficha')
  // Con otra clave el formulario empieza de cero: no se mezclan datos de dos personas.
  return (
    <Formulario key={`${de} ${solicitud} ${ficha}`} de={de} solicitud={solicitud} ficha={ficha} />
  )
}

interface FormularioProps {
  /** Folio o código del documento cancelado del que se toman los datos. */
  de: string | null
  /** Número de la solicitud en línea que se está atendiendo. */
  solicitud: string | null
  /** Número de la ficha ya pagada a la que le falta su documento. */
  ficha: string | null
}

function Formulario({ de, solicitud, ficha }: FormularioProps) {
  const navegar = useNavigate()
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const [tipos, setTipos] = useState<TipoDocumento[]>([])
  const [carreras, setCarreras] = useState<Carrera[]>([])
  const [padron, setPadron] = useState<PadronEstado | null>(null)
  const [consulta, setConsulta] = useState<AlumnoConsulta | 'desconocido' | null>(null)
  const [alumno, setAlumno] = useState(ALUMNO_VACIO)
  const [tipoId, setTipoId] = useState('')
  const [campos, setCampos] = useState<Record<string, string>>({})
  const [fecha, setFecha] = useState(hoy())
  const [foto, setFoto] = useState('')
  const [pago, setPago] = useState(PAGO_VACIO)
  const [errores, setErrores] = useState<Record<string, string>>({})
  const [enviando, setEnviando] = useState(false)
  const [revisada, setRevisada] = useState(false)
  // Lo que se revisa en la hoja es exactamente lo que después se genera.
  const [hoja, setHoja] = useState<{ url: string; cuerpo: object } | null>(null)
  const titulo = useRef<HTMLHeadingElement>(null)
  // Documentos de empleados: se piden por expediente.
  const [expediente, setExpediente] = useState('')
  const [empleado, setEmpleado] = useState<Empleado | 'desconocido' | null>(null)
  const buscada = useRef('') // una respuesta tardía de otra matrícula se descarta

  useEffect(() => {
    Promise.all([
      api.get<TipoDocumento[]>('/tipos/'),
      api.get<Carrera[]>('/carreras/'),
      // Si el padrón no responde, el formulario sigue como siempre (el servidor decide).
      api.get<PadronEstado>('/padron/').catch(() => null),
    ])
      .then(async ([t, c, p]) => {
        const emitibles = t.filter((x) => x.puede_emitir !== false)
        setTipos(emitibles)
        setCarreras(c)
        setPadron(p)
        if (!de && !solicitud && !ficha) return
        try {
          const ruta = solicitud
            ? `/solicitudes/${encodeURIComponent(solicitud)}/captura/`
            : ficha
              ? `/pagos/fichas/${encodeURIComponent(ficha)}/captura/`
              : `/documentos/${encodeURIComponent(de ?? '')}/captura/`
          copiar(await api.get<Captura>(ruta), emitibles, c)
        } catch (err) {
          setErrores(err instanceof ApiError ? err.campos() : { general: 'Error de conexión.' })
        }
      })
      .catch(() => setErrores({ general: 'No se pudieron cargar los catálogos.' }))
  }, [de, solicitud, ficha])

  /** Llena el formulario; lo que ya no está en los catálogos se elige otra vez. */
  function copiar(anterior: Captura, emitibles: TipoDocumento[], catalogo: Carrera[]) {
    const mismo = emitibles.find((t) => t.id === anterior.tipo)
    if (mismo) {
      setTipoId(String(mismo.id))
      setCampos({ ...valoresIniciales(mismo.campos), ...anterior.campos })
    }
    if (anterior.alumno) {
      const { carrera, plan } = anterior.alumno
      const acepta = aceptaCerrados(mismo)
      setAlumno({ ...anterior.alumno, ...normalizarSeleccion(catalogo, carrera, plan, acepta) })
      void buscarAlumno(anterior.alumno.matricula)
    }
    if (anterior.expediente) {
      setExpediente(anterior.expediente)
      void buscarEmpleado(anterior.expediente)
    }
    setFoto(anterior.foto)
    const { estado_pago, recibo, observaciones } = anterior
    if (estado_pago !== 'gratis') setPago({ estado_pago, recibo, observaciones })
  }

  useEffect(() => {
    if (!hoja) return
    titulo.current?.focus() // el botón estaba hasta abajo: se empieza a ver desde arriba
    return () => URL.revokeObjectURL(hoja.url)
  }, [hoja])

  // Con la matrícula ya registrada sus datos mandan: se muestran y no se editan.
  const registrado = consulta !== 'desconocido' ? consulta : null
  // Carrera y plan se fijan solo si siguen en el catálogo (la misma regla del servidor).
  const planFijo = carreras.some(
    (c) => c.nombre === registrado?.carrera && c.planes.some((p) => p.clave === registrado.plan),
  )
  const datosAlumno: Alumno = {
    ...alumno,
    ...(registrado && { nombre: registrado.nombre }),
    ...(registrado && planFijo && { carrera: registrado.carrera, plan: registrado.plan }),
  }

  const tipo = tipos.find((t) => String(t.id) === tipoId)
  const paraEmpleado = tipo?.para_empleados === true
  const datosEmpleado = empleado !== 'desconocido' ? empleado : null
  // Semestre y regular/irregular del padrón: tampoco se editan.
  const fijos = registrado && tipo ? desdePadron(tipo.campos, registrado) : {}
  // Los documentos siempre gratis (p. ej. el justificante de faltas) no llevan recuadro de pago.
  const llevaPago = tipo?.lleva_pago ?? true
  const aceptaInactivos = aceptaCerrados(tipo)
  const carrera = carreras.find((c) => c.nombre === datosAlumno.carrera)
  const planes = planesVisibles(carrera, aceptaInactivos || planFijo)
  const duracion = planes.find((p) => p.clave === datosAlumno.plan)?.duracion_semestres
  const aviso = avisoDelPadron(padron, consulta, tipo?.para ?? null)
  // Para decir que no debe nada, primero alguien revisa lo que debía de antes.
  const debe = registrado?.debe ?? []
  const faltaRevisar =
    tipo?.sin_adeudos === true && consulta !== null && !registrado?.cuenta_revisada
  const puedeRevisar = perfil?.es_admin || perfil?.permisos?.carga_adeudos === true

  // Avisa sin impedirlo: a veces sí necesita otro.
  const repetido = paraEmpleado ? null : registrado?.recientes.find((d) => d.tipo === tipo?.id)
  const avisoRepetido = repetido && (
    <p className="aviso-padron alerta" role="status">
      Ya tiene este documento: lo hizo {repetido.emitido_por} el{' '}
      {new Date(repetido.fecha).toLocaleDateString('es-MX')}. Haz otro solo si lo necesita.
    </p>
  )

  /** Aplica una carrera/plan y limpia el semestre si ya no cabe en el plan. */
  function aplicarSeleccion(nombreCarrera: string, clave: string, acepta = aceptaInactivos) {
    const sel = normalizarSeleccion(carreras, nombreCarrera, clave, acepta)
    setAlumno((a) => ({ ...a, ...sel }))
    const total =
      carreras.find((c) => c.nombre === sel.carrera)?.planes.find((p) => p.clave === sel.plan)
        ?.duracion_semestres ?? 0
    // Sin plan elegido (total 0) el semestre que sugirió el padrón se conserva.
    if (total > 0 && Number(campos.semestre) > total) setCampos((c) => ({ ...c, semestre: '' }))
  }

  function elegirTipo(id: string) {
    setTipoId(id)
    const nuevo = tipos.find((t) => String(t.id) === id)
    setCampos(valoresIniciales(nuevo?.campos ?? []))
    // La lista de carreras/planes cambia según el documento: se revisa la selección.
    aplicarSeleccion(alumno.carrera, alumno.plan, aceptaCerrados(nuevo))
  }

  /** Trae lo que ya se sabe de la matrícula: nombre, carrera, plan y el padrón. */
  async function buscarAlumno(matricula = alumno.matricula.trim()) {
    if (!matricula) return
    buscada.current = matricula
    try {
      const a = await api.get<AlumnoConsulta>(`/alumnos/${encodeURIComponent(matricula)}/`)
      if (buscada.current === matricula) setConsulta(a)
    } catch (e) {
      // 404 es matrícula nueva (se captura a mano); otro error no dice nada del alumno.
      if (buscada.current !== matricula) return
      setConsulta(e instanceof ApiError && e.status === 404 ? 'desconocido' : null)
    }
  }

  async function buscarEmpleado(clave = expediente.trim()) {
    if (!clave) return
    try {
      setEmpleado(await api.get<Empleado>(`/empleados/${encodeURIComponent(clave)}/`))
    } catch (e) {
      setEmpleado(e instanceof ApiError && e.status === 404 ? 'desconocido' : null)
    }
  }

  /** Ya emitido no se puede editar: antes se revisa la hoja tal como va a quedar. */
  function revisar(e: FormEvent) {
    e.preventDefault()
    const cuerpo = {
      ...(paraEmpleado ? { expediente: expediente.trim() } : { alumno: datosAlumno }),
      tipo: Number(tipoId),
      campos: paraEmpleado ? campos : { ...campos, ...fijos },
      ...(foto && !paraEmpleado ? { foto } : {}),
      ...(faltaRevisar && revisada ? { cuenta_revisada: true } : {}),
      // Solo el administrador puede cambiar la fecha de expedición, y solo se envía si
      // la cambió: si no, el servidor usa su propio «hoy» (evita choques de zona horaria).
      ...(perfil?.es_admin && fecha !== hoy() ? { fecha } : {}),
      ...(llevaPago ? pago : {}),
    }
    void enviar(async () => {
      const pdf = await api.blob('/documentos/vista-previa/', cuerpo)
      setHoja({ url: URL.createObjectURL(pdf), cuerpo })
    })
  }

  const generar = () =>
    enviar(async () => {
      const doc = await api.post<Documento>(
        solicitud ? `/solicitudes/${encodeURIComponent(solicitud)}/emitir/` : '/documentos/',
        hoja?.cuerpo,
      )
      avisar(doc.folio ? `Documento ${doc.folio} generado.` : 'Documento generado.')
      navegar(`/documento/${doc.folio ?? doc.codigo}`)
    })

  async function enviar(accion: () => Promise<void>) {
    setErrores({})
    setEnviando(true)
    try {
      await accion()
    } catch (err) {
      setHoja(null) // los errores se marcan en el formulario
      setErrores(err instanceof ApiError ? err.campos() : { general: 'Error de conexión.' })
      // Si el servidor rechazó un dato registrado, se vuelve a traer para mostrar el bueno.
      if (err instanceof ApiError && err.status === 400) void buscarAlumno()
    } finally {
      setEnviando(false)
    }
  }

  if (hoja)
    return (
      <div className="pagina-forma">
        <h1 ref={titulo} tabIndex={-1}>
          Revisa la hoja
        </h1>
        <p>
          Así va a quedar. Ya generada no se puede editar: si algo está mal, se cancela y se hace
          otra.
        </p>
        {avisoRepetido}
        <div className="acciones acciones-hoja">
          {/* Los celulares con Android no muestran un PDF dentro de la página. */}
          {!navigator.pdfViewerEnabled && (
            <a className="btn" href={hoja.url} target="_blank" rel="noreferrer">
              Abrir la hoja
            </a>
          )}
          <button className="btn" disabled={enviando} onClick={() => void generar()}>
            {enviando ? 'Generando…' : 'Generar documento'}
          </button>
          <button className="btn secundario" disabled={enviando} onClick={() => setHoja(null)}>
            Corregir datos
          </button>
        </div>
        {navigator.pdfViewerEnabled && (
          <object
            className="hoja-previa"
            data={`${hoja.url}#toolbar=0&view=FitH`}
            type="application/pdf"
            aria-label="Hoja con los datos capturados"
          />
        )}
      </div>
    )

  return (
    <div className="pagina-forma">
      <h1>Nuevo documento</h1>
      {(de || solicitud || ficha) && (
        <p className={errores.general && 'error'}>
          {errores.general ??
            (solicitud
              ? 'Con lo que pidió el alumno en su página. Comprueba lo que escribió y revisa la hoja.'
              : ficha
                ? 'Ya está pagado. Deja su número de ficha como recibo: con él, el alumno lo descarga.'
                : 'Con los datos del documento cancelado. Corrige lo que estaba mal y revisa la hoja.')}
        </p>
      )}
      <form onSubmit={revisar} className="formulario">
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

        {paraEmpleado && (
          <fieldset>
            <legend>Empleado</legend>
            <label>
              Expediente
              <input
                value={expediente}
                required
                onChange={(e) => {
                  setExpediente(e.target.value)
                  setEmpleado(null)
                }}
                onBlur={() => void buscarEmpleado()}
              />
              {errores.expediente && <span className="error">{errores.expediente}</span>}
            </label>
            {empleado === 'desconocido' && (
              <p className="aviso-padron error" role="status">
                No hay un empleado con ese expediente. El administrador los carga en Empleados.
              </p>
            )}
            {datosEmpleado && (
              <label>
                Nombre y puesto
                <input
                  readOnly
                  value={[datosEmpleado.nombre, datosEmpleado.puesto].filter(Boolean).join(' — ')}
                />
              </label>
            )}
          </fieldset>
        )}

        {!paraEmpleado && (
          <fieldset>
            <legend>Alumno</legend>
            <label>
              Matrícula
              <input
                value={alumno.matricula}
                required
                onChange={(e) => {
                  setAlumno({ ...alumno, matricula: e.target.value })
                  buscada.current = ''
                  setRevisada(false)
                  setConsulta(null) // otra matrícula: lo que se sabía ya no vale
                }}
                onBlur={() => void buscarAlumno()}
              />
              {errores['alumno.matricula'] && (
                <span className="error">{errores['alumno.matricula']}</span>
              )}
            </label>
            {aviso && (
              <p className={`aviso-padron ${aviso.nivel}`} role="status">
                {aviso.texto}
              </p>
            )}
            {avisoRepetido}
            {registrado &&
              (registrado.cuotas.length > 0 || (tipo?.sin_adeudos && debe.length > 0)) && (
                <p className="aviso-padron alerta" role="status">
                  Debe {(tipo?.sin_adeudos ? debe : registrado.cuotas).join('; ')}. Hasta que lo
                  pague no se le puede hacer {registrado.cuotas.length > 0 ? 'ningún' : 'este'}{' '}
                  documento.{' '}
                  {perfil?.modulos.includes('pagos') && (
                    <Link to={`/adeudos/${encodeURIComponent(registrado.matricula)}`}>
                      Hacerle su ficha
                    </Link>
                  )}
                </p>
              )}
            {faltaRevisar &&
              debe.length === 0 &&
              (puedeRevisar ? (
                <label className="casilla-linea">
                  <input
                    type="checkbox"
                    required
                    checked={revisada}
                    onChange={(e) => setRevisada(e.target.checked)}
                  />
                  Ya revisé: no debe nada de ciclos anteriores
                </label>
              ) : (
                <p className="aviso-padron alerta" role="status">
                  Falta revisar si debía de ciclos anteriores. Lo revisa quien tiene permiso de
                  cargar adeudos.
                </p>
              ))}
            {errores.cuenta_revisada && <span className="error">{errores.cuenta_revisada}</span>}
            {registrado && (
              <p className="ayuda">
                Lo que ya está registrado no se cambia aquí; si algo está mal, lo corrige el
                administrador.
                {registrado.nombre.length === 40 && ' El nombre parece cortado (40 letras).'}
                {perfil?.es_admin && (
                  <>
                    {' '}
                    <a
                      href={`/admin/constancias/alumno/?q=${encodeURIComponent(registrado.matricula)}`}
                      target="_blank"
                      rel="noreferrer"
                    >
                      Corregir en el panel avanzado ↗
                    </a>
                  </>
                )}
              </p>
            )}
            <label>
              Nombre completo
              <input
                value={datosAlumno.nombre}
                required
                readOnly={registrado !== null}
                onChange={(e) => setAlumno({ ...alumno, nombre: e.target.value })}
              />
              {errores['alumno.nombre'] && (
                <span className="error">{errores['alumno.nombre']}</span>
              )}
            </label>
            <label>
              Carrera
              <select
                value={datosAlumno.carrera}
                required
                disabled={planFijo}
                onChange={(e) => aplicarSeleccion(e.target.value, '')}
              >
                <option value="">Selecciona…</option>
                {carrerasVisibles(carreras, aceptaInactivos || planFijo).map((c) => (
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
                value={datosAlumno.plan}
                required
                disabled={!carrera || planFijo}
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
        )}

        {tipo && (
          <fieldset>
            <legend>Datos del documento</legend>
            {tipo.campos.map((c) => (
              <CampoDinamico
                key={`${tipo.id}-${c.clave}`}
                campo={c}
                valor={fijos[c.clave] ?? campos[c.clave] ?? ''}
                fijo={c.clave in fijos}
                futuro={paraEmpleado}
                duracion={duracion}
                fecha={fecha}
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

        {!paraEmpleado && (
          <fieldset>
            <legend>Fotografía</legend>
            <FotoCampo valor={foto} error={errores.foto} onChange={setFoto} />
          </fieldset>
        )}

        {llevaPago && (
          <fieldset>
            <legend>Pago</legend>
            <PagoCampos
              valor={pago}
              errores={errores}
              onChange={(c) => setPago({ ...pago, ...c })}
            />
          </fieldset>
        )}

        {Object.keys(errores).length > 0 && (
          <p className="error" role="alert">
            {errores.general ?? 'Revisa los datos marcados.'}
          </p>
        )}
        <button className="btn" disabled={enviando}>
          {enviando ? 'Preparando la hoja…' : 'Revisar la hoja'}
        </button>
      </form>
    </div>
  )
}

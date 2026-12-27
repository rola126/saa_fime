import { useRef, useState } from 'react'
import type { ChangeEvent } from 'react'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import { guardarArchivo } from '../api/reportes'
import { ETIQUETA_CAPACITACION } from '../api/types'
import type {
  Pagina,
  RegistroCapacitacion,
  ResumenCapacitacion,
  TipoCapacitacion,
} from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import Paginacion from '../components/Paginacion'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, MarcoDeFormulario } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import { comoCampo, soloDia } from '../utils/fecha'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }
const TIPOS = Object.keys(ETIQUETA_CAPACITACION) as TipoCapacitacion[]
const FILTROS = [
  ['todos', 'Todos'],
  ['por_vencer', 'Por vencer (60 días)'],
  ['vencidas', 'Vencidas'],
  ['vigentes', 'Vigentes'],
] as const

function EtiquetaVigencia({ r }: { r: RegistroCapacitacion }) {
  if (r.vigencia === 'vencida') return <span className="etiqueta cancelado">Vencida</span>
  if (r.vigencia === 'por_vencer') return <span className="etiqueta pendiente">Por vencer</span>
  if (r.vigencia === 'vigente') return <span className="etiqueta pagado">Vigente</span>
  return <span className="etiqueta">Sin vencimiento</span>
}

/** Cursos, certificaciones, PRODEP/SNI y seguridad del personal y docentes. */
export default function Capacitacion() {
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const [tipo, setTipo] = useState('')
  const [estado, setEstado] = useState('todos')
  const [busqueda, setBusqueda] = useState('')
  const [pagina, setPagina] = useState(1)
  const [editando, setEditando] = useState<RegistroCapacitacion | 'nuevo' | null>(null)
  const [activo, setActivo] = useState<RegistroCapacitacion | null>(null)
  const maneja = Boolean(perfil?.es_admin || perfil?.permisos?.maneja_capacitacion)

  const filtros = new URLSearchParams({
    tipo,
    estado,
    q: busqueda.trim(),
    page: String(pagina),
  })
  const { datos, error, recargar } = useDatos<Pagina<RegistroCapacitacion>>(
    `/capacitacion/registros/?${filtros}`,
    'No se pudieron cargar los registros de capacitación.',
  )
  const resumen = useDatos<ResumenCapacitacion>(
    '/capacitacion/registros/resumen/',
    'No se pudo cargar el resumen de capacitación.',
  )

  function refrescar(msg: string) {
    avisar(msg)
    recargar()
    resumen.recargar()
  }

  async function descargarExcel() {
    try {
      guardarArchivo(await api.blob('/capacitacion/registros/excel/'), 'capacitacion.xlsx')
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Capacitación y certificaciones</h1>
        {maneja && (
          <div className="acciones">
            <button className="btn" onClick={() => setEditando('nuevo')}>
              Registrar capacitación
            </button>
            <button className="btn secundario" onClick={() => void descargarExcel()}>
              Descargar Excel
            </button>
          </div>
        )}
      </div>
      <p className="ayuda">
        Evidencia de cursos, certificaciones, perfil PRODEP/SNI y seguridad en talleres para
        acreditaciones (CACEI / SEAES) e informe de Dirección.
      </p>
      {resumen.datos && (
        <div className="cifras">
          <div className="cifra">
            <strong>{resumen.datos.total}</strong>
            <span>registros totales</span>
          </div>
          <div className="cifra">
            <strong>{resumen.datos.horas_anio}</strong>
            <span>horas este año</span>
          </div>
          <div className="cifra">
            <strong>{resumen.datos.empleados_anio}</strong>
            <span>personas capacitadas este año</span>
          </div>
          <div className="cifra">
            <strong>{resumen.datos.por_vencer + resumen.datos.vencidas}</strong>
            <span>
              por vencer o vencidas ({resumen.datos.por_vencer} / {resumen.datos.vencidas})
            </span>
          </div>
        </div>
      )}
      <div className="herramientas">
        <input
          type="search"
          placeholder="Buscar por empleado, expediente o curso"
          aria-label="Buscar capacitaciones"
          value={busqueda}
          onChange={(e) => {
            setBusqueda(e.target.value)
            setPagina(1)
          }}
        />
        <select
          aria-label="Filtrar por tipo"
          value={tipo}
          onChange={(e) => {
            setTipo(e.target.value)
            setPagina(1)
          }}
        >
          <option value="">Todos los tipos</option>
          {TIPOS.map((t) => (
            <option key={t} value={t}>
              {ETIQUETA_CAPACITACION[t]}
            </option>
          ))}
        </select>
        <div className="chips" role="group" aria-label="Filtrar por vigencia">
          {FILTROS.map(([clave, texto]) => (
            <button
              key={clave}
              className={estado === clave ? 'chip activo' : 'chip'}
              aria-pressed={estado === clave}
              onClick={() => {
                setEstado(clave)
                setPagina(1)
              }}
            >
              {texto}
            </button>
          ))}
        </div>
      </div>
      {error && <p className="error">{error}</p>}
      {datos && (
        <>
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Persona</th>
                <th>Capacitación</th>
                <th>Fecha</th>
                <th>Horas</th>
                <th>Vigencia</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {datos.results.map((r) => (
                <tr key={r.id}>
                  <td data-label="Persona">
                    <strong>{r.empleado_nombre}</strong>
                    <span className="sub">Exp. {r.empleado_expediente}</span>
                  </td>
                  <td data-label="Capacitación">
                    <strong>{r.nombre}</strong>
                    <span className="sub">
                      {ETIQUETA_CAPACITACION[r.tipo]}
                      {r.institucion && ` · ${r.institucion}`}
                    </span>
                  </td>
                  <td data-label="Fecha">
                    {soloDia(r.fecha)}
                    {r.vence && <span className="sub">Vence {soloDia(r.vence)}</span>}
                  </td>
                  <td data-label="Horas">{r.horas}</td>
                  <td data-label="Vigencia">
                    <EtiquetaVigencia r={r} />
                    {r.con_constancia && <span className="sub">Con PDF</span>}
                  </td>
                  <td>
                    <button className="btn secundario pequeno" onClick={() => setActivo(r)}>
                      Ver
                    </button>
                  </td>
                </tr>
              ))}
              {datos.results.length === 0 && (
                <tr>
                  <td colSpan={6}>Sin registros en esta vista.</td>
                </tr>
              )}
            </tbody>
          </table>
          <Paginacion pagina={pagina} total={datos.count} onCambio={setPagina} />
        </>
      )}
      {editando && (
        <FormRegistro
          registro={editando === 'nuevo' ? null : editando}
          onGuardado={() => {
            setEditando(null)
            refrescar('Capacitación guardada.')
          }}
          onCancelar={() => setEditando(null)}
        />
      )}
      {activo && (
        <PanelRegistro
          registro={activo}
          maneja={maneja}
          onEditar={() => {
            setEditando(activo)
            setActivo(null)
          }}
          onCambio={(actualizado, msg) => {
            setActivo(actualizado)
            refrescar(msg)
          }}
          onCerrar={() => setActivo(null)}
        />
      )}
    </>
  )
}

function FormRegistro({
  registro,
  onGuardado,
  onCancelar,
}: {
  registro: RegistroCapacitacion | null
  onGuardado: () => void
  onCancelar: () => void
}) {
  const { datos: empleados } = useDatos<{ id: number; nombre: string; expediente: string }[]>(
    '/capacitacion/registros/personas/',
    'No se pudo cargar la lista de empleados.',
  )
  const [empleado, setEmpleado] = useState(registro ? String(registro.empleado) : '')
  const [tipo, setTipo] = useState<TipoCapacitacion>(registro?.tipo ?? 'curso')
  const [nombre, setNombre] = useState(registro?.nombre ?? '')
  const [institucion, setInstitucion] = useState(registro?.institucion ?? '')
  const [horas, setHoras] = useState(String(registro?.horas ?? 0))
  const [fecha, setFecha] = useState(registro?.fecha ?? comoCampo())
  const [vence, setVence] = useState(registro?.vence ?? '')
  const [notas, setNotas] = useState(registro?.notas ?? '')
  const [errores, setErrores] = useState<ErroresDeFormulario>(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    const cuerpo = {
      empleado: Number(empleado),
      tipo,
      nombre: nombre.trim(),
      institucion: institucion.trim(),
      horas: Number(horas),
      fecha,
      vence: vence || null,
      notas: notas.trim(),
    }
    try {
      if (registro) {
        await api.patch(`/capacitacion/registros/${registro.id}/`, cuerpo)
      } else {
        await api.post('/capacitacion/registros/', cuerpo)
      }
      onGuardado()
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={registro ? 'Editar capacitación' : 'Registrar capacitación'}
      guardando={guardando}
      general={errores.general}
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
    >
      <Campo etiqueta="Empleado / docente" error={errores.campos.empleado}>
        {empleados ? (
          <select value={empleado} required onChange={(e) => setEmpleado(e.target.value)}>
            <option value="">Selecciona…</option>
            {empleados.map((e) => (
              <option key={e.id} value={e.id}>
                {e.nombre} ({e.expediente})
              </option>
            ))}
          </select>
        ) : (
          <input
            type="number"
            required
            placeholder="ID del empleado"
            value={empleado}
            onChange={(e) => setEmpleado(e.target.value)}
          />
        )}
      </Campo>
      <Campo etiqueta="Tipo" error={errores.campos.tipo}>
        <select value={tipo} onChange={(e) => setTipo(e.target.value as TipoCapacitacion)}>
          {TIPOS.map((t) => (
            <option key={t} value={t}>
              {ETIQUETA_CAPACITACION[t]}
            </option>
          ))}
        </select>
      </Campo>
      <Campo etiqueta="Nombre del curso o certificación" error={errores.campos.nombre}>
        <input
          value={nombre}
          maxLength={200}
          required
          onChange={(e) => setNombre(e.target.value)}
        />
      </Campo>
      <Campo etiqueta="Institución (opcional)" error={errores.campos.institucion}>
        <input
          value={institucion}
          maxLength={200}
          onChange={(e) => setInstitucion(e.target.value)}
        />
      </Campo>
      <Campo etiqueta="Horas" error={errores.campos.horas}>
        <input
          type="number"
          min={0}
          max={5000}
          value={horas}
          onChange={(e) => setHoras(e.target.value)}
        />
      </Campo>
      <Campo etiqueta="Fecha de obtención" error={errores.campos.fecha}>
        <input type="date" value={fecha} required onChange={(e) => setFecha(e.target.value)} />
      </Campo>
      <Campo etiqueta="Vence (opcional)" error={errores.campos.vence}>
        <input type="date" value={vence} onChange={(e) => setVence(e.target.value)} />
      </Campo>
      <Campo etiqueta="Notas (opcional)" error={errores.campos.notas}>
        <input value={notas} maxLength={500} onChange={(e) => setNotas(e.target.value)} />
      </Campo>
    </MarcoDeFormulario>
  )
}

function PanelRegistro({
  registro: r,
  maneja,
  onEditar,
  onCambio,
  onCerrar,
}: {
  registro: RegistroCapacitacion
  maneja: boolean
  onEditar: () => void
  onCambio: (nuevo: RegistroCapacitacion | null, msg: string) => void
  onCerrar: () => void
}) {
  const entrada = useRef<HTMLInputElement>(null)
  const [error, setError] = useState('')
  const [ocupado, setOcupado] = useState(false)

  async function subir(e: ChangeEvent<HTMLInputElement>) {
    const archivo = e.target.files?.[0]
    e.target.value = ''
    if (!archivo) return
    setOcupado(true)
    setError('')
    try {
      const form = new FormData()
      form.append('archivo', archivo)
      const nuevo = await api.postForm<RegistroCapacitacion>(
        `/capacitacion/registros/${r.id}/constancia/`,
        form,
      )
      onCambio(nuevo, 'Constancia PDF guardada.')
    } catch (err) {
      setError(primerMensaje(err))
    } finally {
      setOcupado(false)
    }
  }

  async function borrar() {
    if (!window.confirm(`¿Borrar «${r.nombre}»?`)) return
    setOcupado(true)
    try {
      await api.delete(`/capacitacion/registros/${r.id}/`)
      onCambio(null, 'Registro borrado.')
    } catch (err) {
      setError(primerMensaje(err))
      setOcupado(false)
    }
  }

  return (
    <Panel titulo={r.nombre} onCerrar={onCerrar}>
      <p>
        <EtiquetaVigencia r={r} />
      </p>
      <dl className="datos">
        <dt>Persona</dt>
        <dd>
          {r.empleado_nombre} (exp. {r.empleado_expediente})
        </dd>
        <dt>Tipo</dt>
        <dd>{ETIQUETA_CAPACITACION[r.tipo]}</dd>
        {r.institucion && (
          <>
            <dt>Institución</dt>
            <dd>{r.institucion}</dd>
          </>
        )}
        <dt>Horas</dt>
        <dd>{r.horas}</dd>
        <dt>Fecha</dt>
        <dd>{soloDia(r.fecha)}</dd>
        {r.vence && (
          <>
            <dt>Vence</dt>
            <dd>{soloDia(r.vence)}</dd>
          </>
        )}
        {r.notas && (
          <>
            <dt>Notas</dt>
            <dd>{r.notas}</dd>
          </>
        )}
      </dl>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="acciones">
        {r.con_constancia && (
          <button
            className="btn secundario"
            onClick={() =>
              void abrirArchivo(`/capacitacion/registros/${r.id}/constancia/`).catch((err) =>
                setError(mensajeDePdf(err)),
              )
            }
          >
            Abrir constancia PDF
          </button>
        )}
        {maneja && (
          <>
            <button className="btn secundario" onClick={onEditar}>
              Editar
            </button>
            <button className="btn peligro" disabled={ocupado} onClick={() => void borrar()}>
              Borrar
            </button>
          </>
        )}
      </div>
      {maneja && (
        <label className="campo">
          {r.con_constancia
            ? 'Reemplazar constancia (PDF, máx. 5 MB)'
            : 'Subir constancia (PDF, máx. 5 MB)'}
          <input
            ref={entrada}
            type="file"
            accept=".pdf,application/pdf"
            disabled={ocupado}
            onChange={(e) => void subir(e)}
          />
        </label>
      )}
    </Panel>
  )
}

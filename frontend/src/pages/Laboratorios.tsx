import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import type { MaterialLab, Pagina, PrestamoLab, ResumenLaboratorios } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import Paginacion from '../components/Paginacion'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, Casilla, MarcoDeFormulario } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import { usa } from '../modulos'
import { comoCampo, soloDia } from '../utils/fecha'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }
const FILTROS = [
  ['abiertos', 'Pendientes'],
  ['vencidos', 'Vencidos'],
  ['incidencias', 'Dañados / extraviados'],
  ['devuelto', 'Devueltos'],
  ['todos', 'Todos'],
] as const

const ESTADO_TXT: Record<PrestamoLab['estado'], string> = {
  prestado: 'En préstamo',
  devuelto: 'Devuelto',
  danado: 'Dañado',
  extraviado: 'Extraviado',
  resuelto: 'Resuelto',
}

function EtiquetaPrestamo({ p }: { p: PrestamoLab }) {
  if (p.estado === 'prestado' && p.vencido)
    return <span className="etiqueta cancelado">Vencido</span>
  if (p.estado === 'danado' || p.estado === 'extraviado')
    return <span className="etiqueta cancelado">{ESTADO_TXT[p.estado]}</span>
  if (p.estado === 'devuelto' || p.estado === 'resuelto')
    return <span className="etiqueta pagado">{ESTADO_TXT[p.estado]}</span>
  return <span className="etiqueta pendiente">{ESTADO_TXT[p.estado]}</span>
}

/** Control de préstamos y devoluciones de herramienta de talleres y laboratorios. */
export default function Laboratorios() {
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const [estado, setEstado] = useState('abiertos')
  const [taller, setTaller] = useState('')
  const [busqueda, setBusqueda] = useState('')
  const [pagina, setPagina] = useState(1)
  const [nuevo, setNuevo] = useState(false)
  const [activo, setActivo] = useState<PrestamoLab | null>(null)
  const maneja = Boolean(perfil?.es_admin || perfil?.permisos?.maneja_laboratorios)

  const filtros = new URLSearchParams({ estado, taller, q: busqueda.trim(), page: String(pagina) })
  const { datos, error, recargar } = useDatos<Pagina<PrestamoLab>>(
    `/laboratorios/prestamos/?${filtros}`,
    'No se pudieron cargar los préstamos.',
  )
  const resumen = useDatos<ResumenLaboratorios>(
    '/laboratorios/material/resumen/',
    'No se pudo cargar el resumen de talleres.',
  )

  function refrescar(msg: string) {
    avisar(msg)
    recargar()
    resumen.recargar()
    setNuevo(false)
    setActivo(null)
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Préstamos de laboratorios</h1>
        <div className="acciones">
          <button className="btn" onClick={() => setNuevo(true)}>
            Registrar préstamo
          </button>
          <Link className="btn secundario" to="/laboratorios/material">
            Ver material prestable
          </Link>
        </div>
      </div>
      <p className="ayuda">
        Quien tenga material sin devolver, dañado o extraviado no puede recibir la constancia de no
        adeudo hasta resolverlo.
      </p>
      {resumen.datos && (
        <div className="cifras">
          <div className="cifra">
            <strong>{resumen.datos.en_prestamo}</strong>
            <span>en préstamo</span>
          </div>
          <div className="cifra">
            <strong>{resumen.datos.vencidos}</strong>
            <span>vencidos</span>
          </div>
          <div className="cifra">
            <strong>{resumen.datos.incidencias}</strong>
            <span>dañados o extraviados</span>
          </div>
        </div>
      )}
      <div className="herramientas">
        <input
          type="search"
          placeholder="Buscar por matrícula, nombre o material"
          aria-label="Buscar préstamos"
          value={busqueda}
          onChange={(e) => {
            setBusqueda(e.target.value)
            setPagina(1)
          }}
        />
        {(resumen.datos?.talleres.length ?? 0) > 0 && (
          <select
            aria-label="Filtrar por taller"
            value={taller}
            onChange={(e) => {
              setTaller(e.target.value)
              setPagina(1)
            }}
          >
            <option value="">Todos los talleres</option>
            {resumen.datos?.talleres.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        )}
        <div className="chips" role="group" aria-label="Filtrar por estado">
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
                <th>Material</th>
                <th>Quién lo tiene</th>
                <th>Cantidad</th>
                <th>Fecha límite</th>
                <th>Estado</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {datos.results.map((p) => (
                <tr key={p.id}>
                  <td data-label="Material">
                    <strong>{p.material_nombre}</strong>
                    <span className="sub">{p.taller}</span>
                  </td>
                  <td data-label="Quién lo tiene">
                    {p.persona_tipo === 'alumno' ? (
                      <Link to={`/expediente/${encodeURIComponent(p.persona_clave)}`}>
                        {p.persona_nombre}
                      </Link>
                    ) : (
                      p.persona_nombre
                    )}
                    <span className="sub">
                      {p.persona_tipo === 'alumno' ? 'Matrícula' : 'Expediente'} {p.persona_clave}
                    </span>
                  </td>
                  <td data-label="Cantidad">{p.cantidad}</td>
                  <td data-label="Fecha límite">{soloDia(p.fecha_limite)}</td>
                  <td data-label="Estado">
                    <EtiquetaPrestamo p={p} />
                  </td>
                  <td>
                    <button className="btn secundario pequeno" onClick={() => setActivo(p)}>
                      Ver
                    </button>
                  </td>
                </tr>
              ))}
              {datos.results.length === 0 && (
                <tr>
                  <td colSpan={6}>No hay préstamos en esta vista.</td>
                </tr>
              )}
            </tbody>
          </table>
          <Paginacion pagina={pagina} total={datos.count} onCambio={setPagina} />
        </>
      )}
      {nuevo && (
        <FormPrestamo
          onGuardado={() => refrescar('Préstamo registrado.')}
          onCancelar={() => setNuevo(false)}
        />
      )}
      {activo && (
        <PanelPrestamo
          prestamo={activo}
          maneja={maneja}
          conMantenimiento={usa(perfil, 'mantenimiento')}
          onActualizado={(msg) => refrescar(msg)}
          onCerrar={() => setActivo(null)}
        />
      )}
    </>
  )
}

function FormPrestamo({
  onGuardado,
  onCancelar,
}: {
  onGuardado: () => void
  onCancelar: () => void
}) {
  const { datos: materiales } = useDatos<MaterialLab[]>(
    '/laboratorios/material/para-prestar/',
    'No se pudo cargar el material.',
  )
  const [material, setMaterial] = useState('')
  const [cantidad, setCantidad] = useState('1')
  const [tipo, setTipo] = useState<'alumno' | 'empleado'>('alumno')
  const [clave, setClave] = useState('')
  const [limite, setLimite] = useState(comoCampo())
  const [notas, setNotas] = useState('')
  const [errores, setErrores] = useState<ErroresDeFormulario>(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    try {
      await api.post('/laboratorios/prestamos/', {
        material: Number(material),
        cantidad: Number(cantidad),
        tipo_persona: tipo,
        clave: clave.trim(),
        fecha_limite: limite,
        notas: notas.trim(),
      })
      onGuardado()
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo="Registrar préstamo"
      boton="Prestar"
      guardando={guardando}
      general={errores.general}
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
    >
      <Campo etiqueta="Material" error={errores.campos.material}>
        <select value={material} required onChange={(e) => setMaterial(e.target.value)}>
          <option value="">Selecciona…</option>
          {materiales?.map((m) => (
            <option key={m.id} value={m.id}>
              {m.nombre} — {m.taller} ({m.disponibles} disp.)
            </option>
          ))}
        </select>
      </Campo>
      {materiales?.length === 0 && (
        <p className="ayuda">Por ahora no hay material disponible para prestar.</p>
      )}
      <Campo etiqueta="Cantidad" error={errores.campos.cantidad}>
        <input
          type="number"
          min={1}
          max={materiales?.find((m) => String(m.id) === material)?.disponibles}
          required
          value={cantidad}
          onChange={(e) => setCantidad(e.target.value)}
        />
      </Campo>
      <div className="chips" role="group" aria-label="Tipo de persona">
        {(['alumno', 'empleado'] as const).map((t) => (
          <button
            key={t}
            type="button"
            className={tipo === t ? 'chip activo' : 'chip'}
            aria-pressed={tipo === t}
            onClick={() => setTipo(t)}
          >
            {t === 'alumno' ? 'Alumno' : 'Empleado / docente'}
          </button>
        ))}
      </div>
      <Campo etiqueta={tipo === 'alumno' ? 'Matrícula' : 'Expediente'} error={errores.campos.clave}>
        <input value={clave} required onChange={(e) => setClave(e.target.value)} />
      </Campo>
      <Campo etiqueta="Fecha límite de devolución" error={errores.campos.fecha_limite}>
        <input
          type="date"
          min={comoCampo()}
          value={limite}
          required
          onChange={(e) => setLimite(e.target.value)}
        />
      </Campo>
      <Campo etiqueta="Notas (opcional)" error={errores.campos.notas}>
        <input value={notas} maxLength={500} onChange={(e) => setNotas(e.target.value)} />
      </Campo>
    </MarcoDeFormulario>
  )
}

function PanelPrestamo({
  prestamo: p,
  maneja,
  conMantenimiento,
  onActualizado,
  onCerrar,
}: {
  prestamo: PrestamoLab
  maneja: boolean
  conMantenimiento: boolean
  onActualizado: (msg: string) => void
  onCerrar: () => void
}) {
  const [estado, setEstado] = useState<'devuelto' | 'danado' | 'extraviado'>('devuelto')
  const [cantidad, setCantidad] = useState(String(p.cantidad))
  const [nota, setNota] = useState('')
  const [reportar, setReportar] = useState(true)
  const [error, setError] = useState('')
  const [ocupado, setOcupado] = useState(false)

  async function enviarDevolucion() {
    setOcupado(true)
    setError('')
    try {
      await api.post(`/laboratorios/prestamos/${p.id}/devolver/`, {
        estado,
        cantidad: Number(cantidad),
        nota: nota.trim(),
        reportar_falla: estado === 'danado' && reportar,
      })
      onActualizado('Devolución registrada.')
    } catch (e) {
      setError(primerMensaje(e))
      setOcupado(false)
    }
  }

  async function resolverIncidencia() {
    setOcupado(true)
    setError('')
    try {
      await api.post(`/laboratorios/prestamos/${p.id}/resolver/`, { nota: nota.trim() })
      onActualizado('Incidencia resuelta.')
    } catch (e) {
      setError(primerMensaje(e))
      setOcupado(false)
    }
  }

  return (
    <Panel titulo={`${p.material_nombre} (${p.cantidad})`} onCerrar={onCerrar}>
      <p>
        <EtiquetaPrestamo p={p} />
      </p>
      <dl className="datos">
        <dt>Taller</dt>
        <dd>{p.taller}</dd>
        <dt>Persona</dt>
        <dd>
          {p.persona_nombre} ({p.persona_clave})
        </dd>
        <dt>Fecha límite</dt>
        <dd>{soloDia(p.fecha_limite)}</dd>
        <dt>Prestó</dt>
        <dd>{p.prestado_por}</dd>
        {p.notas && (
          <>
            <dt>Notas</dt>
            <dd>{p.notas}</dd>
          </>
        )}
        {p.nota_devolucion && (
          <>
            <dt>Devolución / resolución</dt>
            <dd className="texto-libre">{p.nota_devolucion}</dd>
          </>
        )}
      </dl>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {p.estado === 'prestado' && (
        <form
          className="edicion edicion-campos"
          onSubmit={(e) => {
            e.preventDefault()
            void enviarDevolucion()
          }}
        >
          <Campo etiqueta="¿Cómo regresó?">
            <select
              value={estado}
              onChange={(e) => setEstado(e.target.value as 'devuelto' | 'danado' | 'extraviado')}
            >
              <option value="devuelto">Bien</option>
              <option value="danado">Dañado</option>
              <option value="extraviado">Extraviado</option>
            </select>
          </Campo>
          {p.cantidad > 1 && (
            <>
              <Campo etiqueta="¿Cuántos?">
                <input
                  type="number"
                  min={1}
                  max={p.cantidad}
                  required
                  value={cantidad}
                  onChange={(e) => setCantidad(e.target.value)}
                />
              </Campo>
              <p className="ayuda">
                Se prestaron {p.cantidad}. Si no son todos, los demás se siguen debiendo.
              </p>
            </>
          )}
          <Campo etiqueta={estado === 'devuelto' ? 'Observaciones (opcional)' : '¿Qué pasó?'}>
            <input
              value={nota}
              required={estado !== 'devuelto'}
              maxLength={500}
              onChange={(e) => setNota(e.target.value)}
            />
          </Campo>
          {estado === 'danado' && conMantenimiento && (
            <Casilla
              etiqueta="Abrir reporte de falla en Mantenimiento"
              marcada={reportar}
              onCambio={setReportar}
            />
          )}
          <button className="btn" disabled={ocupado}>
            {ocupado ? 'Guardando…' : 'Registrar devolución'}
          </button>
        </form>
      )}
      {(p.estado === 'danado' || p.estado === 'extraviado') && maneja && (
        <form
          className="edicion edicion-campos"
          onSubmit={(e) => {
            e.preventDefault()
            void resolverIncidencia()
          }}
        >
          <Campo etiqueta="¿Cómo se resolvió?">
            <input
              value={nota}
              required
              maxLength={500}
              placeholder="Ej. Se repuso el multímetro."
              onChange={(e) => setNota(e.target.value)}
            />
          </Campo>
          <button className="btn" disabled={ocupado}>
            {ocupado ? 'Guardando…' : 'Marcar como resuelto'}
          </button>
        </form>
      )}
    </Panel>
  )
}

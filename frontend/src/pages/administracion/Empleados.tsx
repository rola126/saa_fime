import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../../api/client'
import { listaDeErrores, primerMensaje } from '../../api/errores'
import { guardarArchivo } from '../../api/reportes'
import type { CargaEmpleados, Empleado, Pagina } from '../../api/types'
import { useDatos } from '../../api/useDatos'
import { useAvisar } from '../../components/administracion/contextoAvisos'

/** «2010-08-16» → «16/08/2010», sin pasar por la zona horaria. */
const dia = (iso: string | null) => (iso ? iso.split('-').reverse().join('/') : '—')

export default function Empleados() {
  const avisar = useAvisar()
  const [busqueda, setBusqueda] = useState('')
  const [pagina, setPagina] = useState(1)
  const [archivo, setArchivo] = useState<File | null>(null)
  const [errores, setErrores] = useState<string[]>([])
  const [cargando, setCargando] = useState(false)
  const [creandoCuentas, setCreandoCuentas] = useState(false)
  const [credenciales, setCredenciales] = useState<
    { expediente: string; nombre: string; username: string; password: string }[] | null
  >(null)
  const entrada = useRef<HTMLInputElement>(null)
  const { datos, error, recargar } = useDatos<Pagina<Empleado>>(
    `/gestion/empleados/?q=${encodeURIComponent(busqueda.trim())}&page=${pagina}`,
    'No se pudo cargar la lista de empleados.',
  )
  const paginas = Math.max(1, Math.ceil((datos?.count ?? 0) / 50))

  async function descargar() {
    try {
      const blob = await api.blob('/gestion/empleados/machote/')
      guardarArchivo(blob, 'machote_empleados.xlsx')
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  async function crearCuentasDocentes() {
    if (
      !window.confirm(
        '¿Crear cuentas con el grupo «Docentes» para los empleados que todavía no tienen usuario?',
      )
    )
      return
    setCreandoCuentas(true)
    try {
      const r = await api.post<{
        creadas: { expediente: string; nombre: string; username: string; password: string }[]
        ya_existian: number
      }>('/gestion/empleados/cuentas-docentes/', {})
      setCredenciales(r.creadas)
      avisar(
        r.creadas.length
          ? `Se crearon ${r.creadas.length} cuentas de docentes (${r.ya_existian} ya tenían).`
          : `Todos los empleados ya tenían cuenta (${r.ya_existian}).`,
      )
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    } finally {
      setCreandoCuentas(false)
    }
  }

  function descargarCsv() {
    if (!credenciales) return
    const escapar = (v: string) => `"${v.replace(/"/g, '""')}"`
    const filas = [
      ['Expediente', 'Nombre', 'Usuario', 'Contraseña inicial'],
      ...credenciales.map((c) => [c.expediente, c.nombre, c.username, c.password]),
    ]
    const csv = filas.map((f) => f.map(escapar).join(',')).join('\n')
    guardarArchivo(
      new Blob([`\uFEFF${csv}`], { type: 'text/csv;charset=utf-8' }),
      'cuentas_docentes.csv',
    )
  }

  async function cargar(e: FormEvent) {
    e.preventDefault()
    if (!archivo) return
    setCargando(true)
    setErrores([])
    try {
      const formulario = new FormData()
      formulario.append('archivo', archivo)
      const r = await api.postForm<CargaEmpleados>('/gestion/empleados/importar/', formulario)
      avisar(
        `Empleados: ${r.nuevos} nuevos, ${r.actualizados} actualizados, ${r.sin_cambios} sin cambios.`,
      )
      setArchivo(null)
      if (entrada.current) entrada.current.value = ''
      recargar()
    } catch (err) {
      setErrores(listaDeErrores(err, 'archivo'))
    } finally {
      setCargando(false)
    }
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Empleados</h1>
        <div className="acciones">
          <button
            className="btn"
            disabled={creandoCuentas}
            onClick={() => void crearCuentasDocentes()}
          >
            {creandoCuentas ? 'Creando cuentas…' : 'Crear cuentas de docentes'}
          </button>
          <button className="btn secundario" onClick={() => void descargar()}>
            Descargar machote
          </button>
        </div>
      </div>
      {credenciales && credenciales.length > 0 && (
        <section className="aviso alerta" aria-label="Credenciales creadas">
          <p>
            <strong>Se crearon {credenciales.length} cuentas.</strong> Estas contraseñas solo se
            muestran esta vez: imprímelas o descárgalas y entrégalas en mano.
          </p>
          <div className="acciones">
            <button type="button" className="btn secundario pequeno" onClick={() => window.print()}>
              Imprimir
            </button>
            <button type="button" className="btn secundario pequeno" onClick={descargarCsv}>
              Descargar CSV
            </button>
            <button
              type="button"
              className="btn secundario pequeno"
              onClick={() => setCredenciales(null)}
            >
              Ocultar
            </button>
          </div>
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Expediente</th>
                <th>Nombre</th>
                <th>Usuario</th>
                <th>Contraseña inicial</th>
              </tr>
            </thead>
            <tbody>
              {credenciales.map((c) => (
                <tr key={c.expediente}>
                  <td data-label="Expediente">{c.expediente}</td>
                  <td data-label="Nombre">{c.nombre}</td>
                  <td data-label="Usuario">{c.username}</td>
                  <td data-label="Contraseña inicial">
                    <code>{c.password}</code>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
      <p className="ayuda">
        Descarga el machote, llénalo en Excel (un empleado por renglón, fechas como día/mes/año) y
        súbelo aquí. Quien ya está se actualiza por su expediente; nadie se borra, y una celda vacía
        no borra lo que ya había.
      </p>
      <form className="herramientas" onSubmit={cargar}>
        <label>
          Machote lleno
          <input
            ref={entrada}
            type="file"
            accept=".xlsx"
            onChange={(e) => {
              setArchivo(e.target.files?.[0] ?? null)
              setErrores([])
            }}
          />
        </label>
        <button className="btn" disabled={!archivo || cargando}>
          {cargando ? 'Cargando…' : 'Cargar empleados'}
        </button>
      </form>
      {errores.length > 0 && (
        <ul className="errores-texto" role="alert">
          {errores.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      )}
      <div className="herramientas">
        <input
          type="search"
          placeholder="Buscar por expediente o nombre"
          aria-label="Buscar empleados"
          value={busqueda}
          onChange={(e) => {
            setBusqueda(e.target.value)
            setPagina(1)
          }}
        />
      </div>
      {error && <p className="error">{error}</p>}
      {datos && (
        <>
          <p>{datos.count} empleado(s)</p>
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Expediente</th>
                <th>Nombre</th>
                <th>Puesto</th>
                <th>Fecha de ingreso</th>
                <th>Inicio de relación laboral</th>
              </tr>
            </thead>
            <tbody>
              {datos.results.map((p) => (
                <tr key={p.id}>
                  <td data-label="Expediente">{p.expediente}</td>
                  <td data-label="Nombre">{p.nombre}</td>
                  <td data-label="Puesto">{p.puesto || '—'}</td>
                  <td data-label="Fecha de ingreso">{dia(p.fecha_ingreso)}</td>
                  <td data-label="Inicio laboral">{dia(p.fecha_relacion_laboral)}</td>
                </tr>
              ))}
              {datos.results.length === 0 && (
                <tr>
                  <td colSpan={5}>Sin empleados.</td>
                </tr>
              )}
            </tbody>
          </table>
          {paginas > 1 && (
            <div className="paginacion">
              <button
                className="btn secundario"
                disabled={pagina <= 1}
                onClick={() => setPagina(pagina - 1)}
              >
                ← Anterior
              </button>
              <span>
                Página {pagina} de {paginas}
              </span>
              <button
                className="btn secundario"
                disabled={pagina >= paginas}
                onClick={() => setPagina(pagina + 1)}
              >
                Siguiente →
              </button>
            </div>
          )}
        </>
      )}
    </>
  )
}

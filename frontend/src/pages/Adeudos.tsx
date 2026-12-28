import { Fragment, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { erroresDeFormulario, primerMensaje } from '../api/errores'
import type { ErroresDeFormulario } from '../api/errores'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import { guardarArchivo } from '../api/reportes'
import type {
  Adeudo,
  Carrera,
  Concepto,
  Cuenta,
  CuentaDetalle,
  Pagina,
  ResumenAdeudos,
} from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import CargarExcel from '../components/CargarExcel'
import HojasPorCarrera from '../components/HojasPorCarrera'
import type { DeCarrera } from '../components/HojasPorCarrera'
import Paginacion from '../components/Paginacion'
import QueSePaga from '../components/QueSePaga'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Campo, Casilla, MarcoDeFormulario } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import { ponePrecios } from '../modulos'
import { haceCuanto, soloDia } from '../utils/fecha'
import { pesos } from '../utils/pesos'
import { contiene } from '../utils/texto'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }
/** Lo que se cobra cuando el padrón dice que alguien se fue o volvió. */
const CAMBIOS = [
  { palabra: 'baja', la: 'la baja', uno: 'causó baja', varios: 'causaron baja' },
  { palabra: 'reingreso', la: 'el reingreso', uno: 'reingresó', varios: 'reingresaron' },
] as const
const FILTROS = [
  ['deben', 'Deben'],
  ['al_corriente', 'Al corriente'],
  ['sin_revisar', 'Sin revisar'],
  ['', 'Todos'],
] as const

function Estado({ de }: { de: Pick<Cuenta, 'debe' | 'revisado'> }) {
  if (de.debe) return <span className="etiqueta pendiente">Debe {pesos(de.debe)}</span>
  return de.revisado ? (
    <span className="etiqueta pagado">Al corriente</span>
  ) : (
    <span className="etiqueta">Sin revisar</span>
  )
}

/** Lo que deben los alumnos; `/adeudos/:matricula` abre la cuenta de uno. */
export default function Adeudos() {
  const { matricula } = useParams()
  const navegar = useNavigate()
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const [estado, setEstado] = useState('deben')
  const [cobro, setCobro] = useState('')
  const [carrera, setCarrera] = useState('')
  const [busqueda, setBusqueda] = useState('')
  const [pagina, setPagina] = useState(1)
  const [abierto, setAbierto] = useState<
    'varios' | 'fichas' | 'revisar' | 'quitar' | 'plazo' | null
  >(null)
  const [porDeshacer, setPorDeshacer] = useState<ResumenAdeudos['cargas'][number] | null>(null)
  const [sinCobrar, setSinCobrar] = useState<(typeof CAMBIOS)[number] | null>(null)
  const [propuesta, setPropuesta] = useState({ concepto: '', matriculas: '' })
  const carga = perfil?.es_admin || perfil?.permisos?.carga_adeudos === true
  const ponePlazo = perfil?.es_admin || perfil?.permisos?.pone_plazo === true
  // Se busca entre todos: también a quien no debe, para cargarle algo.
  const q = busqueda.trim()
  const cual = q ? '' : estado
  const filtros = new URLSearchParams({
    estado: cual,
    cobro: q ? '' : cobro,
    carrera: q ? '' : carrera,
    q,
  })
  const { datos, error, recargar } = useDatos<Pagina<Cuenta>>(
    `/pagos/cuentas/?${filtros}&page=${pagina}`,
    'No se pudo cargar la lista.',
  )
  const resumen = useDatos<ResumenAdeudos>(
    '/pagos/adeudos/resumen/',
    'No se pudo cargar el resumen.',
  )
  const conceptos = useDatos<Concepto[]>(
    '/pagos/conceptos/',
    'No se pudieron cargar los conceptos.',
  )
  const carreras = useDatos<Carrera[]>('/carreras/', 'No se pudieron cargar las carreras.')
  const cobrables = conceptos.datos?.filter((c) => c.activo && c.en_cuenta)
  const r = resumen.datos

  function ver(nuevo: { estado?: string; cobro?: string }) {
    setBusqueda('')
    setEstado(nuevo.estado ?? '')
    setCobro(nuevo.cobro ?? '')
    setPagina(1)
  }

  function cambio(aviso?: string) {
    if (aviso) avisar(aviso)
    recargar()
    resumen.recargar()
  }

  /** Abre «Cobrar a varios»; con alumnos, ya con ellos y lo que se les cobra. */
  function cobrar(alumnos: { matricula: string; nombre: string }[], suyos: Concepto[]) {
    setPropuesta({
      concepto: suyos.length === 1 ? String(suyos[0].id) : '',
      matriculas: alumnos.map((a) => `${a.matricula} ${a.nombre}`).join('\n'),
    })
    setAbierto('varios')
  }

  async function descargar(ruta: string, nombre: string) {
    try {
      guardarArchivo(await api.blob(`/pagos/cuentas/${ruta}`), nombre)
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Adeudos</h1>
        {carga && cobrables && cobrables.length > 0 && (
          <button className="btn" onClick={() => cobrar([], [])}>
            Cobrar a varios
          </button>
        )}
      </div>
      <p className="ayuda">
        Lo que debe cada alumno de cada ciclo: cuotas, exámenes, reingresos y bajas. Se paga con su
        ficha y, al validarla, queda pagado solo.
      </p>
      {cobrables?.length === 0 && (
        <p className="aviso alerta">
          Falta decir qué se cobra así (cuota interna, extraordinario, quinta oportunidad, examen
          especial, reingreso, baja…) y cuánto cuesta.{' '}
          {perfil && ponePrecios(perfil) ? (
            <>
              Ponles precio en <Link to="/administracion/conceptos">Conceptos y precios</Link>.
            </>
          ) : (
            'Los precios los pone el administrador o el secretario administrativo.'
          )}
        </p>
      )}
      {(resumen.error || conceptos.error || carreras.error) && (
        <p className="error">{resumen.error || conceptos.error || carreras.error}</p>
      )}
      {r && (
        <div className="cifras">
          <Cifra numero={pesos(r.por_cobrar)} texto="nos deben" />
          <Cifra numero={r.deben} texto={r.deben === 1 ? 'alumno debe' : 'alumnos deben'} />
          <Cifra numero={r.al_corriente} texto="van al corriente" />
          <Cifra numero={r.sin_revisar} texto="falta revisar si debían de antes" />
        </div>
      )}
      {r?.cuota && (
        <p className={r.cuota.dias_para_pagar === null ? 'aviso alerta' : 'ayuda'}>
          {r.cuota.dias_para_pagar === null
            ? `Falta decir cuántos días tienen para pagar «${r.cuota.nombre}». Mientras, la de este ciclo no les impide pedir otros servicios. `
            : `Tienen ${enDias(r.cuota.dias_para_pagar)} para pagar «${r.cuota.nombre}» desde que se les carga; después no pueden pedir otro servicio. `}
          {ponePlazo ? (
            <button className="como-enlace" onClick={() => setAbierto('plazo')}>
              {r.cuota.dias_para_pagar === null ? 'Poner los días' : 'Cambiar los días'}
            </button>
          ) : (
            'Lo pone el secretario administrativo.'
          )}
        </p>
      )}
      {carga && r?.cuota && r.cuota.dias_para_pagar !== null && (
        <p>
          <button className="btn secundario" onClick={() => setAbierto('fichas')}>
            Imprimir las fichas de una carrera
          </button>
        </p>
      )}
      {carga && r && r.ya_no_son_alumnos > 0 && (
        <p className="aviso alerta">
          {r.ya_no_son_alumnos === 1
            ? 'Una persona que ya no está activa tiene'
            : `${r.ya_no_son_alumnos} que ya no están activos tienen`}{' '}
          cargada la cuota del ciclo.{' '}
          <button className="como-enlace" onClick={() => setAbierto('quitar')}>
            Quitársela
          </button>
        </p>
      )}
      {carga &&
        r &&
        cobrables &&
        CAMBIOS.map((c) => {
          const alumnos = r.sin_su_cobro[c.palabra]
          const suyos = cobrables.filter((x) => contiene(x.nombre, c.palabra))
          if (alumnos.length === 0) return null
          return (
            <p key={c.palabra} className="aviso alerta">
              {alumnos.length === 1
                ? `${alumnos[0].nombre} ${c.uno} y no se le ha cobrado.`
                : `${alumnos.length} alumnos ${c.varios} y no se les ha cobrado.`}{' '}
              {suyos.length > 0 ? (
                <button className="como-enlace" onClick={() => cobrar(alumnos, suyos)}>
                  Cobrar {c.la}
                </button>
              ) : (
                `Falta su precio en Conceptos y precios.`
              )}{' '}
              <button className="como-enlace" onClick={() => setSinCobrar(c)}>
                No le{alumnos.length > 1 && 's'} toca
              </button>
            </p>
          )
        })}
      {r && r.cobros.length > 0 && (
        <table className="tabla-montos">
          <thead>
            <tr>
              <th>Cobro</th>
              <th>Pagado</th>
              <th>Falta</th>
            </tr>
          </thead>
          <tbody>
            {r.cobros.map((c) => (
              <tr key={c.cobro}>
                <td>
                  <button
                    aria-pressed={!q && cobro === c.cobro}
                    onClick={() => ver(cobro === c.cobro ? { estado: 'deben' } : c)}
                  >
                    {c.nombre}
                  </button>
                </td>
                <td>
                  {pesos(c.pagado)}
                  <span className="sub">
                    {c.pagados} de {c.cargados}
                  </span>
                </td>
                <td>{pesos(c.falta)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {r && r.cobros.length > 0 && (
        <p>
          <button
            className="btn secundario"
            onClick={() => void descargar('cuotas/', 'cuotas.xlsx')}
          >
            Descargar qué ciclos ha pagado cada quien
          </button>
        </p>
      )}
      {carga && r && r.cargas.length > 0 && (
        <details className="mes ancho">
          <summary>
            <strong>Deshacer algo que se cargó mal</strong>
          </summary>
          <ul className="renglones">
            {r.cargas.map((c) => (
              <li key={c.cargado}>
                {c.nombre}: {enAlumnos(c.alumnos)}, {pesos(c.total)}
                <span className="sub">
                  Lo cargó {c.por}, {haceCuanto(c.cargado)}.{' '}
                  <button
                    className="como-enlace"
                    aria-label={`Deshacer ${c.nombre}`}
                    onClick={() => setPorDeshacer(c)}
                  >
                    Deshacer
                  </button>
                </span>
              </li>
            ))}
          </ul>
        </details>
      )}
      <div className="herramientas">
        <input
          type="search"
          placeholder="Buscar a un alumno por nombre o matrícula"
          aria-label="Buscar alumno"
          value={busqueda}
          onChange={(e) => {
            setBusqueda(e.target.value)
            setPagina(1)
          }}
        />
        <select
          aria-label="Filtrar por carrera"
          value={q ? '' : carrera}
          onChange={(e) => {
            setBusqueda('')
            setCarrera(e.target.value)
            setPagina(1)
          }}
        >
          <option value="">Todas las carreras</option>
          {carreras.datos?.map((c) => (
            <option key={c.id}>{c.nombre}</option>
          ))}
        </select>
        <div className="chips" role="group" aria-label="Filtrar">
          {FILTROS.map(([clave, texto]) => {
            const activo = cual === clave && (q !== '' || !cobro)
            return (
              <button
                key={clave}
                className={activo ? 'chip activo' : 'chip'}
                aria-pressed={activo}
                onClick={() => ver({ estado: clave })}
              >
                {texto}
              </button>
            )
          })}
        </div>
      </div>
      {error && <p className="error">{error}</p>}
      {datos && (
        <>
          <ul className="derivaciones">
            {datos.results.map((a) => (
              <li key={a.matricula}>
                <Link to={`/adeudos/${encodeURIComponent(a.matricula)}`}>{a.nombre}</Link>
                <span>
                  <Estado de={a} />
                </span>
                <span className="entero">
                  {[a.matricula, a.carrera, ...a.adeudos].filter(Boolean).join('. ')}
                </span>
              </li>
            ))}
          </ul>
          {datos.count === 0 && (
            <p className="vacio">{q ? 'Nadie coincide.' : 'No hay nadie en esta lista.'}</p>
          )}
          <Paginacion pagina={pagina} total={datos.count} onCambio={setPagina} />
          {datos.count > 0 && (
            <p>
              <button
                className="btn secundario"
                onClick={() => void descargar(`excel/?${filtros}`, 'adeudos.xlsx')}
              >
                Descargar esta lista en Excel
              </button>
            </p>
          )}
        </>
      )}
      {carga && cobrables && cobrables.length > 0 && (
        <>
          <h2>Lo que deben de antes</h2>
          <CargarExcel<{ nuevos: number; ya_estaban: number }>
            que="adeudos"
            ruta="/pagos/adeudos/"
            onCargado={(c) =>
              cambio(
                `Adeudos: ${c.nuevos} cargados${c.ya_estaban ? `, ${c.ya_estaban} ya estaban` : ''}.`,
              )
            }
          >
            Un renglón por cada cosa que debe un alumno. En Concepto escribe uno de estos:{' '}
            {cobrables.map((c) => c.nombre).join(', ')}. El ciclo, como 2026-2 (agosto – diciembre)
            o 2027-1 (enero – junio). En Detalle, la materia del examen. Sin monto se cobra el
            precio de hoy. Si subes el mismo archivo otra vez, nada se repite.
          </CargarExcel>
          {r && r.sin_revisar > 0 && (
            <p>
              <button className="btn secundario" onClick={() => setAbierto('revisar')}>
                Ya cargué a todos los que deben
              </button>
            </p>
          )}
        </>
      )}
      {abierto === 'varios' && cobrables && r && (
        <CobrarAVarios
          propuesta={propuesta}
          conceptos={cobrables}
          resumen={r}
          onHecho={(aviso) => {
            setAbierto(null)
            cambio(aviso)
          }}
          onCancelar={() => setAbierto(null)}
        />
      )}
      {abierto === 'fichas' && r?.cuota && (
        <FichasPorCarrera cuota={r.cuota.nombre} onCerrar={() => setAbierto(null)} />
      )}
      {abierto === 'plazo' && r?.cuota && (
        <PonerPlazo
          dias={r.cuota.dias_para_pagar}
          onHecho={(aviso) => {
            setAbierto(null)
            cambio(aviso)
          }}
          onCancelar={() => setAbierto(null)}
        />
      )}
      {abierto === 'revisar' && r && (
        <EnTodos<{ revisados: number }>
          titulo="Ya cargué a todos los que deben"
          ruta="/pagos/cuentas/revisar-a-todos/"
          listo={({ revisados }) =>
            `Listo: ${revisados} alumnos revisados. Los que no deben nada van al corriente.`
          }
          onHecho={(aviso) => {
            setAbierto(null)
            cambio(aviso)
          }}
          onCancelar={() => setAbierto(null)}
        >
          Los {r.sin_revisar} alumnos activos que faltan quedan como revisados: quien no tenga nada
          cargado sale «Al corriente» y así lo ve en su página. Si después aparece algo que debía,
          se le carga igual.
        </EnTodos>
      )}
      {porDeshacer && (
        <EnTodos<{ quitados: number }>
          titulo="Deshacer lo que se cargó"
          ruta="/pagos/adeudos/deshacer/"
          cuerpo={{ cargado: porDeshacer.cargado }}
          boton="Deshacer"
          listo={({ quitados }) => `Listo: se quitaron ${quitados}.`}
          onHecho={(aviso) => {
            setPorDeshacer(null)
            cambio(aviso)
          }}
          onCancelar={() => setPorDeshacer(null)}
        >
          Se le quita a {enAlumnos(porDeshacer.alumnos)}: {porDeshacer.nombre},{' '}
          {pesos(porDeshacer.total)} en total. Después lo puedes volver a cargar bien. A quien ya
          tiene su ficha para pagarlo no se le quita: revísalo en su cuenta.
        </EnTodos>
      )}
      {sinCobrar && r && (
        <EnTodos<{ quitados: number }>
          titulo={`No cobrar ${sinCobrar.la}`}
          ruta={`/pagos/adeudos/no-les-toca/${sinCobrar.palabra}/`}
          cuerpo={{ matriculas: r.sin_su_cobro[sinCobrar.palabra].map((a) => a.matricula) }}
          listo={({ quitados }) => `Listo: ya no se avisa de ${enAlumnos(quitados)}.`}
          onHecho={(aviso) => {
            setSinCobrar(null)
            cambio(aviso)
          }}
          onCancelar={() => setSinCobrar(null)}
        >
          Ya no se va a avisar de:{' '}
          {r.sin_su_cobro[sinCobrar.palabra].map((a) => a.nombre).join(', ')}. Si a alguno sí le
          toca, cancela y cóbraselo primero.
        </EnTodos>
      )}
      {abierto === 'quitar' && r && (
        <EnTodos<{ quitados: number }>
          titulo="Quitar la cuota a quien ya no es alumno"
          ruta="/pagos/adeudos/ya-no-son-alumnos/"
          listo={({ quitados }) => `Listo: se quitaron ${quitados}.`}
          onHecho={(aviso) => {
            setAbierto(null)
            cambio(aviso)
          }}
          onCancelar={() => setAbierto(null)}
        >
          Es a quien, según el padrón, ya no va a cursar ese ciclo: {r.ya_no_son_alumnos} en total.
          Se le quita esa cuota y queda anotado; lo que debía de antes lo sigue debiendo. Si ya
          avisó que la pagó, no se toca.
        </EnTodos>
      )}
      {matricula && (
        <PanelCuenta
          key={matricula}
          matricula={matricula}
          conceptos={carga ? (cobrables ?? []) : []}
          carga={carga}
          condona={perfil?.es_admin === true}
          resumen={r}
          onCambio={() => cambio()}
          onCerrar={() => void navegar('/adeudos')}
        />
      )}
    </>
  )
}

function Cifra({ numero, texto }: { numero: string | number; texto: string }) {
  return (
    <div className="cifra">
      <strong>{numero}</strong>
      <span>{texto}</span>
    </div>
  )
}

interface CobroProps {
  conceptos: Concepto[]
  resumen: ResumenAdeudos
  concepto: string
  semestre: string
  errores: ErroresDeFormulario
  onCambio: (cambio: { concepto?: string; semestre?: string }) => void
}

/** Qué se cobra y de qué ciclo. */
function CamposDeCobro({ conceptos, resumen, concepto, semestre, errores, onCambio }: CobroProps) {
  return (
    <>
      <Campo etiqueta="Qué se cobra" error={errores.campos.concepto}>
        <select value={concepto} onChange={(e) => onCambio({ concepto: e.target.value })} required>
          <option value="">Selecciona…</option>
          {conceptos.map((c) => (
            <option key={c.id} value={c.id}>
              {c.nombre}, {pesos(c.precio)}
            </option>
          ))}
        </select>
      </Campo>
      <Campo etiqueta="De qué ciclo" error={errores.campos.semestre}>
        <select value={semestre} onChange={(e) => onCambio({ semestre: e.target.value })}>
          {resumen.semestres.map((s) => (
            <option key={s.clave} value={s.clave}>
              {s.texto}
            </option>
          ))}
        </select>
      </Campo>
    </>
  )
}

interface EnVarios {
  onHecho: (aviso: string) => void
  onCancelar: () => void
}

interface VistaPrevia {
  alumnos: { matricula: string; nombre: string }[]
  ya_estaban: number
}

/** A todos los activos o a los de una lista; antes de cargarlo dice a quién y cuánto suma. */
function CobrarAVarios({
  propuesta,
  conceptos,
  resumen,
  onHecho,
  onCancelar,
}: EnVarios &
  Pick<CobroProps, 'conceptos' | 'resumen'> & {
    propuesta: { concepto: string; matriculas: string }
  }) {
  const [cobro, setCobro] = useState({
    concepto: propuesta.concepto,
    semestre: resumen.por_cargar,
  })
  const [quienes, setQuienes] = useState<'todos' | 'lista' | null>(null)
  const [lista, setLista] = useState({ detalle: '', matriculas: propuesta.matriculas })
  const [vista, setVista] = useState<VistaPrevia | null>(null)
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)
  const elegido = conceptos.find((c) => String(c.id) === cobro.concepto)
  // La cuota es de todos; un examen, de los que lo llevaron.
  const deLista = elegido && (quienes ?? (elegido.cada_ciclo ? 'todos' : 'lista')) === 'lista'
  const faltan = useDatos<{ nombre: string; nuevos: number }>(
    elegido && !deLista ? `/pagos/adeudos/a-todos/?${new URLSearchParams(cobro)}` : null,
    'No se pudo ver a cuántos les falta.',
  )
  const n = deLista ? vista?.alumnos.length : faltan.datos?.nuevos

  /** Si algo cambia, hay que volver a ver a quién se le carga. */
  function cambiar(accion: () => void) {
    accion()
    setVista(null)
    setErrores(SIN_ERRORES)
  }

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    const ruta = `/pagos/adeudos/a-${deLista ? 'varios' : 'todos'}/`
    const datos = deLista ? { ...cobro, ...lista } : cobro
    try {
      if (deLista && !vista) {
        setVista(await api.post<VistaPrevia>(`${ruta}vista-previa/`, datos))
      } else {
        const r = await api.post<{ nombre: string; nuevos: number }>(ruta, datos)
        return onHecho(`${r.nombre}: se cargó a ${enAlumnos(r.nuevos)}.`)
      }
    } catch (e) {
      setErrores(erroresDeFormulario(e))
    }
    setGuardando(false)
  }

  return (
    <MarcoDeFormulario
      titulo="Cobrar a varios alumnos"
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      boton={deLista && !vista ? 'Ver a quiénes' : n ? `Cargar a ${enAlumnos(n)}` : 'Guardar'}
      deshabilitado={n === 0}
      general={errores.general || faltan.error}
    >
      <CamposDeCobro
        conceptos={conceptos}
        resumen={resumen}
        {...cobro}
        errores={errores}
        onCambio={(c) => cambiar(() => setCobro({ ...cobro, ...c }))}
      />
      {elegido && (
        <Campo etiqueta="A quién">
          <select
            value={deLista ? 'lista' : 'todos'}
            onChange={(e) => cambiar(() => setQuienes(e.target.value as 'todos' | 'lista'))}
          >
            <option value="lista">A los de una lista</option>
            <option value="todos">A todos los alumnos activos</option>
          </select>
        </Campo>
      )}
      {deLista && (
        <>
          <Campo
            etiqueta="Detalle (opcional)"
            ayuda="Por ejemplo, la materia del examen."
            error={errores.campos.detalle}
          >
            <input
              value={lista.detalle}
              maxLength={100}
              onChange={(e) => cambiar(() => setLista({ ...lista, detalle: e.target.value }))}
            />
          </Campo>
          <Campo
            etiqueta="Matrículas"
            ayuda="Escríbelas o pega la columna de tu lista. Si trae los nombres, no estorban."
            error={errores.campos.matriculas}
          >
            <textarea
              rows={6}
              value={lista.matriculas}
              onChange={(e) => cambiar(() => setLista({ ...lista, matriculas: e.target.value }))}
              required
            />
          </Campo>
        </>
      )}
      {elegido && n === 0 && (
        <p className="aviso" role="status">
          Ya se les había cargado, quitado o condonado a todos.
        </p>
      )}
      {elegido && !!n && (
        <div className="aviso" role="status">
          {deLista
            ? `Se carga a ${enAlumnos(n)}: ${pesos(n * Number(elegido.precio))} en total.`
            : `Se carga a ${n} ${n === 1 ? 'alumno activo' : 'alumnos activos'}, también a quien repite: ${pesos(n * Number(elegido.precio))} en total. A quien ya la tiene, se le quitó o se le condonó, no.`}
          {deLista && vista && (
            <>
              {vista.ya_estaban > 0 &&
                ` A ${enAlumnos(vista.ya_estaban)} no: ya se había cargado, quitado o condonado.`}
              <ul className="renglones">
                {vista.alumnos.map((a) => (
                  <li key={a.matricula}>
                    {a.nombre}, {a.matricula}
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}
    </MarcoDeFormulario>
  )
}

const enAlumnos = (n: number) => (n === 1 ? '1 alumno' : `${n} alumnos`)
const enDias = (n: number) => (n === 1 ? '1 día' : `${n} días`)

interface CarreraConFichas extends DeCarrera {
  /** De los que no han pagado, los que ya tienen su ficha. */
  con_ficha: number
}

/** La ficha de la cuota de todos los de una carrera, para repartirlas. */
function FichasPorCarrera({ cuota, onCerrar }: { cuota: string; onCerrar: () => void }) {
  const [todas, setTodas] = useState(false)
  const cuantos = (c: CarreraConFichas) => c.faltan - (todas ? 0 : c.con_ficha)
  return (
    <HojasPorCarrera<CarreraConFichas>
      titulo="Fichas de una carrera"
      ruta="/pagos/adeudos/fichas/"
      boton="Hacer las fichas"
      opcion={(c) =>
        `${c.carrera}: ${c.faltan - c.con_ficha} sin ficha, ${c.con_ficha} ya la tienen`
      }
      cuantos={cuantos}
      cuerpo={{ todas }}
      sobre={(c) => (
        <>
          {c.con_ficha > 0 && (
            <Casilla
              etiqueta="Imprimir también las de quien ya la tiene: sale la misma"
              marcada={todas}
              onCambio={setTodas}
            />
          )}
          <p className="aviso" role="status">
            {cuantos(c) > 0
              ? `Van a salir ${cuantos(c) === 1 ? '1 ficha' : `${cuantos(c)} fichas`}, ocho por hoja.`
              : 'Todos los que faltan de pagar ya tienen su ficha.'}
          </p>
        </>
      )}
      nadie="Nadie tiene la cuota por pagar dentro de su plazo. Si ya se acabó, dales más días."
      onCerrar={onCerrar}
    >
      <p>
        Una por alumno para pagar «{cuota}», con la cuenta, su último día y cómo avisar que ya pagó.
        Salen por semestre, para recortarlas y repartirlas.
      </p>
    </HojasPorCarrera>
  )
}

function PonerPlazo({ dias, onHecho, onCancelar }: EnVarios & { dias: number | null }) {
  const [valor, setValor] = useState(String(dias ?? ''))
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    try {
      await api.post('/pagos/adeudos/plazo/', { dias: valor })
      onHecho(`Listo: tienen ${enDias(Number(valor))} para pagar la cuota.`)
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo="Plazo para pagar la cuota"
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general}
    >
      <Campo
        etiqueta="Días para pagarla"
        ayuda="Se cuentan desde que se le carga a cada quien, con sábados y domingos. Vale también para la que ya se les cargó: si los subes, les das más tiempo y las fichas que ya tienen siguen sirviendo. Lo que deben de ciclos pasados no tiene plazo."
        error={errores.campos.dias}
      >
        <input
          type="number"
          min="0"
          max="180"
          value={valor}
          onChange={(e) => setValor(e.target.value)}
          required
          autoFocus
        />
      </Campo>
    </MarcoDeFormulario>
  )
}

interface EnTodosProps<T> extends EnVarios {
  titulo: string
  ruta: string
  cuerpo?: object
  boton?: string
  listo: (respuesta: T) => string
  children: ReactNode
}

/** Algo que se hace a muchos de una vez: dice qué va a pasar y espera el sí. */
function EnTodos<T>({
  titulo,
  ruta,
  cuerpo = {},
  boton,
  listo,
  children,
  onHecho,
  onCancelar,
}: EnTodosProps<T>) {
  const [error, setError] = useState('')
  const [guardando, setGuardando] = useState(false)

  async function guardar() {
    setGuardando(true)
    try {
      onHecho(listo(await api.post<T>(ruta, cuerpo)))
    } catch (e) {
      setError(primerMensaje(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={titulo}
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      boton={boton}
      general={error}
    >
      <p>{children}</p>
    </MarcoDeFormulario>
  )
}

interface CuentaProps {
  matricula: string
  conceptos: Concepto[]
  carga: boolean
  /** Perdonar lo que sí se debe es solo del administrador. */
  condona: boolean
  resumen: ResumenAdeudos | null
  onCambio: () => void
  onCerrar: () => void
}

/** La cuenta de un alumno: qué debe, cobrárselo, y cargarle o cancelarle algo. */
function PanelCuenta({
  matricula,
  conceptos,
  carga,
  condona,
  resumen,
  onCambio,
  onCerrar,
}: CuentaProps) {
  const navegar = useNavigate()
  const ruta = `/pagos/cuentas/${encodeURIComponent(matricula)}/`
  const { datos: c, error, recargar } = useDatos<CuentaDetalle>(ruta, 'No se encontró al alumno.')
  const [aviso, setAviso] = useState('')
  const porCobrar = c?.adeudos.filter((a) => a.situacion === 'por_cobrar') ?? []

  async function hacer(accion: () => Promise<unknown>) {
    setAviso('')
    try {
      await accion()
      recargar()
      onCambio()
    } catch (e) {
      setAviso(primerMensaje(e))
    }
  }

  async function hacerFicha(elegidos: object) {
    setAviso('')
    try {
      const f = await api.post<{ id: number }>(`${ruta}ficha/`, elegidos)
      void navegar(`/pagos/${f.id}`)
    } catch (e) {
      setAviso(primerMensaje(e))
    }
  }

  return (
    <Panel titulo={c?.nombre ?? 'Cuenta del alumno'} onCerrar={onCerrar}>
      {error && <p className="error">{error}</p>}
      {c && (
        <>
          <p>
            <Estado de={c} />
          </p>
          <p>
            {[`Matrícula ${c.matricula}`, c.carrera, c.semestre && `${c.semestre}.º semestre`]
              .filter(Boolean)
              .join('. ')}
          </p>
          <p>
            <Link to={`/expediente/${encodeURIComponent(c.matricula)}`}>
              Ver expediente completo
            </Link>
          </p>
          {porCobrar.length > 0 && (
            <fieldset className="campo">
              <legend>Qué va a pagar</legend>
              <QueSePaga
                debe={porCobrar.map((a) => ({ ...a, nombre: nombreDe(a) }))}
                boton="Hacer su ficha"
                onHacer={(elegidos) => void hacerFicha(elegidos)}
              />
            </fieldset>
          )}
          {aviso && (
            <p className="error" role="alert">
              {aviso}
            </p>
          )}
          {carga && conceptos.length > 0 && resumen && (
            <CargarAUno
              matricula={c.matricula}
              conceptos={conceptos}
              resumen={resumen}
              onCargado={() => {
                recargar()
                onCambio()
              }}
            />
          )}
          <h4>Su cuenta</h4>
          <p>
            <button
              className="btn secundario"
              onClick={() =>
                void abrirArchivo(`${ruta}pdf/`).catch((e) => setAviso(mensajeDePdf(e)))
              }
            >
              Abrir su estado de cuenta
            </button>
          </p>
          {c.adeudos.length === 0 ? (
            <p className="vacio">No tiene nada cargado.</p>
          ) : (
            <ul className="renglones">
              {c.adeudos.map((a) => (
                <RenglonDeCuenta
                  key={a.id}
                  de={a}
                  puede={
                    !sinPagar(a)
                      ? []
                      : condona
                        ? ['condonar', 'cancelar']
                        : carga
                          ? ['cancelar']
                          : []
                  }
                  onHacer={(que, motivo) =>
                    hacer(() => api.post(`/pagos/adeudos/${a.id}/${que}/`, { motivo }))
                  }
                />
              ))}
            </ul>
          )}
          <p>
            <Link to={`/pagos/alumno/${encodeURIComponent(c.matricula)}`}>
              Ver todo lo que ha pagado
            </Link>
          </p>
          {c.revisada ? (
            <p className="ayuda">
              {c.revisada.por} revisó lo que debía de antes el {soloDia(c.revisada.fecha)}.{' '}
              {carga && (
                <button
                  className="como-enlace"
                  onClick={() => void hacer(() => api.delete(`${ruta}revisado/`))}
                >
                  Falta revisarlo
                </button>
              )}
            </p>
          ) : (
            <p>
              Falta revisar si debía de ciclos anteriores.{' '}
              {carga && (
                <button
                  className="btn secundario"
                  onClick={() => void hacer(() => api.post(`${ruta}revisado/`, {}))}
                >
                  {c.debe ? 'Ya está cargado todo' : 'No debe nada de antes'}
                </button>
              )}
            </p>
          )}
        </>
      )}
    </Panel>
  )
}

const sinPagar = (a: Adeudo) => a.situacion === 'por_cobrar' || a.situacion === 'en_ficha'
const nombreDe = (a: Adeudo) => [a.concepto, a.semestre, a.detalle].filter(Boolean).join(', ')

const SITUACION: Record<Adeudo['situacion'], string> = {
  por_cobrar: 'Lo debe',
  en_ficha: 'Lo debe, ya tiene su ficha',
  pagado: 'Pagado',
  cancelado: 'Se le quitó',
  condonado: 'Condonado',
}

type Accion = 'cancelar' | 'condonar'
const ACCION: Record<Accion, string> = { cancelar: 'Quitar', condonar: 'Condonar' }
const MOTIVOS_PARA_QUITAR = ['Ya no es alumno', 'Pidió su baja', 'Se cargó por error']

interface RenglonProps {
  de: Adeudo
  puede: Accion[]
  onHacer: (que: Accion, motivo: string) => Promise<void>
}

function RenglonDeCuenta({ de: a, puede, onHacer }: RenglonProps) {
  const [haciendo, setHaciendo] = useState<Accion | null>(null)
  const [motivo, setMotivo] = useState('')
  return (
    <li>
      {nombreDe(a)}: {pesos(a.monto)}
      <span className="sub">
        {a.ficha ? (
          <Link to={`/pagos/${a.ficha}`}>{SITUACION[a.situacion]}</Link>
        ) : (
          SITUACION[a.situacion]
        )}
        {a.pagado && ` el ${soloDia(a.pagado)}`}
        {sinPagar(a) && a.abonos.length > 0 && `, le faltan ${pesos(a.saldo)}`}
        {sinPagar(a) && a.limite && `, con plazo hasta el ${soloDia(a.limite)}`}
        {a.cancelado
          ? `: ${a.motivo}. Lo hizo ${a.cancelado_por ?? 'el alumno'}, ${soloDia(a.cancelado)}`
          : `. Lo cargó ${a.cargado_por ?? 'el sistema'}, ${soloDia(a.cargado)}`}
        {!haciendo &&
          puede.map((que) => (
            <Fragment key={que}>
              {'. '}
              <button
                className="como-enlace"
                aria-label={`${ACCION[que]} ${nombreDe(a)}`}
                onClick={() => {
                  setMotivo('')
                  setHaciendo(que)
                }}
              >
                {ACCION[que]}
              </button>
            </Fragment>
          ))}
      </span>
      {Number(a.abonos[0]?.monto ?? a.monto) < Number(a.monto) && (
        <span className="sub">
          Ya pagó:{' '}
          {a.abonos.map((p, i) => (
            <Fragment key={p.ficha}>
              {i > 0 && ', '}
              <Link to={`/pagos/${p.ficha}`}>
                {pesos(p.monto)} el {soloDia(p.fecha)}
              </Link>
            </Fragment>
          ))}
          .
        </span>
      )}
      {haciendo && puede.includes(haciendo) && (
        <form
          className="edicion"
          aria-label={`${ACCION[haciendo]} ${nombreDe(a)}`}
          onSubmit={(e) => {
            e.preventDefault()
            void onHacer(haciendo, motivo)
          }}
        >
          {haciendo === 'condonar' ? (
            <Campo etiqueta="Por qué se le condona" ayuda="Queda anotado en su cuenta.">
              <input
                value={motivo}
                maxLength={300}
                onChange={(e) => setMotivo(e.target.value)}
                required
                autoFocus
              />
            </Campo>
          ) : (
            <Campo
              etiqueta="Por qué se le quita"
              ayuda="Si sí lo debe pero se le perdona, eso lo hace la dirección."
            >
              <select value={motivo} onChange={(e) => setMotivo(e.target.value)} required autoFocus>
                <option value="">Selecciona…</option>
                {MOTIVOS_PARA_QUITAR.map((m) => (
                  <option key={m}>{m}</option>
                ))}
              </select>
            </Campo>
          )}
          <div className="acciones">
            <button className="btn">{ACCION[haciendo]}</button>
            <button className="btn secundario" type="button" onClick={() => setHaciendo(null)}>
              Dejarlo como está
            </button>
          </div>
        </form>
      )}
    </li>
  )
}

interface CargarAUnoProps extends Pick<CobroProps, 'conceptos' | 'resumen'> {
  matricula: string
  onCargado: () => void
}

function CargarAUno({ matricula, conceptos, resumen, onCargado }: CargarAUnoProps) {
  const vacio = { concepto: '', semestre: resumen.por_cargar, detalle: '', monto: '' }
  const [datos, setDatos] = useState(vacio)
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)
  const elegido = conceptos.find((c) => String(c.id) === datos.concepto)

  async function cargar(e: FormEvent) {
    e.preventDefault()
    setGuardando(true)
    setErrores(SIN_ERRORES)
    const { monto, ...lo } = datos
    try {
      await api.post('/pagos/adeudos/', { matricula, ...lo, ...(monto && { monto }) })
      setDatos({ ...vacio, semestre: datos.semestre })
      onCargado()
    } catch (err) {
      setErrores(erroresDeFormulario(err))
    }
    setGuardando(false)
  }

  return (
    <details>
      <summary>Cargarle algo</summary>
      <form className="edicion" aria-label="Cargarle algo" onSubmit={(e) => void cargar(e)}>
        <CamposDeCobro
          conceptos={conceptos}
          resumen={resumen}
          concepto={datos.concepto}
          semestre={datos.semestre}
          errores={errores}
          onCambio={(c) => setDatos({ ...datos, ...c })}
        />
        <Campo
          etiqueta="Detalle (opcional)"
          ayuda="Por ejemplo, la materia del examen."
          error={errores.campos.detalle}
        >
          <input
            value={datos.detalle}
            maxLength={100}
            onChange={(e) => setDatos({ ...datos, detalle: e.target.value })}
          />
        </Campo>
        <Campo
          etiqueta="Monto (opcional)"
          ayuda="Solo si debe algo distinto al precio de hoy."
          error={errores.campos.monto}
        >
          <input
            type="number"
            min="1"
            max="999999.99"
            step="0.01"
            placeholder={elegido?.precio}
            value={datos.monto}
            onChange={(e) => setDatos({ ...datos, monto: e.target.value })}
          />
        </Campo>
        {errores.general && (
          <p className="error" role="alert">
            {errores.general}
          </p>
        )}
        <div className="acciones">
          <button className="btn" disabled={guardando}>
            {guardando ? 'Cargando…' : 'Cargárselo'}
          </button>
        </div>
      </form>
    </details>
  )
}

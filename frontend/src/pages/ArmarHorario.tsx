import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import type { Armado, GrupoEscolar, ResultadoArmado, Turno } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useSemestre } from '../api/useSemestre'
import { useAuth } from '../auth/AuthContext'
import { GruposPorArmar, Turnos } from '../components/AntesDeArmar'
import EnlaceSiEntra from '../components/EnlaceSiEntra'
import ElegirSemestre from '../components/ElegirSemestre'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { Casilla } from '../components/administracion/Formulario'
import { conHora } from '../utils/fecha'

/** Dónde se corrige cada cosa que conviene revisar. */
const DONDE: Partial<Record<string, { a: string; texto: string }>> = {
  materias: { a: '/grupos', texto: 'Ir a Grupos' },
  varios: { a: '/grupos', texto: 'Ir a Grupos' },
  maximas: { a: '/docentes', texto: 'Ir a Docentes' },
  horas: { a: '/docentes', texto: 'Ir a Docentes' },
  laboratorios: { a: '/materias', texto: 'Ir a Materias' },
  deshoras: { a: '/horario', texto: 'Ir a Horario' },
  salones: { a: '/salones', texto: 'Ir a Salones' },
  lugares: { a: '/salones', texto: 'Ir a Salones' },
}
const HOJAS = { docente: 'de los docentes', grupo: 'de los grupos', salon: 'de los salones' }
const contar = (n: number, uno: string, varios: string) => `${n} ${n === 1 ? uno : varios}`

/** El sistema arma el horario del semestre, y cuando queda se publica a los docentes. */
export default function ArmarHorario() {
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const arma = perfil?.es_admin || perfil?.permisos?.arma_horarios === true
  const semestre = useSemestre()
  const { periodo } = semestre
  const [enviando, setEnviando] = useState(false)
  const [sabado, setSabado] = useState<boolean | null>(null)
  const armado = useDatos<Armado>(
    periodo && `/horarios/armado/?periodo=${periodo}`,
    'No se pudo ver cómo va el horario.',
  )
  const grupos = useDatos<GrupoEscolar[]>(
    periodo && `/horarios/grupos/?periodo=${periodo}`,
    'No se pudieron cargar los grupos.',
  )
  const turnos = useDatos<Turno[]>('/horarios/turnos/', 'No se pudieron cargar los turnos.')
  const a = armado.enCurso ? null : armado.datos
  const armandose = a?.armandose ?? false
  const recargar = armado.recargar
  useEffect(() => {
    if (!armandose) return
    const reloj = setInterval(recargar, 4000)
    return () => clearInterval(reloj)
  }, [armandose, recargar])

  async function hacer(ruta: string, cuerpo: object) {
    setEnviando(true)
    try {
      const nuevo = await api.post<Armado>(`/horarios/armado/${ruta}`, { periodo, ...cuerpo })
      armado.modificar(() => nuevo)
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    } finally {
      setEnviando(false)
    }
  }

  const error = semestre.error || armado.error || grupos.error || turnos.error
  const hayGrupos = (grupos.datos?.length ?? 0) > 0
  const conSabado = sabado ?? a?.sabado ?? false
  return (
    <>
      <h1>Armar el horario</h1>
      <p className="ayuda">
        El sistema pone día, hora y salón a las materias de todos los grupos, sin que nada choque.
        No cambia a los docentes que ya asignaste ni lo que pusiste a mano. Los grupos cambian de
        salón para aprovechar mejor las aulas.
      </p>
      <div className="herramientas">
        <ElegirSemestre
          de={{
            ...semestre,
            setElegido: (p) => {
              setSabado(null)
              semestre.setElegido(p)
            },
          }}
        />
      </div>
      {error && <p className="error">{error}</p>}
      {grupos.datos && !hayGrupos && (
        <p className="vacio">
          Todavía no hay grupos en este semestre: <Link to="/grupos/nuevo">ábrelos primero</Link>.
        </p>
      )}
      {a && hayGrupos && (
        <>
          {arma && (
            <>
              <Turnos
                turnos={turnos.datos ?? []}
                tramos={a.tramos}
                onCambio={() => {
                  turnos.recargar()
                  armado.recargar()
                }}
              />
              <GruposPorArmar
                key={periodo}
                grupos={grupos.datos ?? []}
                turnos={turnos.datos ?? []}
                onCambio={() => {
                  grupos.recargar()
                  armado.recargar()
                }}
              />
            </>
          )}
          {!a.publicado && a.por_revisar.length > 0 && (
            <section aria-label="Antes de armarlo">
              <h2>Antes de armarlo</h2>
              <p className="ayuda">
                Nada de esto lo impide, pero el horario queda mejor si lo revisas.
              </p>
              <ul className="derivaciones">
                {a.por_revisar.map((r) => {
                  const donde = DONDE[r.que]
                  return (
                    <li key={r.que}>
                      <strong>{r.texto}</strong>
                      <span>
                        {donde ? (
                          <EnlaceSiEntra
                            modulo={donde.a === '/docentes' ? 'docentes' : 'horarios'}
                            to={donde.a}
                          >
                            {donde.texto}
                          </EnlaceSiEntra>
                        ) : (
                          'Arriba, en «Grupos»'
                        )}
                      </span>
                      <span className="entero">{r.quienes.join(', ')}</span>
                    </li>
                  )
                })}
              </ul>
            </section>
          )}
          {arma && !a.publicado && !armandose && (
            <section aria-label="Armarlo">
              <Casilla
                etiqueta="También hay clases en sábado"
                ayuda="Se usa solo si hace falta."
                marcada={conSabado}
                onCambio={setSabado}
              />
              <div className="acciones">
                <button
                  className="btn"
                  disabled={enviando}
                  onClick={() => void hacer('', { sabado: conSabado })}
                >
                  {a.resultado ? 'Volver a armarlo' : 'Armar el horario'}
                </button>
                {a.resultado && (
                  <button
                    className="btn secundario"
                    disabled={enviando}
                    onClick={() => void hacer('quitar/', {})}
                  >
                    Quitar lo que puso el sistema
                  </button>
                )}
              </div>
            </section>
          )}
          {armandose && (
            <p className="aviso" role="status">
              Se está armando: tarda unos dos minutos. Puedes seguir en otra pantalla y volver.
            </p>
          )}
          {a.resultado && <Resultado r={a.resultado} termino={a.termino} periodo={periodo ?? ''} />}
          {!armandose && (a.publicado !== null || (a.resultado && !a.resultado.error)) && (
            <section aria-label="Entregarlo">
              <h2>Entregarlo</h2>
              <p className="ayuda">
                {a.publicado
                  ? `Publicado el ${conHora(a.publicado)}: cada docente ve el suyo en «Mi horario». Para volver a armarlo, deja de publicarlo.`
                  : 'Revísalo en Horario y corrige ahí lo que quieras. Al publicarlo, cada docente ve el suyo con su cuenta. Antes de publicarlo, las hojas dicen «borrador».'}
              </p>
              {a.sin_completar.length > 0 && (
                <p className="aviso">
                  Todavía les falta docente u horas a: {a.sin_completar.join(', ')}.
                </p>
              )}
              <div className="acciones">
                {arma && (
                  <button
                    className={a.publicado ? 'btn secundario' : 'btn'}
                    disabled={enviando}
                    onClick={() => void hacer('publicar/', { publicado: !a.publicado })}
                  >
                    {a.publicado ? 'Dejar de publicarlo' : 'Publicarlo a los docentes'}
                  </button>
                )}
                {Object.entries(HOJAS).map(([de, texto]) => (
                  <button
                    key={de}
                    className="btn secundario"
                    onClick={() =>
                      void abrirArchivo(`/horarios/hojas/?periodo=${periodo}&de=${de}`).catch(
                        (e: unknown) => avisar(mensajeDePdf(e), 'error'),
                      )
                    }
                  >
                    Hojas {texto}
                  </button>
                ))}
              </div>
            </section>
          )}
        </>
      )}
    </>
  )
}

interface ResultadoProps {
  r: ResultadoArmado
  termino: string | null
  periodo: string
}

/** Cómo quedó: qué falta y por qué, qué no se pudo cumplir y cuánto se usan las aulas. */
function Resultado({ r, termino, periodo }: ResultadoProps) {
  if (r.error)
    return (
      <p className="error" role="alert">
        {r.error}
      </p>
    )
  const horario = (grupo: number, texto: string) => (
    <Link to={`/horario?periodo=${periodo}&grupo=${grupo}`}>{texto}</Link>
  )
  return (
    <section aria-label="Cómo quedó">
      <h2>Cómo quedó</h2>
      <p role="status">
        <strong>
          {r.puestas === r.horas
            ? `Están puestas las ${r.horas} horas.`
            : `Están puestas ${r.puestas} de ${r.horas} horas.`}
        </strong>{' '}
        {termino && `Se armó el ${conHora(termino)} `}
        {r.preferidas > 0 &&
          `${contar(r.preferidas, 'hora quedó', 'horas quedaron')} donde las prefiere el docente. `}
        {r.opciones.de > 0 &&
          `${r.opciones.con} de ${r.opciones.de} materias que se dan en varios grupos se pueden llevar con otro docente sin que se empalmen.`}
      </p>
      <h3>Cuánto se usan las aulas</h3>
      <ul className="derivaciones">
        {r.uso.map((u) => (
          <li key={u.turno}>
            <strong>{u.turno}</strong>
            <span>{u.aulas} %</span>
            <span className="entero">{contar(u.grupos, 'grupo', 'grupos')}</span>
          </li>
        ))}
      </ul>
      <Lista titulo="Horas que faltan por poner" cuantos={r.faltan.length} abierta>
        {r.faltan.map((f) => (
          <li key={`${f.grupo} ${f.materia}`}>
            {horario(f.grupo, f.grupo_texto)}
            <span>{f.horas} h</span>
            <span className="entero">
              {f.materia}. {f.por}
            </span>
          </li>
        ))}
      </Lista>
      <Lista titulo="Materias sin docente" cuantos={r.sin_docente.length} abierta>
        {r.sin_docente.map((f) => (
          <li key={`${f.grupo} ${f.materia}`}>
            <Link to={`/grupos/${f.grupo}`}>{f.grupo_texto}</Link>
            <span>{f.materia}</span>
            <span className="entero">{f.por}</span>
          </li>
        ))}
      </Lista>
      <Lista titulo="Materias que toman juntos varios grupos" cuantos={r.juntas.length}>
        {r.juntas.map((j) => (
          <li key={`${j.materia} ${j.grupos.join()}`}>
            <strong>{j.materia}</strong>
            <span>{j.practica_aparte && 'La práctica, aparte'}</span>
            <span className="entero">{j.grupos.join(', ')}</span>
          </li>
        ))}
      </Lista>
      <Lista
        titulo="Grupos que entran antes o salen después de su turno"
        cuantos={r.fuera_de_turno.length}
      >
        {r.fuera_de_turno.map((f) => (
          <li key={f.grupo}>
            {horario(f.grupo, f.grupo_texto)}
            <span>{f.turno}</span>
            <span className="entero">{f.horas}</span>
          </li>
        ))}
      </Lista>
      <Lista titulo="Grupos que no caben en su salón" cuantos={r.no_caben.length}>
        {r.no_caben.map((f) => (
          <li key={`${f.grupo} ${f.salon}`}>
            {horario(f.grupo, f.grupo_texto)}
            <span>{f.salon}</span>
            <span className="entero">
              {f.lugares} lugares para {f.alumnos} alumnos
            </span>
          </li>
        ))}
      </Lista>
      <Lista titulo="Docentes con horas que no prefieren" cuantos={r.no_preferidas.length}>
        {r.no_preferidas.map((f) => (
          <li key={f.docente}>
            <strong>{f.docente}</strong>
            <span>{f.horas} h</span>
          </li>
        ))}
      </Lista>
    </section>
  )
}

interface ListaProps {
  titulo: string
  cuantos: number
  abierta?: boolean
  children: ReactNode
}

function Lista({ titulo, cuantos, abierta, children }: ListaProps) {
  if (cuantos === 0) return null
  return (
    <details open={abierta}>
      <summary>
        {titulo}: {cuantos}
      </summary>
      <ul className="derivaciones">{children}</ul>
    </details>
  )
}

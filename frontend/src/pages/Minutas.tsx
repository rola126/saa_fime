import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import type { JuntaPorVenir, Minuta, MinutaDetalle, OpcionesOficios, Pagina } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useEspera } from '../api/useEspera'
import { useAuth } from '../auth/AuthContext'
import MisReuniones from '../components/MisReuniones'
import Paginacion from '../components/Paginacion'
import { useAvisar } from '../components/administracion/contextoAvisos'
import EditorMinuta from '../components/oficios/EditorMinuta'
import VerMinuta from '../components/oficios/VerMinuta'
import { CLASE_ESTADO, ETIQUETA_ESTADO, ETIQUETA_TIPO } from '../components/oficios/minutas'
import { manejaOficios } from '../modulos'
import { soloDia } from '../utils/fecha'

/** Las juntas: se convocan, se escribe qué se dijo y qué se acordó, y se aprueban. */
export default function Minutas() {
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const gestiona = Boolean(perfil && manejaOficios(perfil))
  const [params, setParams] = useSearchParams()
  const [pagina, setPagina] = useState(1)
  const [busqueda, setBusqueda] = useState('')
  const [tipo, setTipo] = useState('')
  const [estado, setEstado] = useState('')
  const [editando, setEditando] = useState<'convocar' | 'nueva' | 'esta' | null>(null)
  const abierta = /^\d+$/.test(params.get('minuta') ?? '') ? params.get('minuta') : null

  const filtros = new URLSearchParams({
    q: useEspera(busqueda.trim()),
    tipo,
    estado,
    page: String(pagina),
  })
  const lista = useDatos<Pagina<Minuta>>(
    `/oficios/minutas/?${filtros}`,
    'No se pudieron cargar las minutas.',
  )
  const detalle = useDatos<MinutaDetalle>(
    abierta && `/oficios/minutas/${abierta}/`,
    'No se encontró esa minuta, o no es de una junta tuya.',
  )
  const juntas = useDatos<JuntaPorVenir[]>(
    '/oficios/minutas/proximas/',
    'No se pudieron cargar tus juntas.',
  )
  // Solo hacen falta para escribir.
  const opciones = useDatos<OpcionesOficios>(
    gestiona ? '/oficios/opciones/' : null,
    'No se pudo cargar la lista de personas.',
  )
  // Mientras llega otra no se enseña la anterior.
  const actual = abierta && !detalle.enCurso ? detalle.datos : null

  function abrir(id: number | null) {
    const nuevos = new URLSearchParams(params)
    if (id) nuevos.set('minuta', String(id))
    else nuevos.delete('minuta')
    setParams(nuevos, { replace: true })
  }

  function recargar() {
    lista.recargar()
    detalle.recargar()
    juntas.recargar()
    opciones.recargar()
  }

  const filtrar = (poner: (valor: string) => void) => (e: { target: { value: string } }) => {
    poner(e.target.value)
    setPagina(1)
  }
  const error =
    lista.error || juntas.error || opciones.error || (abierta && !actual ? detalle.error : '')

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Minutas de juntas</h1>
        {gestiona && (
          <div className="acciones">
            <button type="button" className="btn" onClick={() => setEditando('convocar')}>
              Convocar junta
            </button>
            <button type="button" className="btn secundario" onClick={() => setEditando('nueva')}>
              Nueva minuta
            </button>
          </div>
        )}
      </div>
      <p className="ayuda">
        {gestiona
          ? 'Convoca antes de la junta, o haz la minuta de una que ya pasó. Cada quien ve solo las juntas a las que asistió o donde tiene un acuerdo.'
          : 'Aquí salen las juntas a las que estás convocado, a las que asististe y donde tienes un acuerdo.'}
      </p>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <MisReuniones
        titulo="Tus próximas juntas"
        ruta="/oficios/minutas/"
        reuniones={juntas.datos ?? []}
        onCambio={recargar}
      />

      <div className="herramientas">
        <input
          type="search"
          placeholder="Buscar por folio, título, lugar, persona o punto"
          aria-label="Buscar minutas"
          value={busqueda}
          onChange={filtrar(setBusqueda)}
        />
        <select aria-label="Filtrar por tipo" value={tipo} onChange={filtrar(setTipo)}>
          <option value="">Todos los tipos</option>
          {Object.entries(ETIQUETA_TIPO).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
        <select aria-label="Filtrar por estado" value={estado} onChange={filtrar(setEstado)}>
          <option value="">Todos los estados</option>
          {Object.entries(ETIQUETA_ESTADO).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
      </div>

      {!lista.datos ? (
        !lista.error && <p role="status">Cargando minutas…</p>
      ) : lista.datos.results.length === 0 ? (
        <p className="vacio">No hay minutas con esos filtros.</p>
      ) : (
        <>
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Folio</th>
                <th>Título</th>
                <th>Tipo</th>
                <th>Fecha</th>
                <th>Acuerdos</th>
                <th>Estado</th>
              </tr>
            </thead>
            <tbody>
              {lista.datos.results.map((m) => (
                <tr key={m.id}>
                  <td data-label="Folio">
                    <button type="button" className="como-enlace" onClick={() => abrir(m.id)}>
                      {m.folio}
                    </button>
                  </td>
                  <td data-label="Título">{m.titulo}</td>
                  <td data-label="Tipo">{ETIQUETA_TIPO[m.tipo]}</td>
                  <td data-label="Fecha">{soloDia(m.fecha)}</td>
                  <td data-label="Acuerdos">
                    {m.acuerdos_total === 0
                      ? 'Ninguno'
                      : m.acuerdos_pendientes === 0
                        ? 'Todos listos'
                        : `Faltan ${m.acuerdos_pendientes} de ${m.acuerdos_total}`}
                  </td>
                  <td data-label="Estado">
                    <span className={CLASE_ESTADO[m.estado]}>{ETIQUETA_ESTADO[m.estado]}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Paginacion pagina={pagina} total={lista.datos.count} onCambio={setPagina} />
        </>
      )}

      {editando ? (
        <EditorMinuta
          minuta={editando === 'esta' ? actual : null}
          convocar={editando === 'convocar'}
          empleados={opciones.datos?.empleados ?? []}
          juntas={opciones.datos?.juntas ?? []}
          onGuardada={(m) => {
            avisar(
              editando === 'convocar' ? `Se convocó la junta ${m.folio}.` : `Se guardó ${m.folio}.`,
            )
            setEditando(null)
            abrir(m.id)
            recargar()
          }}
          onCancelar={() => setEditando(null)}
        />
      ) : (
        actual && (
          <VerMinuta
            minuta={actual}
            gestiona={gestiona}
            personas={opciones.datos?.personas ?? []}
            onEditar={() => setEditando('esta')}
            onCambio={recargar}
            onCerrar={() => abrir(null)}
          />
        )
      )}
    </>
  )
}

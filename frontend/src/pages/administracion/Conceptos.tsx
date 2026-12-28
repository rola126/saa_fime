import { useState } from 'react'
import { api } from '../../api/client'
import { erroresDeFormulario, primerMensaje } from '../../api/errores'
import type { ErroresDeFormulario } from '../../api/errores'
import { TIPO_PERSONA } from '../../api/types'
import type { Comprado, Producto, TipoPersona } from '../../api/types'
import { useDatos } from '../../api/useDatos'
import { useAvisar } from '../../components/administracion/contextoAvisos'
import { Campo, Casilla, MarcoDeFormulario } from '../../components/administracion/Formulario'
import Interruptor from '../../components/administracion/Interruptor'
import { soloDia } from '../../utils/fecha'
import { pesos } from '../../utils/pesos'
import { contiene } from '../../utils/texto'

const FILTROS = [
  ['', 'Todo'],
  ['activo', 'Se vende'],
  ['se_compra', 'Se compra'],
] as const

/** Lo que debe un alumno: se propone hasta que tenga precio. */
const PARA_ADEUDOS = [
  { palabras: ['cuota'], nombre: 'Cuota interna', cada_ciclo: true },
  { palabras: ['extraordinario'], nombre: 'Examen extraordinario' },
  // Hay quien le dice quinta oportunidad: con cualquiera de los dos nombres, ya está.
  { palabras: ['especial', 'quinta'], nombre: 'Examen especial' },
  { palabras: ['reingreso'], nombre: 'Reingreso' },
  { palabras: ['baja'], nombre: 'Baja' },
  { palabras: ['intrasemestral'], nombre: 'Materia intrasemestral' },
  { palabras: ['intersemestral'], nombre: 'Materia intersemestral' },
]

/**
 * Lo que se cobra y cuánto cuesta. Lo que ya no se cobra se apaga, no se borra.
 * `completo` es el mismo catálogo visto desde Compras: también lo que se compra.
 */
export default function Conceptos({ completo = false }: { completo?: boolean }) {
  const avisar = useAvisar()
  const ruta = completo ? '/compras/productos/' : '/pagos/conceptos/'
  const { datos, error, recargar } = useDatos<Producto[]>(
    ruta,
    'No se pudieron cargar los conceptos.',
  )
  const [editando, setEditando] = useState<Partial<Producto> | null>(null)
  const [busqueda, setBusqueda] = useState('')
  const [filtro, setFiltro] = useState<(typeof FILTROS)[number][0]>('')
  const visibles = datos?.filter(
    (c) => (filtro === '' || c[filtro]) && contiene(`${c.nombre} ${c.numero}`, busqueda),
  )

  const faltan = completo
    ? []
    : PARA_ADEUDOS.filter(
        (p) => datos && !datos.some((c) => p.palabras.some((x) => contiene(c.nombre, x))),
      )
  const claveLibre = Array.from({ length: 99 }, (_, i) => i + 1).find(
    (n) => !datos?.some((c) => c.clave === n),
  )

  async function cambiar(c: Producto, activo: boolean) {
    try {
      await api.patch(`${ruta}${c.id}/`, { activo })
      avisar(activo ? `Ya se cobra ${c.nombre}.` : `Ya no se cobra ${c.nombre}.`)
      recargar()
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>{completo ? 'Productos y servicios' : 'Conceptos y precios'}</h1>
        <button className="btn" onClick={() => setEditando({})}>
          {completo ? 'Nuevo producto o servicio' : 'Nuevo concepto'}
        </button>
      </div>
      <p className="ayuda">
        {completo
          ? 'Todo lo que se vende y lo que se compra, en una sola lista. Lo que se vende es lo mismo que se cobra en Pagos; lo nuevo que se escribe en una orden de compra se agrega aquí solo.'
          : 'Lo que se puede cobrar con una ficha: trámites, cursos y servicios, y a quién. Un precio nuevo vale para lo que se cobre desde ahora; las fichas ya entregadas y lo que un alumno ya debía conservan el suyo.'}
      </p>
      {faltan.length > 0 && (
        <p className="aviso alerta chips">
          Para cobrar los adeudos, falta ponerle precio a:
          {faltan.map(({ nombre, cada_ciclo }) => (
            <button
              key={nombre}
              className="chip"
              onClick={() => setEditando({ nombre, cada_ciclo, en_cuenta: true })}
            >
              {nombre}
            </button>
          ))}
        </p>
      )}
      {completo && (
        <div className="herramientas">
          <input
            type="search"
            placeholder="Nombre o número de parte"
            aria-label="Buscar productos y servicios"
            value={busqueda}
            onChange={(e) => setBusqueda(e.target.value)}
          />
          <div className="chips" role="group" aria-label="Filtrar por uso">
            {FILTROS.map(([clave, texto]) => (
              <button
                key={clave}
                className={filtro === clave ? 'chip activo' : 'chip'}
                aria-pressed={filtro === clave}
                onClick={() => setFiltro(clave)}
              >
                {texto}
              </button>
            ))}
          </div>
        </div>
      )}
      {error && <p className="error">{error}</p>}
      <ul className="filas">
        {visibles?.map((c) => (
          <li
            key={c.id}
            className={c.activo || (completo && c.se_compra) ? 'fila' : 'fila apagada'}
          >
            <div className="fila-datos">
              <strong>{c.nombre}</strong>
              <div className="ayuda">
                {[
                  completo && c.numero && `N.º ${c.numero}`,
                  completo && c.se_compra && `Se compra${c.unidad && `, por ${c.unidad}`}`,
                  c.precio && `${pesos(c.precio)}. Clave ${c.clave}`,
                  c.precio && c.es_inscripcion && 'Vence a los 5 días hábiles',
                  c.precio && `Para ${c.para.map((t) => `${t}s`).join(', ')}`,
                  c.precio && c.en_linea && 'Se ve en línea',
                  c.precio &&
                    c.en_cuenta &&
                    (c.cada_ciclo
                      ? 'Se carga sola a todos cada ciclo'
                      : 'Se carga en la cuenta del alumno'),
                  c.precio && c.en_parcialidades && 'Acepta parcialidades',
                  c.precio && c.se_entrega && 'Se entrega algo al pagarlo',
                ]
                  .filter(Boolean)
                  .join('. ')}
              </div>
            </div>
            <button
              className="btn pequeno secundario"
              aria-label={`Editar ${c.nombre}`}
              onClick={() => setEditando(c)}
            >
              Editar
            </button>
            {/* Sin precio no hay qué prender: primero se edita. */}
            {c.precio && (
              <span className="fila-interruptor">
                <Interruptor
                  activo={c.activo}
                  etiqueta={`Cobrar ${c.nombre}`}
                  onCambio={(activo) => void cambiar(c, activo)}
                />
                <span className="ayuda">{`${c.activo ? 'Se' : 'No se'} ${completo ? 'vende' : 'cobra'}`}</span>
              </span>
            )}
          </li>
        ))}
      </ul>
      {visibles?.length === 0 && (
        <p className="vacio">
          {datos?.length
            ? 'Nada coincide.'
            : completo
              ? 'Todavía no hay nada. Agrega el primero, o haz una orden de compra.'
              : 'Todavía no hay conceptos. Agrega el primero para hacer fichas.'}
        </p>
      )}
      {editando && (
        <FormConcepto
          ruta={ruta}
          completo={completo}
          concepto={editando}
          claveLibre={claveLibre}
          onGuardado={(nombre) => {
            setEditando(null)
            avisar(`Se guardó «${nombre}».`)
            recargar()
          }}
          onCancelar={() => setEditando(null)}
        />
      )}
    </>
  )
}

interface FormConceptoProps {
  ruta: string
  completo: boolean
  /** Sin `id` es nuevo, con lo que ya se sepa de él. */
  concepto: Partial<Producto>
  claveLibre: number | undefined
  onGuardado: (nombre: string) => void
  onCancelar: () => void
}

function FormConcepto({
  ruta,
  completo,
  concepto,
  claveLibre,
  onGuardado,
  onCancelar,
}: FormConceptoProps) {
  const [datos, setDatos] = useState({
    numero: concepto.numero ?? '',
    unidad: concepto.unidad ?? '',
    se_compra: concepto.se_compra ?? false,
    activo: concepto.activo ?? true,
    clave: String(concepto.clave ?? claveLibre ?? ''),
    nombre: concepto.nombre ?? '',
    precio: concepto.precio ?? '',
    es_inscripcion: concepto.es_inscripcion ?? false,
    en_linea: concepto.en_linea ?? false,
    en_cuenta: concepto.en_cuenta ?? false,
    cada_ciclo: concepto.cada_ciclo ?? false,
    en_parcialidades: concepto.en_parcialidades ?? false,
    se_entrega: concepto.se_entrega,
    para: concepto.para ?? (['alumno'] as TipoPersona[]),
  })
  const [errores, setErrores] = useState<ErroresDeFormulario>({ general: '', campos: {} })
  const [guardando, setGuardando] = useState(false)
  const poner = (cambio: Partial<typeof datos>) => setDatos({ ...datos, ...cambio })
  const compras = useDatos<Comprado[]>(
    completo && concepto.id ? `${ruta}${concepto.id}/proveedores/` : null,
    'No se pudo ver a quién se le ha comprado.',
  )

  // Lo que no se cobra no lleva precio ni clave; si ya los tenía, los conserva.
  const seCobra = !completo || datos.activo
  const { nombre, numero, unidad, se_compra, activo, ...cobro } = datos
  // Una constancia siempre se entrega: ya sale marcada, y se puede quitar.
  const se_entrega = datos.se_entrega ?? contiene(nombre, 'constancia')
  const cuerpo = {
    nombre,
    ...(completo && { numero, unidad, se_compra, activo }),
    ...(seCobra && { ...cobro, se_entrega }),
  }

  async function guardar() {
    setGuardando(true)
    try {
      if (concepto.id) await api.patch(`${ruta}${concepto.id}/`, cuerpo)
      else await api.post(ruta, cuerpo)
      onGuardado(datos.nombre.trim())
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo={
        concepto.id
          ? `Editar ${concepto.nombre}`
          : completo
            ? 'Nuevo producto o servicio'
            : 'Nuevo concepto'
      }
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general}
    >
      <Campo etiqueta="Nombre" error={errores.campos.nombre}>
        <input
          value={datos.nombre}
          maxLength={120}
          placeholder="Ej. Constancia de estudios"
          onChange={(e) => poner({ nombre: e.target.value })}
          required
        />
      </Campo>
      {completo && (
        <>
          <Campo
            etiqueta="Número de parte nuestro (opcional)"
            ayuda="El de cada proveedor se escribe en su orden de compra."
            error={errores.campos.numero}
          >
            <input
              value={datos.numero}
              maxLength={40}
              autoComplete="off"
              onChange={(e) => poner({ numero: e.target.value })}
            />
          </Campo>
          <Campo etiqueta="Unidad (opcional)" error={errores.campos.unidad}>
            <input
              value={datos.unidad}
              maxLength={20}
              placeholder="Ej. pieza, caja, hora"
              onChange={(e) => poner({ unidad: e.target.value })}
            />
          </Campo>
          <Casilla
            etiqueta="Se compra"
            ayuda="Se puede pedir en una orden de compra."
            marcada={datos.se_compra}
            onCambio={(se_compra) => poner({ se_compra })}
          />
          {compras.error && <p className="error">{compras.error}</p>}
          {compras.datos && compras.datos.length > 0 && (
            <div className="campo">
              <strong>A quién se le ha comprado</strong>
              <ul className="renglones">
                {compras.datos.map((c) => (
                  <li key={c.proveedor}>
                    {c.proveedor}
                    <span className="sub">
                      {c.numero_proveedor && `Su n.º: ${c.numero_proveedor}. `}
                      {pesos(c.costo)} sin IVA, {soloDia(c.fecha)}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <Casilla
            etiqueta="Se vende"
            ayuda="Se cobra con una ficha de pago, con su precio."
            marcada={datos.activo}
            onCambio={(activo) => poner({ activo })}
          />
        </>
      )}
      {seCobra && (
        <>
          <Campo
            etiqueta="Precio"
            ayuda={
              datos.cada_ciclo && datos.en_cuenta
                ? 'Si va a subir, cámbialo antes de que empiece el ciclo: ese día se le carga a todos.'
                : undefined
            }
            error={errores.campos.precio}
          >
            <input
              type="number"
              min="1"
              max="999999.99"
              step="0.01"
              value={datos.precio}
              onChange={(e) => poner({ precio: e.target.value })}
              required
            />
          </Campo>
          <Campo
            etiqueta="Clave (del 1 al 99)"
            ayuda="Va dentro del número de ficha y ya no se cambia."
            error={errores.campos.clave}
          >
            <input
              type="number"
              min="1"
              max="99"
              value={datos.clave}
              disabled={Boolean(concepto.clave)}
              onChange={(e) => poner({ clave: e.target.value })}
              required
            />
          </Campo>
          <fieldset className="campo">
            <legend>A quién se le cobra</legend>
            {(Object.keys(TIPO_PERSONA) as TipoPersona[]).map((tipo) => (
              <Casilla
                key={tipo}
                etiqueta={`${TIPO_PERSONA[tipo]}s`}
                marcada={datos.para.includes(tipo)}
                onCambio={(si) =>
                  poner({ para: si ? [...datos.para, tipo] : datos.para.filter((t) => t !== tipo) })
                }
              />
            ))}
            <span className="ayuda">
              Si el precio cambia según quién paga, agrega uno para cada quien.
            </span>
            {errores.campos.para && (
              <span className="error" role="alert">
                {errores.campos.para}
              </span>
            )}
          </fieldset>
          <Casilla
            etiqueta="Se carga en la cuenta del alumno"
            ayuda="Para lo que se cobra por ciclo (cuota interna, exámenes, materias con costo, reingresos, bajas) y lo que se quiera cobrar en parcialidades. Se cobra desde Adeudos, no con una ficha suelta."
            marcada={datos.en_cuenta}
            onCambio={(en_cuenta) => poner({ en_cuenta })}
          />
          {datos.en_cuenta && (
            <Casilla
              etiqueta="Todos la pagan cada ciclo"
              ayuda="Solo para la cuota interna. Al empezar enero y agosto se le carga sola a cada alumno activo, vaya en el semestre que vaya, y si no la paga en el plazo que pone el secretario administrativo, no puede pedir otro servicio."
              marcada={datos.cada_ciclo}
              onCambio={(cada_ciclo) => poner({ cada_ciclo })}
            />
          )}
          {datos.en_cuenta && !datos.cada_ciclo && (
            <Casilla
              etiqueta="Se puede pagar en parcialidades"
              ayuda="En cada ficha se elige cuánto pagar, hasta cubrir lo que debe. La cuota interna siempre se paga completa."
              marcada={datos.en_parcialidades}
              onCambio={(en_parcialidades) => poner({ en_parcialidades })}
            />
          )}
          {!datos.en_cuenta && (
            <Casilla
              etiqueta="Se entrega algo al pagarlo"
              ayuda="Una constancia, una credencial, un diploma. Al validar el pago sale en «Por entregar» hasta que se haga o se dé."
              marcada={se_entrega}
              onCambio={(si) => poner({ se_entrega: si })}
            />
          )}
          <Casilla
            etiqueta="Se ve en la página de alumnos y externos"
            ayuda="Con su precio, y solo a quien marcaste arriba. Necesita encendido «Solicitudes en línea»."
            marcada={datos.en_linea}
            onCambio={(en_linea) => poner({ en_linea })}
          />
          <Casilla
            etiqueta="Es inscripción"
            ayuda="Su ficha vence a los 5 días hábiles. Las demás, a las 72 horas; la de la cuota interna sirve hasta que se acaba su plazo."
            marcada={datos.es_inscripcion}
            onCambio={(es_inscripcion) => poner({ es_inscripcion })}
          />
        </>
      )}
    </MarcoDeFormulario>
  )
}

import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import { alReves, consultaReporte, guardarArchivo, periodoDe } from '../api/reportes'
import type { Cobrado, EntradasYSalidas as Estado, OrdenDeCompra, Pagina } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import CamposPeriodo from '../components/administracion/CamposPeriodo'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { manejaCompras, usa } from '../modulos'
import { haceCuanto, soloDia } from '../utils/fecha'
import { pesos } from '../utils/pesos'

const CADA_MINUTO = 60_000

/** Lo que puede no cuadrar, quién lo arregla y en dónde se ve. */
const PENDIENTES: {
  clave: keyof Estado['no_cuadra']
  que: string
  quien: string
  a: string
  es: 'banco' | 'ficha' | 'compra'
}[] = [
  {
    clave: 'depositos',
    que: 'Depósitos que no se sabe de quién son',
    quien: 'Los concilia contabilidad.',
    a: '/conciliacion',
    es: 'banco',
  },
  {
    clave: 'por_devolver',
    que: 'Depósitos por devolver',
    quien: 'Contabilidad los liga con la salida del banco cuando se regresan.',
    a: '/conciliacion',
    es: 'banco',
  },
  {
    clave: 'validados',
    que: 'Pagos validados que no están en el banco',
    quien: 'Caja los validó, y los movimientos de ese día ya se subieron.',
    a: '/pagos?estado=validada',
    es: 'ficha',
  },
  {
    clave: 'sin_recibo',
    que: 'Pagos sin su recibo oficial',
    quien: 'Lo guarda caja.',
    a: '/pagos?estado=sin_recibo',
    es: 'ficha',
  },
  {
    clave: 'salidas',
    que: 'Salidas del banco sin su pago registrado',
    quien: 'Las concilia contabilidad, con la factura de su orden.',
    a: '/conciliacion',
    es: 'banco',
  },
  {
    clave: 'pagados',
    que: 'Pagos a proveedores que no han salido del banco',
    quien: 'Los movimientos de ese día ya se subieron: lo revisa contabilidad.',
    a: '/conciliacion',
    es: 'banco',
  },
  {
    clave: 'sin_factura',
    que: 'Compras recibidas o pagadas sin factura',
    quien: 'La pide y la guarda contabilidad.',
    a: '/compras?estado=sin_factura',
    es: 'compra',
  },
  {
    clave: 'sin_vigencia',
    que: 'Facturas sin su comprobante de vigencia del SAT',
    quien: 'Lo guarda contabilidad.',
    a: '/compras?estado=sin_vigencia',
    es: 'compra',
  },
  {
    clave: 'sin_complemento',
    que: 'Pagos que esperan el complemento del proveedor',
    quien: 'Lo pide contabilidad.',
    a: '/compras?estado=sin_complemento',
    es: 'compra',
  },
]

/** Para el secretario administrativo: qué falta autorizar, qué entró, qué salió y qué no cuadra. */
export default function EntradasYSalidas() {
  const { perfil } = useAuth()
  const avisar = useAvisar()
  const [periodo, setPeriodo] = useState(() => periodoDe('mes'))
  const [bajando, setBajando] = useState(false)
  const { datos, error, enCurso } = useDatos<Estado>(
    alReves(periodo)
      ? null
      : `/pagos/entradas-y-salidas/${consultaReporte(periodo.desde, periodo.hasta, '')}`,
    'No se pudo cargar lo que entró y salió.',
    CADA_MINUTO,
  )

  async function descargarAuditoria() {
    setBajando(true)
    try {
      const q = consultaReporte(periodo.desde, periodo.hasta, '')
      guardarArchivo(
        await api.blob(`/pagos/auditoria.zip${q}`),
        `auditoria-${periodo.desde}-${periodo.hasta}.zip`,
      )
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    } finally {
      setBajando(false)
    }
  }
  const autoriza =
    usa(perfil, 'compras') && (perfil?.es_admin || perfil?.permisos?.autoriza_compras)
  const abre = {
    banco: perfil?.es_admin || perfil?.permisos?.concilia_pagos,
    ficha: true,
    compra: usa(perfil, 'compras') && perfil && manejaCompras(perfil),
  }
  const hay = datos ? PENDIENTES.filter((p) => datos.no_cuadra[p.clave]?.pagos) : []
  return (
    <>
      <h1>Entradas y salidas</h1>
      <p className="ayuda">Aquí solo se consulta: cada cosa se arregla en su pantalla.</p>
      {autoriza && <PorAutorizar />}
      <h2>La cuenta del banco</h2>
      <CamposPeriodo periodo={periodo} onCambio={setPeriodo} />
      {!alReves(periodo) && (
        <p>
          <button
            className="btn secundario"
            disabled={bajando}
            onClick={() => void descargarAuditoria()}
          >
            {bajando ? 'Preparando carpeta…' : 'Descargar carpeta de auditoría (ZIP)'}
          </button>
        </p>
      )}
      {error && <p className="error">{error}</p>}
      {datos && !alReves(periodo) && (
        <div className={enCurso ? 'resultado cargando' : 'resultado'}>
          <p>
            {datos.ultimo
              ? `El último movimiento subido del banco es del ${soloDia(datos.ultimo)}.`
              : 'Todavía no se sube ningún movimiento del banco: lo hace contabilidad, en Conciliación.'}
          </p>
          {datos.ultimo && (
            <div className="reparto">
              <Lado titulo="Entró" columna="De qué" lado={datos.entro} />
              {datos.salio && <Lado titulo="Salió" columna="A quién" lado={datos.salio} />}
            </div>
          )}
          <h2>Lo que no cuadra</h2>
          <p className="ayuda">De cualquier fecha, no solo de las de arriba.</p>
          {hay.length === 0 ? (
            <p className="vacio">Todo cuadra.</p>
          ) : (
            <table className="tabla-montos">
              <thead>
                <tr>
                  <th>Qué</th>
                  <th>Cuántos</th>
                  <th>Monto</th>
                </tr>
              </thead>
              <tbody>
                {hay.map((p) => {
                  const { pagos, total, desde } = datos.no_cuadra[p.clave]!
                  return (
                    <tr key={p.clave}>
                      <td>
                        {abre[p.es] ? <Link to={p.a}>{p.que}</Link> : p.que}
                        <span className="sub">{p.quien}</span>
                      </td>
                      <td>{pagos}</td>
                      <td>
                        {total && pesos(total)}
                        {desde && <span className="sub">Desde el {soloDia(desde)}</span>}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          )}
        </div>
      )}
    </>
  )
}

/** Las compras que esperan su autorización, cada una con lo que cuesta. */
function PorAutorizar() {
  const { datos, error } = useDatos<Pagina<OrdenDeCompra>>(
    '/compras/ordenes/?estado=por_autorizar',
    'No se pudieron cargar las compras por autorizar.',
    CADA_MINUTO,
  )
  return (
    <section>
      <div className="encabezado-seccion">
        <h2>Por autorizar</h2>
        {datos && datos.count > 5 && <Link to="/compras">Ver las {datos.count}</Link>}
      </div>
      {error && <p className="error">{error}</p>}
      {datos?.count === 0 && <p className="vacio">No hay compras por autorizar.</p>}
      <ul className="derivaciones">
        {datos?.results.slice(0, 5).map((o) => (
          <li key={o.id}>
            <Link to={`/compras/${o.id}`}>
              {o.folio}, {o.proveedor.nombre}
            </Link>
            <span>{pesos(o.total)}</span>
            <span className="entero">Hecha {haceCuanto(o.creada)}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}

function Lado({
  titulo,
  columna,
  lado,
}: {
  titulo: string
  columna: string
  lado: Estado['entro']
}) {
  return (
    <section>
      <Cifra titulo={titulo} de={lado} />
      {lado.pagos > 0 && (
        <table className="tabla-montos">
          <thead>
            <tr>
              <th>{columna}</th>
              <th>Monto</th>
            </tr>
          </thead>
          <tbody>
            {lado.de_que.map((d, i) => (
              <tr key={i}>
                <td>{d.nombre}</td>
                <td>{pesos(d.total)}</td>
              </tr>
            ))}
            {lado.por_conciliar.pagos > 0 && (
              <tr>
                <td>
                  <strong>Falta conciliar</strong>
                </td>
                <td>{pesos(lado.por_conciliar.total)}</td>
              </tr>
            )}
          </tbody>
        </table>
      )}
    </section>
  )
}

function Cifra({ titulo, de }: { titulo: string; de: Cobrado }) {
  return (
    <div className="cifra">
      <strong>{pesos(de.total)}</strong>
      <span>
        {titulo}: {de.pagos} {de.pagos === 1 ? 'movimiento' : 'movimientos'}
      </span>
    </div>
  )
}

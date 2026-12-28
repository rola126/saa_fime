import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { consultaReporte, periodoDe } from '../api/reportes'
import type {
  Documento,
  Equipo,
  Evento,
  Falla,
  FichaDePago,
  Insumo,
  MiAsistencia,
  MisPlaneaciones,
  JuntaPorVenir,
  ReunionDeAcademia,
  OrdenDeCompra,
  Pagina,
  PeticionDeDatos,
  PortadaComunicacion,
  Requisicion,
  ResumenAlumnos,
  ResumenAE,
  ResumenAtencion,
  ResumenBadges,
  ResumenCursos,
  ResumenCapacitacion,
  ResumenContabilidad,
  ResumenLaboratorios,
  ResumenOficios,
  ResumenReporte,
  ResumenReservas,
  Rutina,
  SolicitudEnLinea,
} from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import { Tendencia } from '../components/administracion/Graficas'
import { Interruptor } from '../components/Circuito'
import { atiendeMantenimiento, coordinaAE, manejaCompras, manejaReservas, usa } from '../modulos'
import { cuandoEs, diasDesde, haceCuanto, hoyEnTexto, soloDia } from '../utils/fecha'

const CADA_MINUTO = 60_000
const ERROR = 'No se pudo cargar todo el resumen. Revisa la conexión.'

/** Un ramal del tablero: la cifra de un módulo, que lleva a él. */
function Ramal({
  a,
  valor,
  texto,
  nota,
  atencion = false,
}: {
  a: string
  valor: number
  texto: string
  nota: string
  atencion?: boolean
}) {
  return (
    <li className={atencion ? 'ramal abierto' : 'ramal cerrado'}>
      <Link to={a}>
        <Interruptor />
        <div>
          <strong>{valor.toLocaleString('es-MX')}</strong>
          <span>{texto}</span>
          <small>{nota}</small>
        </div>
      </Link>
    </li>
  )
}

function Pendientes({
  titulo,
  vacio,
  hay,
  todos,
  children,
}: {
  titulo: string
  vacio: string
  hay: boolean
  todos: string
  children: ReactNode
}) {
  return (
    <section>
      <div className="encabezado-seccion">
        <h2>{titulo}</h2>
        {hay && <Link to={todos}>Ver lista</Link>}
      </div>
      {hay ? <ul className="derivaciones">{children}</ul> : <p className="vacio">{vacio}</p>}
    </section>
  )
}

/** Lo que hay que atender hoy y cómo va cada módulo, según lo que puede ver cada quien. */
export default function Inicio() {
  const { perfil } = useAuth()
  const mes = periodoDe('mes')
  const tramites = usa(perfil, 'tramites')
  const mantenimiento = usa(perfil, 'mantenimiento')
  const pagos = usa(perfil, 'pagos')
  const compras = usa(perfil, 'compras')
  const compra = perfil !== null && manejaCompras(perfil)
  const atiende = perfil !== null && atiendeMantenimiento(perfil)
  const rastrea = perfil?.es_admin || perfil?.permisos?.confirma_pagos
  const veReportes = tramites && (perfil?.es_admin || perfil?.permisos?.ve_reportes)
  const emite = tramites && perfil?.permisos?.emite !== false
  const cobrar = useDatos<Pagina<Documento>>(
    emite || (tramites && perfil?.permisos?.registra_pagos)
      ? '/documentos/?estado_pago=pendiente'
      : null,
    ERROR,
    CADA_MINUTO,
  )
  const fallas = useDatos<Pagina<Falla>>(
    mantenimiento ? '/mantenimiento/?estado=abiertas' : null,
    ERROR,
    CADA_MINUTO,
  )
  const equipo = useDatos<Pagina<Equipo>>(
    mantenimiento && atiende ? '/mantenimiento/equipos/?estado=por_reparar' : null,
    ERROR,
    CADA_MINUTO,
  )
  const rutinas = useDatos<Pagina<Rutina>>(
    mantenimiento ? '/mantenimiento/rutinas/?estado=tocan' : null,
    ERROR,
    CADA_MINUTO,
  )
  const insumos = useDatos<Pagina<Insumo>>(
    mantenimiento && atiende ? '/mantenimiento/insumos/?estado=por_pedir' : null,
    ERROR,
    CADA_MINUTO,
  )
  const fichas = useDatos<Pagina<FichaDePago>>(
    pagos ? `/pagos/fichas/?estado=${rastrea ? 'por_rastrear' : 'por_pagar'}` : null,
    ERROR,
    CADA_MINUTO,
  )
  const entregar = useDatos<Pagina<FichaDePago>>(
    pagos ? '/pagos/fichas/?estado=por_entregar' : null,
    ERROR,
    CADA_MINUTO,
  )
  const solicitudes = useDatos<Pagina<SolicitudEnLinea>>(
    usa(perfil, 'solicitudes') ? '/solicitudes/' : null,
    ERROR,
    CADA_MINUTO,
  )
  const peticiones = useDatos<Pagina<PeticionDeDatos>>(
    usa(perfil, 'privacidad') ? '/privacidad/peticiones/' : null,
    ERROR,
    CADA_MINUTO,
  )
  const pedidos = useDatos<Pagina<Requisicion>>(
    compras ? '/compras/requisiciones/?estado=por_atender' : null,
    ERROR,
    CADA_MINUTO,
  )
  const ordenes = useDatos<Pagina<OrdenDeCompra>>(
    compras && compra ? '/compras/ordenes/?estado=por_autorizar' : null,
    ERROR,
    CADA_MINUTO,
  )
  const porPagar = useDatos<Pagina<OrdenDeCompra>>(
    compras && compra ? '/compras/ordenes/?estado=por_pagar' : null,
    ERROR,
    CADA_MINUTO,
  )
  const reporte = useDatos<ResumenReporte>(
    veReportes ? `/reportes/resumen/${consultaReporte(mes.desde, mes.hasta, '')}` : null,
    ERROR,
    CADA_MINUTO,
  )
  const alumnos = useDatos<ResumenAlumnos>(
    perfil?.es_admin ? '/gestion/alumnos/resumen/' : null,
    ERROR,
    CADA_MINUTO,
  )
  const respaldos = useDatos<Pagina<Evento>>(
    perfil?.es_admin ? `/gestion/bitacora/?q=${encodeURIComponent('Respaldó el sistema')}` : null,
    ERROR,
    CADA_MINUTO,
  )
  const arranque = useDatos<{
    completados: number
    total: number
    pasos: { clave: string; texto: string; donde: string; ruta: string; hecho: boolean }[]
  }>(perfil?.es_admin ? '/gestion/arranque/' : null, ERROR, CADA_MINUTO)
  const labs = useDatos<ResumenLaboratorios>(
    usa(perfil, 'laboratorios') ? '/laboratorios/material/resumen/' : null,
    ERROR,
    CADA_MINUTO,
  )
  const cap = useDatos<ResumenCapacitacion>(
    usa(perfil, 'capacitacion') ? '/capacitacion/registros/resumen/' : null,
    ERROR,
    CADA_MINUTO,
  )
  const agenda = useDatos<PortadaComunicacion>(
    usa(perfil, 'comunicacion') ? '/comunicacion/portada/' : null,
    ERROR,
    CADA_MINUTO,
  )
  const atencion = useDatos<ResumenAtencion>(
    usa(perfil, 'atencion') ? '/atencion/casos/resumen/' : null,
    ERROR,
    CADA_MINUTO,
  )
  const ae = useDatos<ResumenAE>(
    usa(perfil, 'extracurriculares') ? '/extracurriculares/resumen/' : null,
    ERROR,
    CADA_MINUTO,
  )
  const oficios = useDatos<ResumenOficios>(
    usa(perfil, 'oficios') ? '/oficios/resumen/' : null,
    ERROR,
    CADA_MINUTO,
  )
  const reservas = useDatos<ResumenReservas>(
    usa(perfil, 'reservas') ? '/reservas/resumen/' : null,
    ERROR,
    CADA_MINUTO,
  )
  const planeaciones = useDatos<MisPlaneaciones>(
    usa(perfil, 'docentes') ? '/docentes/mio/planeaciones/' : null,
    ERROR,
    CADA_MINUTO,
  )
  const reuniones = useDatos<ReunionDeAcademia[]>(
    usa(perfil, 'docentes') ? '/docentes/mio/reuniones/' : null,
    ERROR,
    CADA_MINUTO,
  )
  const juntas = useDatos<JuntaPorVenir[]>(
    usa(perfil, 'oficios') ? '/oficios/minutas/proximas/' : null,
    ERROR,
    CADA_MINUTO,
  )
  const asistencia = useDatos<{ sin_registro: number; por_revisar: number }>(
    usa(perfil, 'docentes') && (perfil?.es_admin || perfil?.permisos?.lleva_asistencia)
      ? '/docentes/asistencia/pendientes/'
      : null,
    ERROR,
    CADA_MINUTO,
  )
  const miAsistencia = useDatos<MiAsistencia>(
    usa(perfil, 'docentes') ? '/docentes/mio/asistencia/' : null,
    ERROR,
  )
  const contabilidad = useDatos<ResumenContabilidad>(
    usa(perfil, 'contabilidad') ? '/contabilidad/resumen/' : null,
    ERROR,
    CADA_MINUTO,
  )
  const badges = useDatos<ResumenBadges>(
    usa(perfil, 'badges') ? '/badges/resumen/' : null,
    ERROR,
    CADA_MINUTO,
  )
  const cursos = useDatos<ResumenCursos>(
    usa(perfil, 'cursos') ? '/cursos/resumen/' : null,
    ERROR,
    CADA_MINUTO,
  )
  const respaldo = respaldos.datos?.results[0]?.fecha
  const sinRespaldo = respaldo ? diasDesde(respaldo) : 0
  const error = [
    cobrar,
    fallas,
    rutinas,
    insumos,
    fichas,
    solicitudes,
    peticiones,
    pedidos,
    ordenes,
    porPagar,
    reporte,
    alumnos,
    respaldos,
    labs,
    cap,
    agenda,
    atencion,
    ae,
    oficios,
    reservas,
    planeaciones,
    reuniones,
    juntas,
    asistencia,
    miAsistencia,
    contabilidad,
    badges,
    cursos,
  ].find((d) => d.error)?.error
  const porIr = (reuniones.datos ?? []).filter((r) => !r.cancelada && r.voy !== false)
  const proxima = porIr.at(0)
  const juntasPorIr = (juntas.datos ?? []).filter((r) => !r.cancelada && r.voy !== false)
  const sinJustificar = miAsistencia.datos?.periodo
    ? miAsistencia.datos.por_justificar.filter((c) => c.estado === 'sin_registro' && !c.por_revisar)
        .length
    : undefined
  const urgente = fallas.datos?.results[0]?.urgente === true // lo urgente viene primero

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Hoy, {hoyEnTexto()}</h1>
        <div className="acciones">
          {emite && (
            <Link className="btn" to="/emitir">
              Nuevo documento
            </Link>
          )}
          {mantenimiento && (
            <Link className="btn secundario" to="/mantenimiento/nueva">
              Reportar una falla
            </Link>
          )}
          {mantenimiento && (
            <Link className="btn secundario" to="/mantenimiento/limpieza">
              Pedir limpieza
            </Link>
          )}
          {pagos && (
            <Link className="btn secundario" to="/pagos/nueva">
              Nueva ficha de pago
            </Link>
          )}
          {compras && (
            <Link className="btn secundario" to="/requisiciones/nueva">
              Pedir una compra
            </Link>
          )}
        </div>
      </div>
      {error && <p className="error">{error}</p>}
      {arranque.datos?.pasos && arranque.datos.pasos.length > 0 && (
        <details
          className="arranque"
          open={arranque.datos.completados < arranque.datos.total || undefined}
        >
          <summary>
            <strong>
              Lista de arranque: {arranque.datos.completados} de {arranque.datos.total}
            </strong>
          </summary>
          <ul className="lista-arranque">
            {arranque.datos.pasos.map((p) => (
              <li key={p.clave} className={p.hecho ? 'hecho' : 'falta'}>
                <span className={`etiqueta ${p.hecho ? 'pagado' : 'pendiente'}`}>
                  {p.hecho ? 'Listo' : 'Falta'}
                </span>{' '}
                <span>{p.texto}</span> <Link to={p.ruta}>{p.donde}</Link>
              </li>
            ))}
          </ul>
        </details>
      )}
      {!perfil?.es_admin && perfil?.modulos.length === 0 && (
        <p className="vacio">
          Todavía no puedes entrar a ningún módulo. Pídele al administrador que te agregue a un
          grupo.
        </p>
      )}
      <ul className="tablero" aria-label="Cómo va cada área">
        {reporte.datos && (
          <Ramal
            a="/documentos"
            valor={reporte.datos.vigentes}
            texto="Documentos este mes"
            nota={`${reporte.datos.cancelados} ${reporte.datos.cancelados === 1 ? 'cancelado' : 'cancelados'}`}
          />
        )}
        {cobrar.datos && (
          <Ramal
            a="/documentos?pago=pendiente"
            valor={cobrar.datos.count}
            texto="Documentos no pagados"
            nota={cobrar.datos.count ? 'No se entregan hasta el pago' : 'Todo al corriente'}
            atencion={cobrar.datos.count > 0}
          />
        )}
        {fallas.datos && (
          <Ramal
            a="/mantenimiento"
            valor={fallas.datos.count}
            texto="Fallas y limpieza"
            nota={
              urgente ? 'Hay urgentes' : fallas.datos.count ? 'Ninguna urgente' : 'Nada pendiente'
            }
            atencion={urgente}
          />
        )}
        {rutinas.datos && rutinas.datos.count > 0 && (
          <Ramal
            a="/rutinas"
            valor={rutinas.datos.count}
            texto="Rutinas por hacer"
            nota="Limpiar y revisar, para que no falle"
            atencion
          />
        )}
        {insumos.datos && insumos.datos.count > 0 && (
          <Ramal
            a="/insumos?estado=por_pedir"
            valor={insumos.datos.count}
            texto="Insumos por pedir"
            nota="Quedan pocos"
            atencion
          />
        )}
        {equipo.datos && (
          <Ramal
            a="/equipos?estado=por_reparar"
            valor={equipo.datos.count}
            texto="Equipo por reparar"
            nota="En talleres y laboratorios"
            atencion={equipo.datos.count > 0}
          />
        )}
        {planeaciones.datos?.id && planeaciones.datos.faltan > 0 && (
          <Ramal
            a="/mis-planeaciones"
            valor={planeaciones.datos.faltan}
            texto="Planeaciones por terminar"
            nota={
              planeaciones.datos.atrasada
                ? 'Ya se pasó el último día'
                : `Hasta el ${soloDia(planeaciones.datos.hasta ?? '')}`
            }
            atencion
          />
        )}
        {asistencia.datos && asistencia.datos.sin_registro + asistencia.datos.por_revisar > 0 && (
          <Ramal
            a="/asistencia"
            valor={asistencia.datos.sin_registro}
            texto="Clases de hoy sin registro"
            nota={
              asistencia.datos.por_revisar
                ? `Justificaciones por revisar: ${asistencia.datos.por_revisar}`
                : 'Ninguna justificación por revisar'
            }
            atencion
          />
        )}
        {sinJustificar !== undefined && (sinJustificar > 0 || !miAsistencia.datos?.celular) && (
          <Ramal
            a="/mi-asistencia"
            valor={sinJustificar}
            texto="Clases tuyas sin registro"
            nota={
              miAsistencia.datos?.celular
                ? 'Falta justificarlas'
                : 'Enlaza tu celular para registrarte al llegar'
            }
            atencion
          />
        )}
        {proxima && (
          <Ramal
            a="/academias"
            valor={porIr.length}
            texto={porIr.length === 1 ? 'Reunión de academia' : 'Reuniones de academia'}
            nota={`${soloDia(proxima.fecha)}, ${proxima.desde}${
              porIr.some((r) => r.voy === null) ? '. Falta decir si vas' : ''
            }`}
            atencion={porIr.some((r) => r.voy === null)}
          />
        )}
        {solicitudes.datos && (
          <Ramal
            a="/solicitudes"
            valor={solicitudes.datos.count}
            texto="Solicitudes en línea"
            nota={solicitudes.datos.count ? 'Falta atenderlas' : 'Ninguna pendiente'}
            atencion={solicitudes.datos.count > 0}
          />
        )}
        {peticiones.datos && (
          <Ramal
            a="/datos-personales"
            valor={peticiones.datos.count}
            texto="Peticiones sobre datos personales"
            nota={peticiones.datos.count ? 'Falta contestarlas' : 'Ninguna pendiente'}
            atencion={peticiones.datos.count > 0}
          />
        )}
        {fichas.datos && (
          <Ramal
            a={rastrea ? '/pagos?estado=por_rastrear' : '/pagos'}
            valor={fichas.datos.count}
            texto={rastrea ? 'Pagos por validar' : 'Fichas por pagar'}
            nota={fichas.datos.count ? 'Falta validar su pago' : 'Ninguna pendiente'}
            atencion={rastrea && fichas.datos.count > 0}
          />
        )}
        {entregar.datos && (
          <Ramal
            a="/pagos?estado=por_entregar"
            valor={entregar.datos.count}
            texto="Pagados por entregar"
            nota={entregar.datos.count ? 'Falta hacerlos o darlos' : 'Ninguno pendiente'}
            atencion={entregar.datos.count > 0}
          />
        )}
        {pedidos.datos && (
          <Ramal
            a="/requisiciones"
            valor={pedidos.datos.count}
            texto="Compras pedidas"
            nota={pedidos.datos.count ? 'Falta hacer su orden' : 'Ninguna pendiente'}
            atencion={compra && pedidos.datos.count > 0}
          />
        )}
        {ordenes.datos && (
          <Ramal
            a="/compras"
            valor={ordenes.datos.count}
            texto="Compras por autorizar"
            nota={ordenes.datos.count ? 'Falta autorizarlas' : 'Ninguna pendiente'}
            atencion={
              (perfil?.es_admin || perfil?.permisos?.autoriza_compras) && ordenes.datos.count > 0
            }
          />
        )}
        {porPagar.datos && (
          <Ramal
            a="/compras?estado=por_pagar"
            valor={porPagar.datos.count}
            texto="Compras por pagar"
            nota={porPagar.datos.count ? 'Falta pagar su factura' : 'Ninguna pendiente'}
            atencion={
              (perfil?.es_admin || perfil?.permisos?.maneja_compras) && porPagar.datos.count > 0
            }
          />
        )}
        {alumnos.datos && (
          <Ramal
            a="/administracion/alumnos"
            valor={alumnos.datos.activos}
            texto="Alumnos activos"
            nota={
              alumnos.datos.por_clasificar
                ? `${alumnos.datos.por_clasificar} por clasificar`
                : 'Padrón al día'
            }
            atencion={alumnos.datos.por_clasificar > 0}
          />
        )}
        {respaldos.datos && (
          <Ramal
            a="/administracion/bitacora"
            valor={sinRespaldo}
            texto={respaldo ? 'Días sin respaldo' : 'Respaldos del sistema'}
            nota={respaldo ? `El último, ${haceCuanto(respaldo)}` : 'Todavía no hay ninguno'}
            atencion={!respaldo || sinRespaldo > 1}
          />
        )}
        {labs.datos && (
          <Ramal
            a="/laboratorios"
            valor={labs.datos.en_prestamo + labs.datos.incidencias}
            texto="Material en préstamo"
            nota={
              labs.datos.vencidos > 0
                ? `${labs.datos.vencidos} vencido(s)`
                : labs.datos.incidencias > 0
                  ? `${labs.datos.incidencias} dañado(s) o extraviado(s)`
                  : 'Sin vencimientos'
            }
            atencion={labs.datos.vencidos > 0 || labs.datos.incidencias > 0}
          />
        )}
        {cap.datos && cap.datos.vencidas + cap.datos.por_vencer > 0 && (
          <Ramal
            a="/capacitacion"
            valor={cap.datos.vencidas + cap.datos.por_vencer}
            texto="Certificaciones por revisar"
            nota={`${cap.datos.vencidas} vencida(s), ${cap.datos.por_vencer} por vencer`}
            atencion
          />
        )}
        {atencion.datos && (
          <Ramal
            a="/atencion"
            valor={atencion.datos.abiertos}
            texto="Casos de atención"
            nota={
              atencion.datos.vencidos > 0
                ? `${atencion.datos.vencidos} vencido(s)`
                : atencion.datos.abiertos > 0
                  ? 'Dentro de plazo'
                  : 'Ninguno abierto'
            }
            atencion={atencion.datos.vencidos > 0}
          />
        )}
        {ae.datos && (
          <Ramal
            a="/extracurriculares"
            valor={
              perfil && coordinaAE(perfil)
                ? ae.datos.actividades_pendientes
                : ae.datos.actividades_aprobadas
            }
            texto={
              perfil && coordinaAE(perfil) ? 'AE por aprobar' : 'Actividades extracurriculares'
            }
            nota={
              ae.datos.candidatos_liberacion > 0
                ? `${ae.datos.candidatos_liberacion} listo(s) para liberar`
                : `${ae.datos.inscripciones_activas} inscripción(es) activa(s)`
            }
            atencion={Boolean(perfil && coordinaAE(perfil) && ae.datos.actividades_pendientes > 0)}
          />
        )}
        {juntasPorIr[0] && (
          <Ramal
            a="/minutas"
            valor={juntasPorIr.length}
            texto={juntasPorIr.length === 1 ? 'Junta' : 'Juntas'}
            nota={`${cuandoEs(juntasPorIr[0])}${
              juntasPorIr.some((r) => r.voy === null) ? '. Falta decir si vas' : ''
            }`}
            atencion={juntasPorIr.some((r) => r.voy === null)}
          />
        )}
        {oficios.datos && (
          <Ramal
            a="/acuerdos"
            valor={oficios.datos.acuerdos_pendientes}
            texto="Acuerdos pendientes"
            nota={
              oficios.datos.acuerdos_vencidos > 0
                ? `${oficios.datos.acuerdos_vencidos} vencido(s)`
                : oficios.datos.mis_acuerdos_pendientes > 0
                  ? `${oficios.datos.mis_acuerdos_pendientes} asignado(s) a ti`
                  : `${oficios.datos.oficios_anio} oficios en ${oficios.datos.anio}`
            }
            atencion={oficios.datos.acuerdos_vencidos > 0}
          />
        )}
        {reservas.datos && (
          <Ramal
            a="/reservas"
            valor={
              perfil && manejaReservas(perfil)
                ? reservas.datos.pendientes + reservas.datos.retrasadas
                : reservas.datos.mis_activas
            }
            texto={
              perfil && manejaReservas(perfil) ? 'Reservas por atender' : 'Mis reservas activas'
            }
            nota={
              reservas.datos.retrasadas > 0
                ? `${reservas.datos.retrasadas} devolución(es) retrasada(s)`
                : reservas.datos.en_uso > 0
                  ? `${reservas.datos.en_uso} en uso ahora`
                  : `${reservas.datos.hoy_aprobadas} aprobada(s) hoy`
            }
            atencion={
              reservas.datos.retrasadas > 0 ||
              Boolean(perfil && manejaReservas(perfil) && reservas.datos.pendientes > 0)
            }
          />
        )}
        {contabilidad.datos && (
          <Ramal
            a="/gastos-contables"
            valor={contabilidad.datos.gastos_por_autorizar}
            texto="Gastos por autorizar"
            nota={
              contabilidad.datos.sin_clasificar > 0
                ? `${contabilidad.datos.sin_clasificar} sin clasificar · ${contabilidad.datos.salidas_por_conciliar} salida(s) libres`
                : `${contabilidad.datos.salidas_por_conciliar} salida(s) por conciliar`
            }
            atencion={
              contabilidad.datos.gastos_por_autorizar > 0 || contabilidad.datos.sin_clasificar > 0
            }
          />
        )}
        {badges.datos && (
          <Ramal
            a="/badges"
            valor={badges.datos.emitidas_vigentes}
            texto="Insignias vigentes"
            nota={
              badges.datos.insignias_activas > 0
                ? `${badges.datos.insignias_activas} en catálogo · ${badges.datos.emitidas_mes} este mes`
                : 'Catálogo vacío'
            }
          />
        )}
        {cursos.datos && (
          <Ramal
            a="/inscripciones-cursos"
            valor={cursos.datos.inscripciones_activas}
            texto="Inscritos en cursos"
            nota={
              cursos.datos.cursos_publicados > 0
                ? `${cursos.datos.cursos_publicados} publicados · ${cursos.datos.entregas_por_revisar} entregas por revisar`
                : 'Catálogo vacío'
            }
            atencion={cursos.datos.entregas_por_revisar > 0}
          />
        )}
      </ul>
      {agenda.datos && (agenda.datos.avisos.length > 0 || agenda.datos.eventos.length > 0) && (
        <div className="reparto">
          {agenda.datos.avisos.length > 0 && (
            <section>
              <div className="encabezado-seccion">
                <h2>Avisos oficiales</h2>
                <Link to="/avisos">Ver todos</Link>
              </div>
              {agenda.datos.avisos.map((a) => (
                <article
                  key={a.id}
                  className={
                    a.prioridad === 'importante' ? 'aviso-oficial importante' : 'aviso-oficial'
                  }
                >
                  <h3>{a.titulo}</h3>
                  <p className="texto-libre">{a.cuerpo}</p>
                </article>
              ))}
            </section>
          )}
          {agenda.datos.eventos.length > 0 && (
            <section>
              <div className="encabezado-seccion">
                <h2>Próximas fechas</h2>
                <Link to="/calendario">Ver calendario</Link>
              </div>
              <ul className="derivaciones">
                {agenda.datos.eventos.map((ev) => (
                  <li key={ev.id}>
                    <strong>{ev.titulo}</strong>
                    <span>
                      {ev.inicio === ev.fin
                        ? soloDia(ev.inicio)
                        : `${soloDia(ev.inicio)} – ${soloDia(ev.fin)}`}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      )}
      <div className="reparto">
        {cobrar.datos && (
          <Pendientes
            titulo="No pagados"
            hay={cobrar.datos.count > 0}
            todos="/documentos?pago=pendiente"
            vacio="No hay documentos por cobrar."
          >
            {cobrar.datos.results.slice(0, 5).map((d) => (
              <li key={d.codigo}>
                <Link to={`/documento/${d.folio ?? d.codigo}`}>{d.destinatario}</Link>
                <span>{haceCuanto(d.fecha)}</span>
                <span className="entero">{d.tipo}</span>
              </li>
            ))}
          </Pendientes>
        )}
        {fallas.datos && (
          <Pendientes
            titulo="Fallas y limpieza"
            hay={fallas.datos.count > 0}
            todos="/mantenimiento"
            vacio="No hay nada pendiente."
          >
            {fallas.datos.results.slice(0, 5).map((f) => (
              <li key={f.id}>
                <Link to={`/mantenimiento/${f.id}`}>{f.titulo}</Link>
                <span>{haceCuanto(f.fecha)}</span>
                <span className="entero">
                  {f.urgente && <span className="etiqueta cancelado">Urgente</span>}
                  {f.lugar}
                </span>
              </li>
            ))}
          </Pendientes>
        )}
      </div>
      {reporte.datos && reporte.datos.total > 0 && (
        <section>
          <div className="encabezado-seccion">
            <h2>Documentos emitidos este mes, por día</h2>
            <Link to="/reportes">Ver reportes</Link>
          </div>
          <Tendencia puntos={reporte.datos.serie.puntos} agrupar={reporte.datos.serie.agrupar} />
        </section>
      )}
    </>
  )
}

import { useState } from 'react'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import { fechaISO, guardarArchivo } from '../api/reportes'
import type { TableroResumen } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { soloDia } from '../utils/fecha'
import { pesos } from '../utils/pesos'

function rangoInicial(): [string, string] {
  const hoy = new Date()
  const inicio = new Date(hoy.getFullYear(), hoy.getMonth(), 1)
  return [fechaISO(inicio), fechaISO(hoy)]
}

function Comparativo({
  actual,
  previo,
  dinero,
}: {
  actual: string | number
  previo: string | number
  dinero?: boolean
}) {
  const a = Number(actual)
  const p = Number(previo)
  const diff = a - p
  const texto = dinero ? pesos(Math.abs(diff).toFixed(2)) : String(Math.abs(diff))
  if (diff === 0) return <span className="ayuda">Igual que el periodo previo</span>
  return (
    <span className="ayuda">
      {diff > 0 ? `+${texto}` : `−${texto}`} vs. previo ({dinero ? pesos(String(previo)) : previo})
    </span>
  )
}

/** Tablero ejecutivo con comparativo vs. periodo anterior e informe en PDF. */
export default function Tablero() {
  const avisar = useAvisar()
  const [inicial] = useState(rangoInicial)
  const [desde, setDesde] = useState(inicial[0])
  const [hasta, setHasta] = useState(inicial[1])
  const [bajando, setBajando] = useState(false)

  const consulta = new URLSearchParams({ desde, hasta })
  const { datos, error } = useDatos<TableroResumen>(
    desde && hasta ? `/tablero/resumen/?${consulta}` : null,
    'No se pudo cargar el tablero.',
  )

  function ponerAtajo(tipo: 'mes' | 'anterior' | 'semestre' | 'anio') {
    const hoy = new Date()
    if (tipo === 'mes') {
      setDesde(fechaISO(new Date(hoy.getFullYear(), hoy.getMonth(), 1)))
      setHasta(fechaISO(hoy))
    } else if (tipo === 'anterior') {
      setDesde(fechaISO(new Date(hoy.getFullYear(), hoy.getMonth() - 1, 1)))
      setHasta(fechaISO(new Date(hoy.getFullYear(), hoy.getMonth(), 0)))
    } else if (tipo === 'semestre') {
      const mes = hoy.getMonth() <= 6 ? 0 : 7
      setDesde(fechaISO(new Date(hoy.getFullYear(), mes, 1)))
      setHasta(fechaISO(hoy))
    } else {
      setDesde(fechaISO(new Date(hoy.getFullYear(), 0, 1)))
      setHasta(fechaISO(hoy))
    }
  }

  async function descargarPdf() {
    setBajando(true)
    try {
      const blob = await api.blob(`/tablero/informe.pdf?${consulta}`)
      guardarArchivo(blob, `informe-fime-${desde}-${hasta}.pdf`)
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    } finally {
      setBajando(false)
    }
  }

  const sec = datos?.secciones
  const hayModulos = sec && Object.keys(sec).length > 0

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Tablero de la dirección</h1>
        <button className="btn" disabled={bajando} onClick={() => void descargarPdf()}>
          {bajando ? 'Generando PDF…' : 'Descargar informe ejecutivo (PDF)'}
        </button>
      </div>
      <div className="herramientas">
        <label>
          Desde
          <input type="date" value={desde} onChange={(e) => setDesde(e.target.value)} />
        </label>
        <label>
          Hasta
          <input type="date" value={hasta} onChange={(e) => setHasta(e.target.value)} />
        </label>
        <div className="chips" role="group" aria-label="Periodos rápidos">
          <button type="button" className="chip" onClick={() => ponerAtajo('mes')}>
            Este mes
          </button>
          <button type="button" className="chip" onClick={() => ponerAtajo('anterior')}>
            Mes anterior
          </button>
          <button type="button" className="chip" onClick={() => ponerAtajo('semestre')}>
            Este semestre
          </button>
          <button type="button" className="chip" onClick={() => ponerAtajo('anio')}>
            Este año
          </button>
        </div>
      </div>
      {datos && (
        <p className="ayuda">
          Se compara con el periodo previo: del {soloDia(datos.anterior_desde)} al{' '}
          {soloDia(datos.anterior_hasta)}.
        </p>
      )}
      {error && <p className="error">{error}</p>}
      {datos && !hayModulos && (
        <p className="vacio">No hay módulos operativos encendidos todavía.</p>
      )}
      {sec?.tramites && (
        <section>
          <h2>Trámites y constancias</h2>
          <div className="cifras">
            <div className="cifra">
              <strong>{sec.tramites.emitidos}</strong>
              <span>documentos emitidos</span>
              <Comparativo actual={sec.tramites.emitidos} previo={sec.tramites.emitidos_anterior} />
            </div>
            <div className="cifra">
              <strong>{sec.tramites.pendientes_pago}</strong>
              <span>pendientes de pago</span>
            </div>
            <div className="cifra">
              <strong>{sec.tramites.solicitudes_atendidas}</strong>
              <span>solicitudes en línea</span>
            </div>
            <div className="cifra">
              <strong>
                {sec.tramites.dias_promedio_solicitud !== null
                  ? `${sec.tramites.dias_promedio_solicitud} d`
                  : '—'}
              </strong>
              <span>atención promedio</span>
            </div>
          </div>
        </section>
      )}
      {sec?.pagos && (
        <section>
          <h2>Pagos y adeudos</h2>
          <div className="cifras">
            <div className="cifra">
              <strong>{pesos(sec.pagos.cobrado_validado)}</strong>
              <span>cobrado (validado)</span>
              <Comparativo
                actual={sec.pagos.cobrado_validado}
                previo={sec.pagos.cobrado_anterior}
                dinero
              />
            </div>
            <div className="cifra">
              <strong>{pesos(sec.pagos.conciliado)}</strong>
              <span>conciliado con el banco</span>
            </div>
            <div className="cifra">
              <strong>{pesos(sec.pagos.adeudos_pendientes_monto)}</strong>
              <span>por cobrar ({sec.pagos.alumnos_con_adeudo} alumnos)</span>
            </div>
          </div>
        </section>
      )}
      {sec?.mantenimiento && (
        <section>
          <h2>Mantenimiento y talleres</h2>
          <div className="cifras">
            <div className="cifra">
              <strong>{sec.mantenimiento.reportadas}</strong>
              <span>reportes recibidos</span>
              <Comparativo
                actual={sec.mantenimiento.reportadas}
                previo={sec.mantenimiento.reportadas_anterior}
              />
            </div>
            <div className="cifra">
              <strong>{sec.mantenimiento.terminadas}</strong>
              <span>terminados</span>
            </div>
            <div className="cifra">
              <strong>
                {sec.mantenimiento.dias_promedio_resolucion !== null
                  ? `${sec.mantenimiento.dias_promedio_resolucion} d`
                  : '—'}
              </strong>
              <span>resolución promedio</span>
            </div>
            <div className="cifra">
              <strong>{pesos(sec.mantenimiento.gastado_periodo)}</strong>
              <span>invertido en reparaciones</span>
            </div>
            <div className="cifra">
              <strong>
                {sec.mantenimiento.cumplimiento_tpm_pct !== null
                  ? `${sec.mantenimiento.cumplimiento_tpm_pct}%`
                  : '—'}
              </strong>
              <span>rutinas TPM a tiempo</span>
            </div>
          </div>
          {sec.mantenimiento.por_taller.length > 0 && (
            <table className="tabla-responsiva">
              <thead>
                <tr>
                  <th>Taller o lugar</th>
                  <th>Reportes</th>
                  <th>Inversión</th>
                </tr>
              </thead>
              <tbody>
                {sec.mantenimiento.por_taller.map((t) => (
                  <tr key={t.lugar}>
                    <td data-label="Taller o lugar">{t.lugar}</td>
                    <td data-label="Reportes">{t.fallas}</td>
                    <td data-label="Inversión">{pesos(t.gastado)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}
      {sec?.compras && (
        <section>
          <h2>Compras</h2>
          <div className="cifras">
            <div className="cifra">
              <strong>{sec.compras.ordenes_autorizadas}</strong>
              <span>órdenes autorizadas</span>
            </div>
            <div className="cifra">
              <strong>{pesos(sec.compras.ejercido)}</strong>
              <span>ejercido en pagos</span>
              <Comparativo
                actual={sec.compras.ejercido}
                previo={sec.compras.ejercido_anterior}
                dinero
              />
            </div>
          </div>
        </section>
      )}
      {sec?.laboratorios && (
        <section>
          <h2>Laboratorios</h2>
          <div className="cifras">
            <div className="cifra">
              <strong>{sec.laboratorios.prestamos_periodo}</strong>
              <span>préstamos en el periodo</span>
            </div>
            <div className="cifra">
              <strong>{sec.laboratorios.en_prestamo}</strong>
              <span>en préstamo hoy</span>
            </div>
            <div className="cifra">
              <strong>{sec.laboratorios.vencidos}</strong>
              <span>vencidos</span>
            </div>
            <div className="cifra">
              <strong>{sec.laboratorios.incidencias}</strong>
              <span>daños / extravíos</span>
            </div>
          </div>
        </section>
      )}
      {sec?.atencion && (
        <section>
          <h2>Atención a alumnos</h2>
          <div className="cifras">
            <div className="cifra">
              <strong>{sec.atencion.recibidos}</strong>
              <span>casos recibidos</span>
            </div>
            <div className="cifra">
              <strong>{sec.atencion.atendidos}</strong>
              <span>respondidos / cerrados</span>
            </div>
            <div className="cifra">
              <strong>{sec.atencion.abiertos}</strong>
              <span>abiertos hoy</span>
            </div>
            <div className="cifra">
              <strong>
                {sec.atencion.dias_promedio_respuesta !== null
                  ? `${sec.atencion.dias_promedio_respuesta} d`
                  : '—'}
              </strong>
              <span>primera respuesta</span>
            </div>
          </div>
        </section>
      )}
      {sec?.capacitacion && (
        <section>
          <h2>Capacitación</h2>
          <div className="cifras">
            <div className="cifra">
              <strong>{sec.capacitacion.registros_periodo}</strong>
              <span>cursos / certificaciones</span>
            </div>
            <div className="cifra">
              <strong>{sec.capacitacion.horas_periodo}</strong>
              <span>horas registradas</span>
            </div>
            <div className="cifra">
              <strong>{sec.capacitacion.vencidas}</strong>
              <span>vencidas</span>
            </div>
            <div className="cifra">
              <strong>{sec.capacitacion.por_vencer}</strong>
              <span>por vencer (60 d)</span>
            </div>
          </div>
        </section>
      )}
      {sec?.extracurriculares && (
        <section>
          <h2>Actividades extracurriculares</h2>
          <div className="cifras">
            <div className="cifra">
              <strong>{sec.extracurriculares.actividades_aprobadas}</strong>
              <span>actividades aprobadas</span>
            </div>
            <div className="cifra">
              <strong>{sec.extracurriculares.actividades_pendientes}</strong>
              <span>pendientes de aprobar</span>
            </div>
            <div className="cifra">
              <strong>{sec.extracurriculares.inscripciones_periodo}</strong>
              <span>inscripciones del periodo</span>
            </div>
            <div className="cifra">
              <strong>{sec.extracurriculares.horas_periodo} h</strong>
              <span>horas acreditadas</span>
            </div>
            <div className="cifra">
              <strong>{sec.extracurriculares.liberaciones_periodo}</strong>
              <span>liberaciones AE</span>
              <Comparativo
                actual={sec.extracurriculares.liberaciones_periodo}
                previo={sec.extracurriculares.liberaciones_anterior}
              />
            </div>
          </div>
        </section>
      )}
      {sec?.oficios && (
        <section>
          <h2>Oficios y minutas</h2>
          <div className="cifras">
            <div className="cifra">
              <strong>{sec.oficios.oficios_periodo}</strong>
              <span>oficios en el periodo</span>
            </div>
            <div className="cifra">
              <strong>{sec.oficios.minutas_periodo}</strong>
              <span>minutas levantadas</span>
            </div>
            <div className="cifra">
              <strong>{sec.oficios.acuerdos_abiertos}</strong>
              <span>acuerdos abiertos</span>
            </div>
            <div className={sec.oficios.acuerdos_vencidos > 0 ? 'cifra alerta' : 'cifra'}>
              <strong>{sec.oficios.acuerdos_vencidos}</strong>
              <span>acuerdos vencidos</span>
            </div>
          </div>
        </section>
      )}
      {sec?.reservas && (
        <section>
          <h2>Reservas de espacios y recursos</h2>
          <div className="cifras">
            <div className="cifra">
              <strong>{sec.reservas.reservas_periodo}</strong>
              <span>reservas en el periodo</span>
            </div>
            <div className={sec.reservas.pendientes > 0 ? 'cifra alerta' : 'cifra'}>
              <strong>{sec.reservas.pendientes}</strong>
              <span>pendientes de autorizar</span>
            </div>
            <div className="cifra">
              <strong>{sec.reservas.en_uso}</strong>
              <span>en uso hoy</span>
            </div>
            <div className={sec.reservas.retrasadas > 0 ? 'cifra alerta' : 'cifra'}>
              <strong>{sec.reservas.retrasadas}</strong>
              <span>devoluciones retrasadas</span>
            </div>
          </div>
        </section>
      )}
      {sec?.contabilidad && (
        <section>
          <h2>Contabilidad de la FIME</h2>
          <div className="cifras">
            <div className="cifra">
              <strong>{pesos(sec.contabilidad.ingresos_periodo)}</strong>
              <span>ingresos del periodo</span>
            </div>
            <div className="cifra">
              <strong>{pesos(sec.contabilidad.egresos_periodo)}</strong>
              <span>egresos del periodo</span>
            </div>
            <div className={Number(sec.contabilidad.resultado_neto) < 0 ? 'cifra alerta' : 'cifra'}>
              <strong>{pesos(sec.contabilidad.resultado_neto)}</strong>
              <span>resultado neto</span>
            </div>
            <div
              className={
                sec.contabilidad.gastos_por_autorizar > 0 || sec.contabilidad.sin_clasificar > 0
                  ? 'cifra alerta'
                  : 'cifra'
              }
            >
              <strong>{sec.contabilidad.gastos_por_autorizar}</strong>
              <span>por autorizar ({sec.contabilidad.sin_clasificar} sin clasificar)</span>
            </div>
          </div>
        </section>
      )}
      {sec?.badges && (
        <section>
          <h2>Badges (Open Badges 3.0)</h2>
          <div className="cifras">
            <div className="cifra">
              <strong>{sec.badges.emitidas_periodo}</strong>
              <span>emitidas en el periodo</span>
              <Comparativo
                actual={sec.badges.emitidas_periodo}
                previo={sec.badges.emitidas_anterior}
              />
            </div>
            <div className="cifra">
              <strong>{sec.badges.vigentes_total}</strong>
              <span>vigentes totales</span>
            </div>
            <div className="cifra">
              <strong>{sec.badges.insignias_activas}</strong>
              <span>insignias activas</span>
            </div>
            <div className={sec.badges.revocadas_periodo > 0 ? 'cifra alerta' : 'cifra'}>
              <strong>{sec.badges.revocadas_periodo}</strong>
              <span>revocadas en el periodo</span>
            </div>
          </div>
        </section>
      )}
      {sec?.cursos && (
        <section>
          <h2>Cursos y diplomados (LMS)</h2>
          <div className="cifras">
            <div className="cifra">
              <strong>{sec.cursos.inscripciones_periodo}</strong>
              <span>inscripciones en el periodo</span>
              <Comparativo
                actual={sec.cursos.inscripciones_periodo}
                previo={sec.cursos.inscripciones_anterior}
              />
            </div>
            <div className="cifra">
              <strong>{sec.cursos.completadas_periodo}</strong>
              <span>completados en el periodo</span>
            </div>
            <div className="cifra">
              <strong>{sec.cursos.cursos_publicados}</strong>
              <span>cursos publicados</span>
            </div>
            <div className={sec.cursos.entregas_por_revisar > 0 ? 'cifra alerta' : 'cifra'}>
              <strong>{sec.cursos.entregas_por_revisar}</strong>
              <span>entregas por revisar</span>
            </div>
          </div>
        </section>
      )}
    </>
  )
}

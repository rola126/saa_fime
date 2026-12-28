"""Cálculo de indicadores ejecutivos por periodo y comparativo anterior."""

from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, Sum
from django.utils import timezone

from acceso.modulos import encendidos


def _dinero(valor) -> str:
    return f"{(valor or Decimal(0)):.2f}"


def _dias_promedio(pares) -> float | None:
    tiempos = [(fin - ini).total_seconds() / 86400 for ini, fin in pares if fin and ini]
    return round(sum(tiempos) / len(tiempos), 1) if tiempos else None


def _tramites(desde: date, hasta: date, ant_desde: date, ant_hasta: date, activos):
    from constancias.models import Documento

    base = Documento.objects.filter(cancelado=False)
    emitidos = base.filter(fecha__date__range=(desde, hasta)).count()
    anterior = base.filter(fecha__date__range=(ant_desde, ant_hasta)).count()
    pendientes_pago = base.filter(estado_pago="pendiente").count()
    datos = {
        "emitidos": emitidos,
        "emitidos_anterior": anterior,
        "pendientes_pago": pendientes_pago,
        "solicitudes_atendidas": 0,
        "dias_promedio_solicitud": None,
    }
    if "solicitudes" in activos:
        from solicitudes.models import Solicitud

        atendidas = Solicitud.objects.filter(
            documento__isnull=False, creada__date__range=(desde, hasta)
        ).select_related("documento")
        pares = [(s.creada, s.documento.fecha) for s in atendidas]
        datos["solicitudes_atendidas"] = len(pares)
        datos["dias_promedio_solicitud"] = _dias_promedio(pares)
    return datos


def _pagos(desde: date, hasta: date, ant_desde: date, ant_hasta: date):
    from pagos.models import Adeudo
    from pagos.services import corte

    # Los del corte de caja, para que Dirección y caja digan lo mismo.
    ahora, antes = (
        {lado: Decimal(c[lado]["total"]) for lado in ("conciliado", "validado")}
        for c in (corte(desde, hasta), corte(ant_desde, ant_hasta))
    )
    pendientes = list(
        Adeudo.objects.por_cobrar().prefetch_related("renglones__ficha__pagos")
    )
    debe_total = sum((a.saldo for a in pendientes), Decimal(0))
    alumnos = len({a.alumno_id for a in pendientes})
    return {
        "cobrado_validado": _dinero(sum(ahora.values())),
        "cobrado_anterior": _dinero(sum(antes.values())),
        "conciliado": _dinero(ahora["conciliado"]),
        "adeudos_pendientes_monto": _dinero(debe_total),
        "alumnos_con_adeudo": alumnos,
    }


def _mantenimiento(desde: date, hasta: date, ant_desde: date, ant_hasta: date):
    from mantenimiento.models import Avance, Solicitud
    from mantenimiento.rutinas import a_tiempo

    reportadas = Solicitud.objects.filter(fecha__date__range=(desde, hasta)).count()
    anterior = Solicitud.objects.filter(
        fecha__date__range=(ant_desde, ant_hasta)
    ).count()
    terminadas_qs = Avance.objects.filter(
        estado=Solicitud.Estado.TERMINADA, fecha__date__range=(desde, hasta)
    ).select_related("solicitud")
    vistas: set[int] = set()
    pares = []
    for av in terminadas_qs:
        if av.solicitud_id not in vistas:
            vistas.add(av.solicitud_id)
            pares.append((av.solicitud.fecha, av.fecha))
    avances_periodo = Avance.objects.filter(fecha__date__range=(desde, hasta))
    gastado = avances_periodo.aggregate(total=Sum("costo", default=Decimal(0)))["total"]
    talleres: dict[str, dict] = {}
    for fila in (
        Solicitud.objects.filter(fecha__date__range=(desde, hasta))
        .values("lugar")
        .annotate(fallas=Count("id"))
    ):
        talleres[fila["lugar"]] = {
            "lugar": fila["lugar"],
            "fallas": fila["fallas"],
            "gastado": Decimal(0),
        }
    for fila in (
        avances_periodo.exclude(costo=None)
        .values("solicitud__lugar")
        .annotate(gastado=Sum("costo", default=Decimal(0)))
    ):
        lugar = fila["solicitud__lugar"]
        item = talleres.setdefault(
            lugar, {"lugar": lugar, "fallas": 0, "gastado": Decimal(0)}
        )
        item["gastado"] += fila["gastado"] or Decimal(0)
    por_taller = sorted(
        (
            {
                "lugar": t["lugar"],
                "fallas": t["fallas"],
                "gastado": _dinero(t["gastado"]),
            }
            for t in talleres.values()
        ),
        key=lambda x: (-Decimal(x["gastado"]), -x["fallas"], x["lugar"]),
    )[:10]
    return {
        "reportadas": reportadas,
        "reportadas_anterior": anterior,
        "terminadas": len(vistas),
        "dias_promedio_resolucion": _dias_promedio(pares),
        "gastado_periodo": _dinero(gastado),
        "por_taller": por_taller,
        "cumplimiento_tpm_pct": a_tiempo(),
    }


def _compras(desde: date, hasta: date, ant_desde: date, ant_hasta: date):
    from compras.models import Egreso, Orden

    autorizadas = Orden.objects.filter(
        cancelada=None, autorizada__date__range=(desde, hasta)
    ).count()
    ejercido = Egreso.objects.filter(
        anulado=None, fecha__range=(desde, hasta)
    ).aggregate(total=Sum("monto", default=Decimal(0)))["total"]
    ejercido_ant = Egreso.objects.filter(
        anulado=None, fecha__range=(ant_desde, ant_hasta)
    ).aggregate(total=Sum("monto", default=Decimal(0)))["total"]
    return {
        "ordenes_autorizadas": autorizadas,
        "ejercido": _dinero(ejercido),
        "ejercido_anterior": _dinero(ejercido_ant),
    }


def _laboratorios(desde: date, hasta: date):
    from laboratorios.models import Prestamo

    hoy = timezone.localdate()
    abiertos = Prestamo.objects.filter(estado__in=Prestamo.ABIERTOS)
    return {
        "prestamos_periodo": Prestamo.objects.filter(
            fecha_prestamo__date__range=(desde, hasta)
        ).count(),
        "en_prestamo": abiertos.filter(estado=Prestamo.Estado.PRESTADO).count(),
        "vencidos": abiertos.filter(
            estado=Prestamo.Estado.PRESTADO, fecha_limite__lt=hoy
        ).count(),
        "incidencias": abiertos.filter(
            estado__in=(Prestamo.Estado.DANADO, Prestamo.Estado.EXTRAVIADO)
        ).count(),
    }


def _atencion(desde: date, hasta: date):
    from atencion.models import Caso

    periodo = Caso.objects.filter(creado__date__range=(desde, hasta))
    respondidos = periodo.filter(respondido__isnull=False).values_list(
        "creado", "respondido"
    )
    return {
        "recibidos": periodo.count(),
        "atendidos": periodo.filter(
            estado__in=(Caso.Estado.RESPONDIDA, Caso.Estado.CERRADA)
        ).count(),
        "abiertos": Caso.objects.filter(estado__in=Caso.ABIERTOS).count(),
        "dias_promedio_respuesta": _dias_promedio(respondidos),
    }


def _capacitacion(desde: date, hasta: date):
    from capacitacion.models import RegistroCapacitacion
    from capacitacion.serializers import DIAS_ALERTA

    hoy = timezone.localdate()
    periodo = RegistroCapacitacion.objects.filter(fecha__range=(desde, hasta))
    return {
        "registros_periodo": periodo.count(),
        "horas_periodo": periodo.aggregate(total=Sum("horas"))["total"] or 0,
        "vencidas": RegistroCapacitacion.objects.filter(vence__lt=hoy).count(),
        "por_vencer": RegistroCapacitacion.objects.filter(
            vence__gte=hoy, vence__lte=hoy + timedelta(days=DIAS_ALERTA)
        ).count(),
    }


def _extracurriculares(desde: date, hasta: date, ant_desde: date, ant_hasta: date):
    from extracurriculares.models import (
        ActividadAE,
        AsistenciaAE,
        InscripcionAE,
        LiberacionAE,
    )

    horas_periodo = AsistenciaAE.objects.filter(
        asistio=True,
        inscripcion__estado=InscripcionAE.Estado.ACTIVA,
        inscripcion__actividad__estado=ActividadAE.Estado.APROBADA,
        registrada_en__date__range=(desde, hasta),
    ).aggregate(total=Sum("horas_acreditadas", default=Decimal(0)))["total"]
    return {
        "actividades_aprobadas": ActividadAE.objects.filter(
            estado=ActividadAE.Estado.APROBADA
        ).count(),
        "actividades_pendientes": ActividadAE.objects.filter(
            estado=ActividadAE.Estado.PENDIENTE
        ).count(),
        "inscripciones_periodo": InscripcionAE.objects.filter(
            estado=InscripcionAE.Estado.ACTIVA,
            inscrita_en__date__range=(desde, hasta),
        ).count(),
        "horas_periodo": round(float(horas_periodo), 2),
        "liberaciones_periodo": LiberacionAE.objects.filter(
            liberada_en__date__range=(desde, hasta)
        ).count(),
        "liberaciones_anterior": LiberacionAE.objects.filter(
            liberada_en__date__range=(ant_desde, ant_hasta)
        ).count(),
    }


def _oficios(desde: date, hasta: date):
    from oficios.models import Acuerdo, Minuta, Oficio

    hoy = timezone.localdate()
    abiertos = Acuerdo.objects.filter(estado__in=Acuerdo.ABIERTOS)
    return {
        "oficios_periodo": Oficio.objects.filter(fecha__range=(desde, hasta))
        .exclude(estado__in=(Oficio.Estado.BORRADOR, Oficio.Estado.CANCELADO))
        .count(),
        "minutas_periodo": Minuta.objects.filter(fecha__range=(desde, hasta))
        .exclude(estado__in=(Minuta.Estado.CANCELADA, Minuta.Estado.CONVOCADA))
        .count(),
        "acuerdos_abiertos": abiertos.count(),
        "acuerdos_vencidos": abiertos.filter(fecha_limite__lt=hoy).count(),
    }


def _reservas(desde: date, hasta: date):
    from reservas.models import Reserva

    en_uso_qs = list(Reserva.objects.filter(estado=Reserva.Estado.EN_USO))
    return {
        "reservas_periodo": Reserva.objects.filter(fecha__range=(desde, hasta))
        .exclude(estado__in=(Reserva.Estado.RECHAZADA, Reserva.Estado.CANCELADA))
        .count(),
        "pendientes": Reserva.objects.filter(estado=Reserva.Estado.PENDIENTE).count(),
        "en_uso": len(en_uso_qs),
        "retrasadas": sum(1 for r in en_uso_qs if r.retrasada),
    }


def _contabilidad(desde: date, hasta: date):
    from contabilidad.services import reporte_contable

    datos = reporte_contable(desde, hasta)
    return {
        "ingresos_periodo": datos["ingresos_total"],
        "egresos_periodo": datos["egresos_total"],
        "resultado_neto": datos["resultado_neto"],
        "gastos_por_autorizar": datos["gastos_por_autorizar"],
        "sin_clasificar": datos["conceptos_sin_rubro"] + datos["ordenes_sin_rubro"],
    }


def _badges(desde: date, hasta: date, ant_desde: date, ant_hasta: date):
    from django.db.models import Q

    from badges.models import Credencial, Insignia

    ahora = timezone.now()
    return {
        "insignias_activas": Insignia.objects.filter(activa=True).count(),
        "emitidas_periodo": Credencial.objects.filter(
            emitida_en__date__range=(desde, hasta)
        ).count(),
        "emitidas_anterior": Credencial.objects.filter(
            emitida_en__date__range=(ant_desde, ant_hasta)
        ).count(),
        "vigentes_total": Credencial.objects.filter(revocada_en__isnull=True)
        .filter(Q(vence_en__isnull=True) | Q(vence_en__gte=ahora))
        .count(),
        "revocadas_periodo": Credencial.objects.filter(
            revocada_en__date__range=(desde, hasta)
        ).count(),
    }


def _cursos(desde: date, hasta: date, ant_desde: date, ant_hasta: date):
    from cursos.models import Curso, EntregaCurso, InscripcionCurso

    return {
        "cursos_publicados": Curso.objects.filter(activo=True, publicado=True).count(),
        "inscripciones_periodo": InscripcionCurso.objects.filter(
            inscrita_en__date__range=(desde, hasta)
        )
        .exclude(estado=InscripcionCurso.EstadoInscripcion.CANCELADA)
        .count(),
        "inscripciones_anterior": InscripcionCurso.objects.filter(
            inscrita_en__date__range=(ant_desde, ant_hasta)
        )
        .exclude(estado=InscripcionCurso.EstadoInscripcion.CANCELADA)
        .count(),
        "completadas_periodo": InscripcionCurso.objects.filter(
            completada_en__date__range=(desde, hasta)
        ).count(),
        "entregas_por_revisar": EntregaCurso.objects.filter(
            estado=EntregaCurso.EstadoEntrega.ENVIADA
        ).count(),
    }


def resumen_ejecutivo(desde: date, hasta: date) -> dict:
    """Reúne indicadores de módulos encendidos y los compara con el periodo previo."""
    dias = (hasta - desde).days + 1
    ant_hasta = desde - timedelta(days=1)
    ant_desde = ant_hasta - timedelta(days=dias - 1)
    activos = encendidos()
    secciones: dict = {}
    if "tramites" in activos:
        secciones["tramites"] = _tramites(desde, hasta, ant_desde, ant_hasta, activos)
    if "pagos" in activos:
        secciones["pagos"] = _pagos(desde, hasta, ant_desde, ant_hasta)
    if "mantenimiento" in activos:
        secciones["mantenimiento"] = _mantenimiento(desde, hasta, ant_desde, ant_hasta)
    if "compras" in activos:
        secciones["compras"] = _compras(desde, hasta, ant_desde, ant_hasta)
    if "laboratorios" in activos:
        secciones["laboratorios"] = _laboratorios(desde, hasta)
    if "atencion" in activos:
        secciones["atencion"] = _atencion(desde, hasta)
    if "capacitacion" in activos:
        secciones["capacitacion"] = _capacitacion(desde, hasta)
    if "extracurriculares" in activos:
        secciones["extracurriculares"] = _extracurriculares(
            desde, hasta, ant_desde, ant_hasta
        )
    if "oficios" in activos:
        secciones["oficios"] = _oficios(desde, hasta)
    if "reservas" in activos:
        secciones["reservas"] = _reservas(desde, hasta)
    if "contabilidad" in activos:
        secciones["contabilidad"] = _contabilidad(desde, hasta)
    if "badges" in activos:
        secciones["badges"] = _badges(desde, hasta, ant_desde, ant_hasta)
    if "cursos" in activos:
        secciones["cursos"] = _cursos(desde, hasta, ant_desde, ant_hasta)
    return {
        "desde": str(desde),
        "hasta": str(hasta),
        "anterior_desde": str(ant_desde),
        "anterior_hasta": str(ant_hasta),
        "secciones": secciones,
    }

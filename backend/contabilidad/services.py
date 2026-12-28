"""Lógica contable: gastos directos, conciliación de salidas, reportes y cierres."""

import calendar
from collections import defaultdict
from datetime import date
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.serializers import ValidationError

from compras.models import Egreso, Orden, Salida
from pagos.conciliacion import MANUAL_DIRECTO, siguiente_orden
from pagos.models import Concepto, Deposito, Pago

from .models import (
    CierreMensual,
    ClasificacionConcepto,
    ClasificacionOrden,
    GastoDirecto,
    Rubro,
)

CERO = Decimal("0.00")


def _dinero(valor: Decimal | None) -> str:
    return f"{(valor or CERO):.2f}"


def mes_cerrado(fecha: date) -> bool:
    """True si el mes calendario de ``fecha`` tiene un cierre vigente."""
    return CierreMensual.objects.filter(
        anio=fecha.year, mes=fecha.month, estado=CierreMensual.Estado.CERRADO
    ).exists()


def verificar_mes_abierto(fecha: date) -> None:
    """Bloquea capturas o cambios en un mes ya cerrado."""
    if mes_cerrado(fecha):
        raise ValidationError(
            {
                "fecha": [
                    f"El mes {fecha.year}-{fecha.month:02d} ya está cerrado "
                    "contablemente."
                ]
            }
        )


def _validar_rubro_egreso(rubro: Rubro) -> None:
    if rubro.tipo != Rubro.Tipo.EGRESO or not rubro.activo:
        raise ValidationError({"rubro": ["Elige un rubro de egreso activo."]})


@transaction.atomic
def crear_gasto(datos: dict, usuario) -> GastoDirecto:
    """Registra un gasto directo; comisiones bancarias o admin quedan autorizados."""
    _validar_rubro_egreso(datos["rubro"])
    verificar_mes_abierto(datos["fecha"])
    es_comision = datos.get("tipo") == GastoDirecto.Tipo.COMISION
    auto = es_comision or bool(usuario.is_staff)
    return GastoDirecto.objects.create(
        **{
            **datos,
            "estado": (
                GastoDirecto.Estado.AUTORIZADO
                if auto
                else GastoDirecto.Estado.PENDIENTE
            ),
            "creado_por": usuario,
            "autorizado_por": usuario if auto else None,
            "autorizado_en": timezone.now() if auto else None,
        }
    )


@transaction.atomic
def actualizar_gasto(gasto: GastoDirecto, datos: dict) -> GastoDirecto:
    """Permite editar datos de un gasto directo si su mes sigue abierto."""
    gasto = GastoDirecto.objects.select_for_update().get(pk=gasto.pk)
    if gasto.estado == GastoDirecto.Estado.ANULADO:
        raise ValidationError({"detail": "Un gasto anulado no se puede editar."})
    verificar_mes_abierto(gasto.fecha)
    if "fecha" in datos:
        verificar_mes_abierto(datos["fecha"])
    if "rubro" in datos:
        _validar_rubro_egreso(datos["rubro"])
    if gasto.salida_id and "monto" in datos and datos["monto"] != gasto.monto:
        raise ValidationError(
            {"monto": ["Desconcilia la salida del banco antes de cambiar el monto."]}
        )
    for campo, valor in datos.items():
        setattr(gasto, campo, valor)
    gasto.save()
    return gasto


@transaction.atomic
def autorizar_gasto(gasto: GastoDirecto, usuario) -> GastoDirecto:
    """Autoriza un gasto pendiente respetando la separación de funciones."""
    gasto = GastoDirecto.objects.select_for_update().get(pk=gasto.pk)
    if gasto.estado != GastoDirecto.Estado.PENDIENTE:
        raise ValidationError({"detail": "Solo se autorizan gastos pendientes."})
    verificar_mes_abierto(gasto.fecha)
    if not usuario.is_staff and gasto.creado_por_id == usuario.pk:
        raise PermissionDenied("No puedes autorizar un gasto que tú mismo registraste.")
    gasto.estado = GastoDirecto.Estado.AUTORIZADO
    gasto.autorizado_por = usuario
    gasto.autorizado_en = timezone.now()
    gasto.save(update_fields=["estado", "autorizado_por", "autorizado_en"])
    return gasto


@transaction.atomic
def anular_gasto(gasto: GastoDirecto, usuario, motivo: str) -> GastoDirecto:
    """Anula el gasto con motivo y libera la salida bancaria si estaba ligada."""
    gasto = GastoDirecto.objects.select_for_update().get(pk=gasto.pk)
    if gasto.estado == GastoDirecto.Estado.ANULADO:
        raise ValidationError({"detail": "Este gasto ya estaba anulado."})
    verificar_mes_abierto(gasto.fecha)
    salida_id = gasto.salida_id
    if salida_id:
        gasto.salida = None
    gasto.estado = GastoDirecto.Estado.ANULADO
    gasto.motivo_anulacion = motivo
    gasto.anulado_por = usuario
    gasto.anulado_en = timezone.now()
    gasto.save(
        update_fields=[
            "salida",
            "estado",
            "motivo_anulacion",
            "anulado_por",
            "anulado_en",
        ]
    )
    if salida_id:
        _soltar_salida(salida_id)
    return gasto


def _soltar_salida(salida_id: int) -> None:
    """Borra salidas creadas manualmente en directo; libera las del banco."""
    borradas, _ = Salida.objects.filter(pk=salida_id, archivo=MANUAL_DIRECTO).delete()
    if not borradas:
        Salida.objects.filter(pk=salida_id).update(conciliado=None, conciliado_por=None)


@transaction.atomic
def conciliar_con_salida(gasto: GastoDirecto, salida_id: int, usuario) -> GastoDirecto:
    """Liga un gasto directo autorizado con una salida libre del banco."""
    gasto = GastoDirecto.objects.select_for_update().get(pk=gasto.pk)
    try:
        salida = Salida.objects.select_for_update().get(pk=salida_id)
    except Salida.DoesNotExist as err:
        raise ValidationError(
            {"salida": ["No se encontró esa salida bancaria."]}
        ) from err
    if gasto.estado != GastoDirecto.Estado.AUTORIZADO:
        raise ValidationError(
            {"detail": "Solo se concilian gastos directos ya autorizados."}
        )
    if gasto.salida_id is not None:
        raise ValidationError({"detail": "Este gasto ya está ligado a una salida."})
    if salida.conciliado is not None or salida.devuelve_id is not None:
        raise ValidationError({"detail": "Esa salida bancaria ya fue conciliada."})
    if salida.monto != gasto.monto:
        raise ValidationError(
            {"salida": [f"La salida es por ${salida.monto:.2f}: no coincide el monto."]}
        )
    if salida.fecha < gasto.fecha:
        raise ValidationError(
            {
                "salida": [
                    "La salida del banco no puede ser anterior a la fecha del gasto."
                ]
            }
        )
    verificar_mes_abierto(gasto.fecha)
    gasto.salida = salida
    gasto.save(update_fields=["salida"])
    salida.conciliado = timezone.now()
    salida.conciliado_por = usuario
    salida.save(update_fields=["conciliado", "conciliado_por"])
    return gasto


@transaction.atomic
def conciliar_manual(
    gasto: GastoDirecto,
    *,
    fecha: date | None,
    descripcion: str,
    usuario,
) -> GastoDirecto:
    """Concilia manualmente un gasto directo autorizado sin subir archivo del banco."""
    gasto = GastoDirecto.objects.select_for_update().get(pk=gasto.pk)
    if gasto.estado != GastoDirecto.Estado.AUTORIZADO:
        raise ValidationError(
            {"detail": "Solo se concilian gastos directos ya autorizados."}
        )
    if gasto.salida_id is not None:
        raise ValidationError({"detail": "Este gasto ya está ligado a una salida."})
    dia = fecha or gasto.fecha
    if dia < gasto.fecha:
        raise ValidationError(
            {
                "fecha": [
                    "La fecha del banco no puede ser anterior a la fecha del gasto."
                ]
            }
        )
    if dia > timezone.localdate():
        raise ValidationError({"fecha": ["La fecha no puede ser futura."]})
    verificar_mes_abierto(gasto.fecha)
    if (dia.year, dia.month) != (gasto.fecha.year, gasto.fecha.month):
        verificar_mes_abierto(dia)
    texto = (descripcion or "").strip() or (
        f"Conciliación manual · {gasto.folio} {gasto.beneficiario}"
    )
    salida = Salida.objects.create(
        fecha=dia,
        monto=gasto.monto,
        descripcion=texto[:500],
        orden=siguiente_orden(Salida, dia, gasto.monto),
        archivo=MANUAL_DIRECTO,
        subido_por=usuario,
        conciliado=timezone.now(),
        conciliado_por=usuario,
    )
    gasto.salida = salida
    gasto.save(update_fields=["salida"])
    return gasto


@transaction.atomic
def desconciliar_salida(gasto: GastoDirecto) -> GastoDirecto:
    """Desliga el gasto de la salida bancaria (borra si era manual directa)."""
    gasto = GastoDirecto.objects.select_for_update().get(pk=gasto.pk)
    salida_id = gasto.salida_id
    if not salida_id:
        raise ValidationError({"detail": "Este gasto no está ligado a una salida."})
    verificar_mes_abierto(gasto.fecha)
    gasto.salida = None
    gasto.save(update_fields=["salida"])
    _soltar_salida(salida_id)
    return gasto


def _sin_clasificar_conteos() -> tuple[int, int]:
    conceptos_sin = Concepto.objects.filter(
        activo=True, clasificacion_contable__isnull=True
    ).count()
    ordenes_sin = (
        Orden.objects.filter(cancelada=None, clasificacion_contable__isnull=True)
        .filter(autorizada__isnull=False)
        .count()
    )
    return conceptos_sin, ordenes_sin


def reporte_contable(desde: date, hasta: date) -> dict:
    """Estado de ingresos, egresos por rubro y centro de costo, y flujo bancario."""
    rubros_concepto = dict(
        ClasificacionConcepto.objects.select_related("rubro").values_list(
            "concepto_id", "rubro__codigo"
        )
    )
    mapa_rubros = {r.codigo: r for r in Rubro.objects.all()}

    por_rubro_ing: dict[tuple[str, str], Decimal] = defaultdict(lambda: CERO)
    por_rubro_egr: dict[tuple[str, str], Decimal] = defaultdict(lambda: CERO)
    por_centro: dict[tuple[str, str], Decimal] = defaultdict(lambda: CERO)
    por_mes: dict[str, dict[str, Decimal]] = defaultdict(
        lambda: {"ingresos": CERO, "egresos": CERO}
    )

    ingresos_total = CERO
    pagos = (
        Pago.objects.filter(anulado=None)
        .annotate(dia=Coalesce("deposito__fecha", "fecha"))
        .filter(dia__range=(desde, hasta))
        .select_related("ficha", "deposito")
        .prefetch_related("ficha__renglones__concepto")
    )
    for pago in pagos:
        diferencia = pago.monto - pago.ficha.monto
        mes_clave = pago.dia.strftime("%Y-%m")
        for r in pago.ficha.renglones.all():
            monto_r = r.importe + diferencia
            diferencia = CERO
            codigo = rubros_concepto.get(r.concepto_id, "")
            rubro = mapa_rubros.get(codigo)
            clave = (rubro.codigo, rubro.nombre) if rubro else ("SIN", "Sin clasificar")
            por_rubro_ing[clave] += monto_r
            por_mes[mes_clave]["ingresos"] += monto_r
            ingresos_total += monto_r

    otros_dep = (
        Deposito.objects.filter(pago=None, fecha__range=(desde, hasta))
        .exclude(conciliado=None)
        .exclude(apartado=Deposito.Apartado.POR_DEVOLVER)
    )
    for dep in otros_dep:
        por_rubro_ing[("OTROS", "Otros ingresos sin ficha")] += dep.monto
        por_mes[dep.fecha.strftime("%Y-%m")]["ingresos"] += dep.monto
        ingresos_total += dep.monto

    clasif_ordenes = {
        c.orden_id: c
        for c in ClasificacionOrden.objects.select_related("rubro", "centro")
    }
    egresos_compras = CERO
    egresos = (
        Egreso.objects.filter(anulado=None)
        .annotate(dia=Coalesce("salida__fecha", "fecha"))
        .filter(dia__range=(desde, hasta))
        .select_related("orden", "salida")
    )
    for egr in egresos:
        clasif = clasif_ordenes.get(egr.orden_id)
        clave_r = (
            (clasif.rubro.codigo, clasif.rubro.nombre)
            if clasif
            else ("SIN", "Compras sin clasificar")
        )
        clave_c = (
            (clasif.centro.clave, clasif.centro.nombre)
            if clasif and clasif.centro
            else ("SIN", "Sin centro de costo")
        )
        por_rubro_egr[clave_r] += egr.monto
        por_centro[clave_c] += egr.monto
        por_mes[egr.dia.strftime("%Y-%m")]["egresos"] += egr.monto
        egresos_compras += egr.monto

    egresos_directos = CERO
    directos = (
        GastoDirecto.objects.sin_comprobante()
        .filter(estado=GastoDirecto.Estado.AUTORIZADO)
        .annotate(dia=Coalesce("salida__fecha", "fecha"))
        .filter(dia__range=(desde, hasta))
        .select_related("rubro", "centro", "salida")
    )
    for gd in directos:
        clave_r = (gd.rubro.codigo, gd.rubro.nombre)
        clave_c = (
            (gd.centro.clave, gd.centro.nombre)
            if gd.centro
            else ("SIN", "Sin centro de costo")
        )
        por_rubro_egr[clave_r] += gd.monto
        por_centro[clave_c] += gd.monto
        por_mes[gd.dia.strftime("%Y-%m")]["egresos"] += gd.monto
        egresos_directos += gd.monto

    dep_qs = Deposito.objects.filter(fecha__range=(desde, hasta))
    sal_qs = Salida.objects.filter(fecha__range=(desde, hasta))
    ingresos_banco = dep_qs.aggregate(total=Sum("monto", default=CERO))["total"]
    egresos_banco = sal_qs.aggregate(total=Sum("monto", default=CERO))["total"]
    dep_pend = dep_qs.filter(conciliado=None).count()
    sal_pend = sal_qs.filter(conciliado=None).count()

    conceptos_sin, ordenes_sin = _sin_clasificar_conteos()
    egresos_total = egresos_compras + egresos_directos
    return {
        "desde": desde.isoformat(),
        "hasta": hasta.isoformat(),
        "ingresos_total": _dinero(ingresos_total),
        "egresos_compras": _dinero(egresos_compras),
        "egresos_directos": _dinero(egresos_directos),
        "egresos_total": _dinero(egresos_total),
        "resultado_neto": _dinero(ingresos_total - egresos_total),
        "ingresos_banco": _dinero(ingresos_banco),
        "egresos_banco": _dinero(egresos_banco),
        "depositos_por_conciliar": dep_pend,
        "salidas_por_conciliar": sal_pend,
        "por_rubro_ingreso": [
            {"codigo": c, "nombre": n, "total": _dinero(t)}
            for (c, n), t in sorted(por_rubro_ing.items(), key=lambda x: -x[1])
        ],
        "por_rubro_egreso": [
            {"codigo": c, "nombre": n, "total": _dinero(t)}
            for (c, n), t in sorted(por_rubro_egr.items(), key=lambda x: -x[1])
        ],
        "por_centro": [
            {"clave": c, "nombre": n, "total": _dinero(t)}
            for (c, n), t in sorted(por_centro.items(), key=lambda x: -x[1])
        ],
        "por_mes": [
            {
                "mes": mes,
                "ingresos": _dinero(vals["ingresos"]),
                "egresos": _dinero(vals["egresos"]),
                "neto": _dinero(vals["ingresos"] - vals["egresos"]),
            }
            for mes, vals in sorted(por_mes.items())
        ],
        "gastos_por_autorizar": GastoDirecto.objects.filter(
            estado=GastoDirecto.Estado.PENDIENTE
        ).count(),
        "conceptos_sin_rubro": conceptos_sin,
        "ordenes_sin_rubro": ordenes_sin,
    }


@transaction.atomic
def cerrar_mes(anio: int, mes: int, usuario, notas: str = "") -> CierreMensual:
    """Guarda la instantánea del mes y bloquea nuevas modificaciones en él."""
    existente = (
        CierreMensual.objects.select_for_update().filter(anio=anio, mes=mes).first()
    )
    if existente and existente.estado == CierreMensual.Estado.CERRADO:
        raise ValidationError({"detail": f"El mes {anio}-{mes:02d} ya está cerrado."})
    ultimo_dia = calendar.monthrange(anio, mes)[1]
    datos = reporte_contable(date(anio, mes, 1), date(anio, mes, ultimo_dia))
    campos = {
        "estado": CierreMensual.Estado.CERRADO,
        "ingresos_registrados": Decimal(datos["ingresos_total"]),
        "egresos_compras": Decimal(datos["egresos_compras"]),
        "egresos_directos": Decimal(datos["egresos_directos"]),
        "resultado_neto": Decimal(datos["resultado_neto"]),
        "ingresos_banco": Decimal(datos["ingresos_banco"]),
        "egresos_banco": Decimal(datos["egresos_banco"]),
        "pendientes_conciliar": (
            datos["depositos_por_conciliar"] + datos["salidas_por_conciliar"]
        ),
        "notas": notas,
        "cerrado_por": usuario,
        "cerrado_en": timezone.now(),
        "reabierto_por": None,
        "reabierto_en": None,
        "motivo_reapertura": "",
    }
    if existente:
        for k, v in campos.items():
            setattr(existente, k, v)
        existente.save()
        return existente
    return CierreMensual.objects.create(anio=anio, mes=mes, **campos)


@transaction.atomic
def reabrir_mes(cierre: CierreMensual, usuario, motivo: str) -> CierreMensual:
    """Reabre un mes cerrado dejando el motivo y quién lo autorizó."""
    cierre = CierreMensual.objects.select_for_update().get(pk=cierre.pk)
    if cierre.estado != CierreMensual.Estado.CERRADO:
        raise ValidationError({"detail": "Este mes no está cerrado."})
    cierre.estado = CierreMensual.Estado.REABIERTO
    cierre.reabierto_por = usuario
    cierre.reabierto_en = timezone.now()
    cierre.motivo_reapertura = motivo
    cierre.save(
        update_fields=["estado", "reabierto_por", "reabierto_en", "motivo_reapertura"]
    )
    return cierre


def resumen_modulo() -> dict:
    """Indicadores del mes en curso para Inicio y cabecera."""
    hoy = timezone.localdate()
    inicio = hoy.replace(day=1)
    datos = reporte_contable(inicio, hoy)
    return {
        "mes": hoy.strftime("%Y-%m"),
        "ingresos_mes": datos["ingresos_total"],
        "egresos_mes": datos["egresos_total"],
        "resultado_mes": datos["resultado_neto"],
        "gastos_por_autorizar": datos["gastos_por_autorizar"],
        "sin_clasificar": datos["conceptos_sin_rubro"] + datos["ordenes_sin_rubro"],
        "salidas_por_conciliar": Salida.objects.filter(conciliado=None).count(),
    }

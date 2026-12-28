"""Servicios de foliación atómica y resumen del módulo Oficios y minutas."""

from django.db import connection, transaction
from django.utils import timezone

from .models import Acuerdo, Minuta, Oficio, SerieOficio


@transaction.atomic
def crear_oficio(datos: dict, usuario) -> Oficio:
    """Asigna el siguiente folio anual de la serie sin colisiones."""
    serie = SerieOficio.objects.select_for_update().get(pk=datos["serie"].pk)
    fecha = datos.get("fecha") or timezone.localdate()
    anio = fecha.year
    ultimo = (
        Oficio.objects.filter(serie=serie, anio=anio)
        .order_by("-consecutivo")
        .values_list("consecutivo", flat=True)
        .first()
    )
    consecutivo = (ultimo or 0) + 1
    folio = f"{serie.prefijo}/{consecutivo:04d}/{anio}"
    firmante = datos.get("firmante")
    firmante_cargo = datos.get("firmante_cargo", "")
    firmante_nombre = datos.get("firmante_nombre", "")
    if firmante:
        firmante_cargo = firmante_cargo or firmante.cargo
        firmante_nombre = firmante_nombre or firmante.nombre
    return Oficio.objects.create(
        **{
            **datos,
            "serie": serie,
            "anio": anio,
            "consecutivo": consecutivo,
            "folio": folio,
            "fecha": fecha,
            "firmante_cargo": firmante_cargo,
            "firmante_nombre": firmante_nombre,
            "creado_por": usuario,
        }
    )


@transaction.atomic
def crear_minuta(datos: dict, usuario) -> Minuta:
    """Asigna el siguiente folio anual ``MIN-XXXX/YYYY``."""
    fecha = datos.get("fecha") or timezone.localdate()
    anio = fecha.year
    # Quien llega al mismo tiempo espera: dos minutas nunca llevan el mismo folio.
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [f"MIN-{anio}"])
    ultimo = Minuta.objects.filter(anio=anio).order_by("-consecutivo").first()
    consecutivo = (ultimo.consecutivo if ultimo else 0) + 1
    folio = f"MIN-{consecutivo:04d}/{anio}"
    return Minuta.objects.create(
        **{
            **datos,
            "anio": anio,
            "consecutivo": consecutivo,
            "folio": folio,
            "fecha": fecha,
            "creada_por": usuario,
        }
    )


def resumen_modulo(usuario) -> dict:
    """Indicadores rápidos para pantallas del módulo e Inicio."""
    hoy = timezone.localdate()
    anio = hoy.year
    abiertos = Acuerdo.objects.filter(estado__in=Acuerdo.ABIERTOS)
    mios = abiertos.filter(responsable=usuario)
    return {
        "anio": anio,
        "oficios_anio": Oficio.objects.filter(anio=anio)
        .exclude(estado=Oficio.Estado.CANCELADO)
        .count(),
        "oficios_pendientes_respuesta": Oficio.objects.filter(
            estado__in=(Oficio.Estado.EMITIDO, Oficio.Estado.ENVIADO),
            fecha_limite__isnull=False,
        ).count(),
        "minutas_anio": Minuta.objects.filter(anio=anio)
        .exclude(estado=Minuta.Estado.CANCELADA)
        .count(),
        "acuerdos_pendientes": abiertos.count(),
        "acuerdos_vencidos": abiertos.filter(fecha_limite__lt=hoy).count(),
        "mis_acuerdos_pendientes": mios.count(),
        "mis_acuerdos_vencidos": mios.filter(fecha_limite__lt=hoy).count(),
    }

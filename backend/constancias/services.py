"""Reglas de negocio: emisión y cancelación de documentos."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from django.db import transaction
from django.utils import timezone

from . import firma
from .models import Alumno, Carrera, Documento


def _fecha_de_expedicion(dia: date | None) -> datetime:
    """Fecha del documento: hoy, o el día elegido (con la hora actual)."""
    ahora = timezone.now()
    if dia is None:
        return ahora
    hora = timezone.localtime(ahora).time()
    return timezone.make_aware(datetime.combine(dia, hora))


@transaction.atomic
def emitir_documento(
    *,
    usuario,
    tipo,
    datos_alumno: dict[str, Any],
    campos: dict[str, str] | None = None,
    fecha: date | None = None,
    **pago,
) -> Documento:
    """Crea o actualiza al alumno, emite el documento y lo firma.

    ``campos`` son los valores ya validados de los campos propios del tipo.
    ``fecha`` es el día de expedición (si falta, hoy). ``pago`` acepta
    ``estado_pago``, ``monto``, ``recibo`` y ``observaciones``.
    """
    carrera = Carrera.objects.get(nombre=datos_alumno["carrera"])
    alumno, _ = Alumno.objects.update_or_create(
        matricula=datos_alumno["matricula"].strip(),
        defaults={
            "nombre": datos_alumno["nombre"].strip().upper(),
            "carrera": carrera.nombre,
        },
    )
    datos = {
        "nombre": alumno.nombre,
        "matricula": alumno.matricula,
        "carrera": alumno.carrera,
        "duracion": str(carrera.duracion_semestres),
        **(campos or {}),
    }
    if pago.get("estado_pago") == Documento.Pago.BECA:
        pago["monto"] = 0

    documento = Documento(
        folio=Documento.siguiente_folio(),
        tipo=tipo,
        alumno=alumno,
        emitido_por=usuario,
        fecha=_fecha_de_expedicion(fecha),
        datos=datos,
        **pago,
    )
    firma.firmar(documento)
    documento.save()
    return documento


def cancelar_documento(documento: Documento, motivo: str) -> Documento:
    """Marca el documento como cancelado y lo deja pendiente de sincronizar."""
    documento.cancelado = True
    documento.motivo_cancelacion = motivo[:200]
    documento.sincronizado = None
    documento.save(update_fields=["cancelado", "motivo_cancelacion", "sincronizado"])
    return documento


def nombre_parcial(nombre: str) -> str:
    """Oculta parte del nombre para exposición pública: ``JUAN`` -> ``J***``."""
    return " ".join(p[0] + "*" * (len(p) - 1) for p in nombre.split())

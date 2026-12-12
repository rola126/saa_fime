"""Reglas de negocio: emisión y cancelación de documentos."""

from __future__ import annotations

from typing import Any

from django.db import transaction

from . import firma
from .models import Alumno, Documento


@transaction.atomic
def emitir_documento(
    *, usuario, tipo, datos_alumno: dict[str, Any], **pago
) -> Documento:
    """Crea (o actualiza) al alumno, emite el documento y lo firma.

    ``pago`` acepta ``estado_pago``, ``monto``, ``recibo``, ``observaciones`` y
    ``periodo``.
    """
    matricula = datos_alumno["matricula"].strip()
    alumno, _ = Alumno.objects.update_or_create(
        matricula=matricula,
        defaults={
            "nombre": datos_alumno["nombre"].strip().upper(),
            "carrera": datos_alumno["carrera"].strip(),
            "semestre": datos_alumno.get("semestre", ""),
            "promedio": datos_alumno.get("promedio"),
        },
    )
    if pago.get("estado_pago") == Documento.Pago.BECA:
        pago["monto"] = 0

    documento = Documento(
        folio=Documento.siguiente_folio(),
        tipo=tipo,
        alumno=alumno,
        emitido_por=usuario,
        datos={
            "nombre": alumno.nombre,
            "matricula": alumno.matricula,
            "carrera": alumno.carrera,
            "semestre": alumno.semestre,
            "promedio": str(alumno.promedio or ""),
        },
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

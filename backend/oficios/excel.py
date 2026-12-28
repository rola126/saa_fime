"""Exportación a Excel de oficios y acuerdos."""

import io

from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from constancias.reportes import _agregar, _encabezado


def _responder(libro: Workbook, nombre: str) -> HttpResponse:
    salida = io.BytesIO()
    libro.save(salida)
    respuesta = HttpResponse(
        salida.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    respuesta["Cache-Control"] = "private, no-store"
    return respuesta


def _ajustar(hoja, columnas: tuple[str, ...]) -> None:
    for idx in range(1, len(columnas) + 1):
        hoja.column_dimensions[get_column_letter(idx)].width = 24
    hoja.freeze_panes = "A2"


def oficios_en_excel(oficios) -> HttpResponse:
    """Exporta la correspondencia filtrada a ``.xlsx``."""
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Oficios"
    columnas = (
        "Folio",
        "Serie",
        "Tipo",
        "Fecha",
        "Folio externo",
        "Destinatario",
        "Dependencia",
        "Asunto",
        "Firmantes",
        "Estado",
        "Fecha límite",
        "Fecha envío",
    )
    _encabezado(hoja, 1, columnas)
    for of in oficios:
        firmantes_qs = list(of.firmantes.all())
        resumen_firmas = (
            ", ".join(f.nombre for f in firmantes_qs if f.nombre)
            if firmantes_qs
            else of.firmante_nombre
        )
        _agregar(
            hoja,
            (
                of.folio or "Borrador",
                of.serie.prefijo,
                of.get_tipo_display(),
                of.fecha,
                of.folio_externo,
                of.destinatario,
                of.dependencia,
                of.asunto,
                resumen_firmas,
                of.get_estado_display(),
                of.fecha_limite or "",
                of.fecha_envio or "",
            ),
        )
    _ajustar(hoja, columnas)
    return _responder(libro, f"oficios-{timezone.localdate()}.xlsx")


def acuerdos_en_excel(acuerdos) -> HttpResponse:
    """Exporta los acuerdos filtrados a ``.xlsx``."""
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Acuerdos"
    columnas = (
        "Minuta",
        "Título de la junta",
        "Acuerdo",
        "Responsable",
        "Fecha límite",
        "Estado",
        "Vencido",
        "Nota de avance",
    )
    _encabezado(hoja, 1, columnas)
    for ac in acuerdos:
        resp = ac.responsable_nombre or (
            ac.responsable.get_full_name() or ac.responsable.username
            if ac.responsable
            else ""
        )
        _agregar(
            hoja,
            (
                ac.minuta.folio,
                ac.minuta.titulo,
                ac.descripcion,
                resp,
                ac.fecha_limite or "",
                ac.get_estado_display(),
                "Sí" if ac.vencido else "",
                ac.nota_avance,
            ),
        )
    _ajustar(hoja, columnas)
    return _responder(libro, f"acuerdos-{timezone.localdate()}.xlsx")

"""Exportación a Excel de las reservas filtradas."""

import io

from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from constancias.reportes import _agregar, _encabezado


def reservas_en_excel(reservas) -> HttpResponse:
    """Exporta las reservas filtradas a ``.xlsx`` sin caché."""
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Reservas"
    columnas = (
        "Folio",
        "Recurso",
        "Tipo",
        "Ubicación",
        "Fecha",
        "Inicio",
        "Fin",
        "Solicitante",
        "Área",
        "Motivo",
        "Asistentes",
        "Estado",
        "Entregado",
        "Devuelto",
        "Nota devolución",
    )
    _encabezado(hoja, 1, columnas)
    for r in reservas:
        entregado = (
            timezone.localtime(r.entregada_en).strftime("%d/%m/%Y %H:%M")
            if r.entregada_en
            else ""
        )
        devuelto = (
            timezone.localtime(r.devuelta_en).strftime("%d/%m/%Y %H:%M")
            if r.devuelta_en
            else ""
        )
        _agregar(
            hoja,
            (
                r.folio,
                r.recurso.nombre,
                r.recurso.get_tipo_display(),
                r.recurso.ubicacion,
                r.fecha,
                r.hora_inicio.strftime("%H:%M"),
                r.hora_fin.strftime("%H:%M"),
                r.quien,
                r.area,
                r.motivo,
                r.asistentes if r.asistentes is not None else "",
                r.get_estado_display(),
                entregado,
                devuelto,
                r.nota_devolucion,
            ),
        )
    for idx in range(1, len(columnas) + 1):
        hoja.column_dimensions[get_column_letter(idx)].width = 22
    hoja.freeze_panes = "A2"
    salida = io.BytesIO()
    libro.save(salida)
    respuesta = HttpResponse(
        salida.getvalue(),
        content_type=(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
    )
    respuesta["Content-Disposition"] = (
        f'attachment; filename="reservas-{timezone.localdate()}.xlsx"'
    )
    respuesta["Cache-Control"] = "private, no-store"
    return respuesta

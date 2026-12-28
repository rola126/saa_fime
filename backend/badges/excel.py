"""Exportación a Excel de las credenciales emitidas."""

import io

from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from constancias.reportes import _agregar, _encabezado


def exportar_credenciales_excel(credenciales) -> HttpResponse:
    """Genera un archivo ``.xlsx`` con las credenciales filtradas."""
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Insignias emitidas"

    columnas = (
        "Folio",
        "Código",
        "Insignia",
        "Tipo",
        "Receptor",
        "Tipo receptor",
        "Matrícula / Expediente",
        "Correo",
        "Estado",
        "Emitida",
        "Vigencia",
        "Revocada",
        "Motivo revocación",
        "Emitida por",
    )
    _encabezado(hoja, 1, columnas)

    for cred in credenciales:
        identificador = ""
        if cred.alumno_id:
            identificador = cred.alumno.matricula
        elif cred.empleado_id:
            identificador = cred.empleado.expediente
        _agregar(
            hoja,
            (
                cred.folio,
                cred.codigo_formateado,
                cred.insignia.nombre,
                cred.insignia.get_tipo_display(),
                cred.receptor_nombre,
                cred.tipo_receptor.capitalize(),
                identificador,
                cred.receptor_correo,
                cred.estado.capitalize(),
                timezone.localdate(cred.emitida_en),
                timezone.localdate(cred.vence_en) if cred.vence_en else "Permanente",
                timezone.localdate(cred.revocada_en) if cred.revocada_en else "",
                cred.motivo_revocacion,
                cred.emitida_por.get_full_name() or cred.emitida_por.username,
            ),
        )

    for i in range(1, len(columnas) + 1):
        hoja.column_dimensions[get_column_letter(i)].width = 20

    buf = io.BytesIO()
    libro.save(buf)
    buf.seek(0)
    respuesta = HttpResponse(
        buf.getvalue(),
        content_type=(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
    )
    respuesta["Content-Disposition"] = 'attachment; filename="badges-emitidas.xlsx"'
    respuesta["Cache-Control"] = "private, no-store"
    respuesta["X-Content-Type-Options"] = "nosniff"
    return respuesta

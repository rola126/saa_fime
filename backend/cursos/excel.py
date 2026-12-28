"""Exportación a Excel de inscripciones a cursos y diplomados."""

import io

from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from constancias.reportes import _agregar, _encabezado

from .models import EntregaCurso
from .services import calcular_progreso


def exportar_inscripciones_excel(inscripciones) -> HttpResponse:
    """Genera un archivo ``.xlsx`` con las inscripciones filtradas."""
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Inscritos en cursos"

    columnas = (
        "Folio",
        "Código constancia",
        "Curso",
        "Tipo",
        "Modalidad",
        "Participante",
        "Origen",
        "Matrícula",
        "Correo",
        "Estado",
        "Referencia ficha",
        "Avance %",
        "Proyecto",
        "Asistencia %",
        "Calificación final",
        "Inscrita",
        "Completada",
        "Insignia OBv3",
    )
    _encabezado(hoja, 1, columnas)

    etiquetas_proyecto = dict(EntregaCurso.EstadoEntrega.choices)
    for ins in inscripciones:
        prog = calcular_progreso(ins)
        estado_proy = prog["proyecto_estado"]
        proyecto_txt = (
            etiquetas_proyecto.get(estado_proy, estado_proy)
            if estado_proy
            else ("Sin entregar" if ins.curso.requiere_proyecto else "No aplica")
        )
        _agregar(
            hoja,
            (
                ins.folio,
                ins.codigo_formateado,
                ins.curso.titulo,
                ins.curso.get_tipo_display(),
                ins.curso.get_modalidad_display(),
                ins.participante_nombre,
                "Alumno" if ins.alumno_id else "Externo",
                ins.alumno.matricula if ins.alumno_id else "",
                ins.participante_correo,
                ins.get_estado_display(),
                ins.ficha.referencia if ins.ficha_id else "",
                prog["porcentaje_lecciones"],
                proyecto_txt,
                ins.asistencia_pct,
                float(ins.calificacion_final)
                if ins.calificacion_final is not None
                else "",
                timezone.localdate(ins.inscrita_en),
                timezone.localdate(ins.completada_en) if ins.completada_en else "",
                ins.credencial_badge.codigo_formateado
                if ins.credencial_badge_id
                else "",
            ),
        )

    for numero in range(1, len(columnas) + 1):
        hoja.column_dimensions[get_column_letter(numero)].width = 22
    hoja.freeze_panes = "A2"

    buf = io.BytesIO()
    libro.save(buf)
    resp = HttpResponse(
        buf.getvalue(),
        content_type=(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
    )
    resp["Content-Disposition"] = 'attachment; filename="inscripciones-cursos.xlsx"'
    resp["Cache-Control"] = "private, no-store"
    resp["X-Content-Type-Options"] = "nosniff"
    return resp

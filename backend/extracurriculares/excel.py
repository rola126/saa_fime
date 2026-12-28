"""Reportes de extracurriculares en Excel (avance y rezago)."""

import io

from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from constancias.reportes import _agregar, _encabezado


def _respuesta_excel(libro: Workbook, nombre: str) -> HttpResponse:
    salida = io.BytesIO()
    libro.save(salida)
    respuesta = HttpResponse(
        salida.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    respuesta["Cache-Control"] = "private, no-store"
    return respuesta


def _ajustar_columnas(hoja, columnas: tuple[str, ...]) -> None:
    for idx in range(1, len(columnas) + 1):
        hoja.column_dimensions[get_column_letter(idx)].width = 22
    hoja.freeze_panes = "A2"


def avance_en_excel(datos: dict) -> HttpResponse:
    """Exporta resumen por carrera, por área y detalle por alumno."""
    libro = Workbook()
    hoja_car = libro.active
    hoja_car.title = "Por carrera"
    cols_car = (
        "Carrera",
        "Alumnos",
        "Con horas",
        "Horas válidas",
        "Horas perdidas",
        "Promedio h/alumno",
        "Liberaciones AE",
        "Completos (AE6)",
        "Listos para liberar",
    )
    _encabezado(hoja_car, 1, cols_car)
    for fila in datos["resumen_por_carrera"]:
        _agregar(
            hoja_car,
            (
                fila["carrera"],
                fila["alumnos"],
                fila["con_horas"],
                fila["horas_validas"],
                fila["horas_perdidas"],
                fila["promedio_horas"],
                fila["liberaciones"],
                fila["completos"],
                fila["listos_liberar"],
            ),
        )
    _ajustar_columnas(hoja_car, cols_car)

    hoja_area = libro.create_sheet("Por área")
    cols_area = ("Área", "Tope (h)", "Horas válidas", "Horas perdidas", "Cubiertos")
    _encabezado(hoja_area, 1, cols_area)
    for fila in datos["resumen_por_area"]:
        _agregar(
            hoja_area,
            (
                fila["nombre"],
                fila["tope_horas"],
                fila["horas_validas"],
                fila["horas_perdidas"],
                fila["alumnos_cubiertos"],
            ),
        )
    _ajustar_columnas(hoja_area, cols_area)

    hoja_al = libro.create_sheet("Alumnos")
    cols_al = (
        "Matrícula",
        "Nombre",
        "Carrera",
        "Semestre",
        "Estado",
        "Horas válidas",
        "Horas perdidas",
        "AE liberadas",
        "Liberables ahora",
    )
    _encabezado(hoja_al, 1, cols_al)
    for fila in datos["alumnos"]:
        _agregar(
            hoja_al,
            (
                fila["matricula"],
                fila["nombre"],
                fila["carrera"],
                fila["semestre"] or "",
                fila["estado"],
                fila["horas_validas_totales"],
                fila["horas_perdidas_totales"],
                fila["niveles_liberados"],
                fila["liberables_ahora"],
            ),
        )
    _ajustar_columnas(hoja_al, cols_al)

    nombre = f"ae-avance-{datos['periodo']}-{timezone.localdate()}.xlsx"
    return _respuesta_excel(libro, nombre)


def rezago_en_excel(datos: dict) -> HttpResponse:
    """Exporta alumnos activos en rezago de actividades extracurriculares."""
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Rezago"
    columnas = (
        "Matrícula",
        "Nombre",
        "Carrera",
        "Semestre",
        "Horas válidas",
        "AE liberadas",
        "Días inactivo",
        "Última actividad",
        "Motivo",
    )
    _encabezado(hoja, 1, columnas)
    for fila in datos["alumnos"]:
        ultima = (
            timezone.localdate(fila["ultima_actividad"])
            if fila["ultima_actividad"]
            else ""
        )
        _agregar(
            hoja,
            (
                fila["matricula"],
                fila["nombre"],
                fila["carrera"],
                fila["semestre"] or "",
                fila["horas_validas_totales"],
                fila["niveles_liberados"],
                fila["dias_inactivo"] if fila["dias_inactivo"] is not None else "",
                ultima,
                fila["motivo"],
            ),
        )
    _ajustar_columnas(hoja, columnas)

    nombre = f"ae-rezago-{datos['periodo']}-{timezone.localdate()}.xlsx"
    return _respuesta_excel(libro, nombre)

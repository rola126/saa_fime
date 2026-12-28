"""Exportación a Excel del estado financiero, rubros, centros y gastos directos."""

import io
from datetime import date

from django.http import HttpResponse
from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from constancias.reportes import _agregar, _encabezado


def _ajustar(hoja, columnas: int) -> None:
    for idx in range(1, columnas + 1):
        hoja.column_dimensions[get_column_letter(idx)].width = 22
    hoja.freeze_panes = "A2"


def contabilidad_en_excel(
    desde: date, hasta: date, datos: dict, gastos
) -> HttpResponse:
    """Exporta libro con 4 hojas: Resumen, Por rubro, Por centro y Gastos directos."""
    libro = Workbook()
    h1 = libro.active
    h1.title = "Resumen"
    _encabezado(h1, 1, ("Concepto", "Valor"))
    for fila in (
        ("Desde", str(desde)),
        ("Hasta", str(hasta)),
        ("Ingresos registrados", datos["ingresos_total"]),
        ("Egresos por compras", datos["egresos_compras"]),
        ("Gastos directos y comisiones", datos["egresos_directos"]),
        ("Total egresos", datos["egresos_total"]),
        ("Resultado neto", datos["resultado_neto"]),
        ("Ingresos en banco", datos["ingresos_banco"]),
        ("Egresos en banco", datos["egresos_banco"]),
        ("Depósitos por conciliar", datos["depositos_por_conciliar"]),
        ("Salidas por conciliar", datos["salidas_por_conciliar"]),
    ):
        _agregar(h1, fila)
    _ajustar(h1, 2)

    h2 = libro.create_sheet("Por rubro")
    _encabezado(h2, 1, ("Tipo", "Código", "Rubro", "Monto"))
    for item in datos["por_rubro_ingreso"]:
        _agregar(h2, ("Ingreso", item["codigo"], item["nombre"], item["total"]))
    for item in datos["por_rubro_egreso"]:
        _agregar(h2, ("Egreso", item["codigo"], item["nombre"], item["total"]))
    _ajustar(h2, 4)

    h3 = libro.create_sheet("Por centro de costo")
    _encabezado(h3, 1, ("Clave", "Centro de costo", "Monto"))
    for item in datos["por_centro"]:
        _agregar(h3, (item["clave"], item["nombre"], item["total"]))
    _ajustar(h3, 3)

    h4 = libro.create_sheet("Gastos directos")
    _encabezado(
        h4,
        1,
        (
            "Folio",
            "Fecha",
            "Tipo",
            "Rubro",
            "Centro",
            "Beneficiario",
            "Descripción",
            "Monto",
            "Medio",
            "Factura / UUID",
            "Estado",
            "Conciliado",
        ),
    )
    for g in gastos:
        _agregar(
            h4,
            (
                g.folio,
                g.fecha,
                g.get_tipo_display(),
                f"{g.rubro.codigo} {g.rubro.nombre}",
                g.centro.nombre if g.centro else "",
                g.beneficiario,
                g.descripcion,
                f"{g.monto:.2f}",
                g.get_medio_display(),
                g.folio_fiscal or g.folio_factura,
                g.get_estado_display(),
                "Sí" if g.salida_id else "No",
            ),
        )
    _ajustar(h4, 12)

    salida = io.BytesIO()
    libro.save(salida)
    respuesta = HttpResponse(
        salida.getvalue(),
        content_type=(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
    )
    respuesta["Content-Disposition"] = (
        f'attachment; filename="contabilidad-{desde}-{hasta}.xlsx"'
    )
    respuesta["Cache-Control"] = "private, no-store"
    return respuesta

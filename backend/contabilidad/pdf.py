"""Estado financiero mensual / por periodo en PDF membretado."""

from datetime import date

from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, Spacer

from constancias.pdf import escape, rango_de_fechas
from pagos.ficha import (
    DERECHA,
    ETIQUETA,
    ETIQUETA_DERECHA,
    SUBTITULO,
    TEXTO,
    TITULO,
    hoja_membretada,
    tabla_de_renglones,
)


def _tabla_rubros(filas_datos: list[dict], clave_col: str, etiqueta: str) -> list:
    if not filas_datos:
        return [Paragraph("Sin movimientos en este periodo.", TEXTO), Spacer(1, 8)]
    filas = [
        [
            Paragraph("Clave", ETIQUETA),
            Paragraph(etiqueta, ETIQUETA),
            Paragraph("Monto", ETIQUETA_DERECHA),
        ]
    ]
    for item in filas_datos:
        filas.append(
            [
                Paragraph(escape(item[clave_col]), TEXTO),
                Paragraph(escape(item["nombre"]), TEXTO),
                Paragraph(f"${escape(item['total'])}", DERECHA),
            ]
        )
    return [tabla_de_renglones(filas, [2.6 * cm, None, 3.8 * cm]), Spacer(1, 8)]


def estado_financiero_pdf(desde: date, hasta: date, datos: dict) -> bytes:
    """Construye el reporte de ingresos, egresos y flujo bancario en PDF."""
    contenido = [
        Paragraph("Estado de ingresos y egresos - FIME", TITULO),
        Paragraph(f"Periodo: <b>{escape(rango_de_fechas(desde, hasta))}</b>", ETIQUETA),
        Spacer(1, 10),
        Paragraph("Resumen ejecutivo", SUBTITULO),
        tabla_de_renglones(
            [
                [Paragraph("Concepto", ETIQUETA), Paragraph("Monto", ETIQUETA_DERECHA)],
                [
                    Paragraph("Ingresos registrados", TEXTO),
                    Paragraph(f"${escape(datos['ingresos_total'])}", DERECHA),
                ],
                [
                    Paragraph("Egresos por compras", TEXTO),
                    Paragraph(f"${escape(datos['egresos_compras'])}", DERECHA),
                ],
                [
                    Paragraph("Gastos directos y comisiones", TEXTO),
                    Paragraph(f"${escape(datos['egresos_directos'])}", DERECHA),
                ],
                [
                    Paragraph("Total egresos", ETIQUETA),
                    Paragraph(f"${escape(datos['egresos_total'])}", DERECHA),
                ],
                [
                    Paragraph("Resultado neto", ETIQUETA),
                    Paragraph(f"${escape(datos['resultado_neto'])}", DERECHA),
                ],
                [
                    Paragraph("Depositos en banco (periodo)", TEXTO),
                    Paragraph(f"${escape(datos['ingresos_banco'])}", DERECHA),
                ],
                [
                    Paragraph("Salidas en banco (periodo)", TEXTO),
                    Paragraph(f"${escape(datos['egresos_banco'])}", DERECHA),
                ],
            ],
            [None, 4.2 * cm],
        ),
        Spacer(1, 10),
        Paragraph("Ingresos por rubro", SUBTITULO),
        *_tabla_rubros(datos["por_rubro_ingreso"], "codigo", "Rubro"),
        Paragraph("Egresos por rubro", SUBTITULO),
        *_tabla_rubros(datos["por_rubro_egreso"], "codigo", "Rubro"),
        Paragraph("Egresos por centro de costo", SUBTITULO),
        *_tabla_rubros(datos["por_centro"], "clave", "Centro de costo"),
        Spacer(1, 18),
        tabla_de_renglones(
            [
                [Paragraph("Elaboro", ETIQUETA), Paragraph("Reviso", ETIQUETA)],
                [
                    Paragraph("<br/><br/>______________________________", TEXTO),
                    Paragraph("<br/><br/>______________________________", TEXTO),
                ],
                [
                    Paragraph("Contabilidad", TEXTO),
                    Paragraph("Secretaria Administrativa / Direccion", TEXTO),
                ],
            ],
            [None, None],
        ),
    ]
    return hoja_membretada("Estado financiero FIME", contenido)

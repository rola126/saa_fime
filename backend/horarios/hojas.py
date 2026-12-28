"""La hoja del horario de un grupo, un docente o un salón."""

from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import PageBreak, Paragraph, Spacer, Table, TableStyle

from constancias.pdf import escape, texto_de
from pagos.ficha import AZUL, ETIQUETA, LINEA, SUBTITULO, TITULO, hoja_membretada

from .models import Hora, tramo

CELDA = ParagraphStyle("celda", ETIQUETA, fontSize=6.5, leading=7.6)
HORA = 2 * cm


def _semana(horas: list[dict], de: str) -> Table:
    """De la primera a la última hora con clase, de lunes a viernes o a sábado."""
    dias = range(1, max(5, *(h["dia"] for h in horas)) + 1)
    numeros = [h["numero"] for h in horas]
    en: dict[tuple, list[str]] = {}
    for h in horas:
        otros = [
            de != "grupo" and h["grupo_texto"],
            de != "docente" and h["docente_nombre"],
            de != "salon" and (h["salon_nombre"] or "Sin salón"),
        ]
        lineas = "<br/>".join(escape(x) for x in otros if x)
        en.setdefault((h["dia"], h["numero"]), []).append(
            f"<b>{escape(h['materia_nombre'])}</b><br/>{lineas}"
        )
    filas = [["", *(Paragraph(f"<b>{Hora.Dia(d).label}</b>", CELDA) for d in dias)]]
    filas += [
        [
            Paragraph(f"<b>{tramo(n)}</b>", CELDA),
            *(Paragraph("<br/>".join(en.get((d, n), [])), CELDA) for d in dias),
        ]
        for n in range(min(numeros), max(numeros) + 1)
    ]
    tabla = Table(filas, colWidths=[HORA, *[None] * len(dias)], repeatRows=1)
    tabla.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, LINEA),
                ("LINEBELOW", (0, 0), (-1, 0), 1.5, AZUL),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    return tabla


def generar(
    periodo: str, de: str, suyos: list[tuple[str, list[dict]]], *, borrador: bool
) -> bytes:
    """Una hoja por cada quien: ``suyos`` trae su nombre y sus horas."""
    contenido = []
    for nombre, horas in suyos:
        total = len({(h["dia"], h["numero"]) for h in horas})
        contenido += [
            Paragraph("Horario" + (" (borrador)" if borrador else ""), TITULO),
            Paragraph(escape(nombre), SUBTITULO),
            Paragraph(f"{texto_de(periodo)}, {total} horas a la semana", ETIQUETA),
            Spacer(1, 0.4 * cm),
            _semana(horas, de),
            PageBreak(),
        ]
    return hoja_membretada("Horario", contenido[:-1])

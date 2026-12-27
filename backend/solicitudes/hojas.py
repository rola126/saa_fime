"""Las hojas con el código de cada alumno, para recortarlas y repartirlas."""

import io
from datetime import date
from itertools import batched, groupby

from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Table,
    TableStyle,
)

from constancias.models import Alumno
from constancias.pdf import GRIS, escape, fecha_larga, imagen_qr
from pagos.ficha import DATO, ETIQUETA, GRANDE, SUBTITULO

CHICO = ParagraphStyle("chico", ETIQUETA, fontSize=8, leading=10)
ANCHO = 9.6 * cm  # de cada papelito: dos por renglón


def _papelito(alumno: Alumno, codigo: str, qr: Image, instrucciones: str) -> Table:
    """Lo que se lleva un alumno."""
    texto = [
        Paragraph(escape(alumno.nombre), DATO),
        Paragraph(f"Matrícula {escape(alumno.matricula)}. Tu código:", ETIQUETA),
        Paragraph(f"{codigo[:4]} {codigo[4:]}", GRANDE),
        Paragraph(instrucciones, CHICO),
    ]
    tabla = Table([[texto, qr]], colWidths=[ANCHO - 3.2 * cm, 2.8 * cm])
    tabla.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    return tabla


def hojas_de_codigos(
    carrera: str, dados: list[tuple[Alumno, str]], hasta: date, pagina: str
) -> bytes:
    """El PDF, con cada semestre en su propia hoja; ``dados`` ya viene en ese orden."""
    imagen = io.BytesIO()
    imagen_qr(pagina).save(imagen, "PNG")
    qr = Image(imagen, 2.6 * cm, 2.6 * cm)
    instrucciones = (
        f"Escanea el cuadro o entra a <b>{escape(pagina.split('://')[-1])}</b> y elige "
        "«Es mi primera vez, o la olvidé». El código sirve una sola vez, hasta el "
        f"{fecha_larga(hasta)}. No lo prestes: con él se entra a tu cuenta."
    )
    contenido = []
    for semestre, grupo in groupby(dados, key=lambda dado: dado[0].semestre):
        papelitos = [_papelito(*dado, qr, instrucciones) for dado in grupo]
        de = f"semestre {semestre}" if semestre else "sin semestre en el padrón"
        titulo = f"{escape(carrera)}, {de} ({len(papelitos)})"
        if len(papelitos) % 2:
            papelitos.append("")
        tabla = Table(
            [[Paragraph(titulo, SUBTITULO), ""], *map(list, batched(papelitos, 2))],
            colWidths=[ANCHO, ANCHO],
            repeatRows=1,
        )
        tabla.setStyle(
            TableStyle(
                [
                    ("SPAN", (0, 0), (-1, 0)),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("GRID", (0, 1), (-1, -1), 0.7, GRIS, "butt", (3, 3)),
                ]
            )
        )
        contenido += [tabla, PageBreak()]
    salida = io.BytesIO()
    margenes = dict.fromkeys(
        ("leftMargin", "rightMargin", "topMargin", "bottomMargin"), 1 * cm
    )
    SimpleDocTemplate(
        salida, pagesize=letter, title=f"Códigos de {carrera}", **margenes
    ).build(contenido)
    return salida.getvalue()

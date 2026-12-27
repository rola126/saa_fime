"""Hojas de papelitos, uno por alumno, para recortarlos y repartirlos."""

import io
from itertools import batched, groupby

from django.conf import settings
from django.utils import timezone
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

from constancias.models import Alumno, formatear_codigo
from constancias.pdf import GRIS, escape, fecha_larga

from .ficha import DATO, ETIQUETA, GRANDE, SUBTITULO, TEXTO, qr_de
from .models import Ficha

CHICO = ParagraphStyle("chico", ETIQUETA, fontSize=8, leading=10)
ANCHO = 9.6 * cm  # de cada papelito: dos por renglón


def papelito(texto: list[Paragraph], qr: Image, abajo: list[Paragraph] = ()) -> Table:
    """Lo que se lleva un alumno; ``abajo`` va a todo lo ancho."""
    filas = [[texto, qr], *([[list(abajo), ""]] if abajo else [])]
    tabla = Table(filas, colWidths=[ANCHO - 3.2 * cm, 2.8 * cm])
    tabla.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                # Así caben ocho fichas por hoja.
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                *([("SPAN", (0, 1), (1, 1))] if abajo else []),
            ]
        )
    )
    return tabla


def hojas(titulo: str, carrera: str, dados: list[tuple[Alumno, Table]]) -> bytes:
    """El PDF, con cada semestre en su propia hoja; ``dados`` ya viene en ese orden."""
    contenido = []
    for semestre, grupo in groupby(dados, key=lambda dado: dado[0].semestre):
        papelitos = [suyo for _, suyo in grupo]
        de = f"semestre {semestre}" if semestre else "sin semestre en el padrón"
        rotulo = f"{escape(carrera)}, {de} ({len(papelitos)})"
        if len(papelitos) % 2:
            papelitos.append("")
        tabla = Table(
            [[Paragraph(rotulo, SUBTITULO), ""], *map(list, batched(papelitos, 2))],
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
        salida, pagesize=letter, title=f"{titulo} de {carrera}", **margenes
    ).build(contenido)
    return salida.getvalue()


def hojas_de_fichas(carrera: str, fichas: list[Ficha], pagina: str) -> bytes:
    """Cómo paga cada quien su ficha y cómo avisa en ``pagina``."""
    cuenta = {clave: escape(dato) for clave, dato in settings.CUENTA.items()}
    como = [
        Paragraph("CLABE <b>{clabe}</b>".format(**cuenta), TEXTO),
        Paragraph(
            "Transfiere por SPEI a esa CLABE o deposita en Banorte a la cuenta "
            "<b>{numero}</b>, de {beneficiario}. Atrás del ticket escribe tu nombre y "
            "matrícula.".format(**cuenta),
            CHICO,
        ),
    ]
    sitio = escape(pagina.split("://")[-1])
    dados = []
    for ficha in fichas:
        vence = timezone.localtime(ficha.vence)
        texto = [
            Paragraph(escape(ficha.alumno.nombre), DATO),
            Paragraph(
                f"Matrícula {escape(ficha.alumno.matricula)}. {escape(ficha.concepto)}",
                CHICO,
            ),
            Paragraph(f"${ficha.monto:,.2f}", GRANDE),
            Paragraph(
                f"Paga antes del <b>{fecha_larga(vence)}, {vence:%H:%M} h</b>",
                CHICO,
            ),
        ]
        aviso = Paragraph(
            "Cuando pagues, avísanos: escanea el cuadro, entra a "
            f"<b>{sitio}</b> con el código <b>{formatear_codigo(ficha.codigo)}</b> "
            f"o ve con tu secretaria. Ficha {ficha.referencia}.",
            CHICO,
        )
        qr = qr_de(f"{pagina}/{ficha.codigo}", 2.6 * cm)
        dados.append((ficha.alumno, papelito(texto, qr, [*como, aviso])))
    return hojas("Fichas", carrera, dados)
